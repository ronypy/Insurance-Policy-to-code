"""Policy-to-rule extraction.

The LLM's only job is to read a written payment policy and emit a structured
rule (a JSON object) matching the schema below. It does **not** decide which
claims to flag — that is done deterministically in ``rule_engine.py``.

Three providers are supported:
  - "groq"    : Groq-hosted open models (OpenAI-compatible, JSON mode)
  - "gemini"  : Google Gemini (JSON response mime type)
  - "offline" : no API call; recognizes the three bundled example policies.
                Use this for a live demo/recording so it never fails on network.
"""

from __future__ import annotations

import json
import re

# --- Rule schema (kept tiny on purpose) ---------------------------------------
# {
#   "rule_id": "string",
#   "rule_type": "ptp_pair" | "mue_units" | "demographic",
#   "description": "one-line plain-language summary",
#   "source_quote": "<= ~20 word verbatim snippet from the policy",
#   "logic": { ...type-specific... }
# }
#
# ptp_pair    logic: {code_a, code_b, bypass_modifiers: [..]}
# mue_units   logic: {code, max_units_per_day}
# demographic logic: {code, conditions: [{field, operator, value}, ...]}

SYSTEM_PROMPT = """You are a healthcare payment-integrity analyst assistant.
Convert the user's written billing/coding policy into ONE structured edit rule.

Return ONLY a JSON object (no prose, no markdown fences) with these keys:
  rule_id       : short slug, e.g. "PTP_97140_97010"
  rule_type     : one of "ptp_pair", "mue_units", "demographic"
  description   : one plain-language sentence describing what the rule flags
  source_quote  : a SHORT verbatim snippet (<= 20 words) copied from the policy
                  that justifies the rule (used for human review)
  logic         : type-specific object:
    - ptp_pair    : {"code_a": "<comprehensive/column-one code>",
                     "code_b": "<component/column-two code that is denied>",
                     "bypass_modifiers": ["59","XE","XS","XP","XU"]}
    - mue_units   : {"code": "<cpt>", "max_units_per_day": <integer>}
    - demographic : {"code": "<cpt>",
                     "conditions": [{"field": "patient_age"|"patient_sex",
                                     "operator": "=="|"!="|">"|"<"|">="|"<=",
                                     "value": <number or "M"/"F">}, ...]}

Rules:
- Choose the single rule_type that best matches the policy.
- For PTP, code_b is the code that gets DENIED (the component / column-two code).
- For an age range, emit two conditions (>= low AND <= high).
- Codes must be strings. Output valid JSON only.
"""


def _parse_json(text: str) -> dict:
    """Extract the first JSON object from a model response."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON object found in model output:\n{text[:500]}")
    return json.loads(text[start : end + 1])


# --- Providers ----------------------------------------------------------------

def _groq(policy_text: str, model: str, api_key: str) -> dict:
    from groq import Groq  # lazy import so offline mode needs no SDK

    client = Groq(api_key=api_key)
    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": policy_text},
        ],
    )
    return _parse_json(resp.choices[0].message.content)


def _gemini(policy_text: str, model: str, api_key: str) -> dict:
    import google.generativeai as genai  # lazy import

    genai.configure(api_key=api_key)
    gm = genai.GenerativeModel(model, system_instruction=SYSTEM_PROMPT)
    resp = gm.generate_content(
        policy_text,
        generation_config={"temperature": 0, "response_mime_type": "application/json"},
    )
    return _parse_json(resp.text)


def _offline(policy_text: str) -> dict:
    """Deterministic stand-in for the three bundled example policies."""
    t = policy_text
    if "97010" in t and "97140" in t:
        return {
            "rule_id": "PTP_97140_97010",
            "rule_type": "ptp_pair",
            "description": "Flag 97010 when billed with 97140 same patient/day without a bypass modifier.",
            "source_quote": "97010 is not separately payable unless an appropriate NCCI-associated modifier ... is appended",
            "logic": {
                "code_a": "97140",
                "code_b": "97010",
                "bypass_modifiers": ["59", "XE", "XS", "XP", "XU"],
            },
        }
    if "11055" in t:
        return {
            "rule_id": "MUE_11055",
            "rule_type": "mue_units",
            "description": "Flag CPT 11055 billed more than 1 unit per patient per day.",
            "source_quote": "1 unit of service per beneficiary per day",
            "logic": {"code": "11055", "max_units_per_day": 1},
        }
    if "99386" in t:
        return {
            "rule_id": "DEMO_99386_AGE",
            "rule_type": "demographic",
            "description": "Flag CPT 99386 when patient age is outside 40-64.",
            "source_quote": "age-appropriate only for patients between 40 and 64 years of age, inclusive",
            "logic": {
                "code": "99386",
                "conditions": [
                    {"field": "patient_age", "operator": ">=", "value": 40},
                    {"field": "patient_age", "operator": "<=", "value": 64},
                ],
            },
        }
    raise ValueError(
        "Offline demo mode only recognizes the three bundled example policies. "
        "Select Groq or Gemini (with an API key) to parse arbitrary policy text."
    )


def policy_to_rule(policy_text: str, provider: str = "offline",
                   model: str = "", api_key: str = "") -> dict:
    """Dispatch to the chosen provider and return a rule dict."""
    if not policy_text.strip():
        raise ValueError("Policy text is empty.")
    provider = provider.lower()
    if provider == "groq":
        return _groq(policy_text, model or "llama-3.3-70b-versatile", api_key)
    if provider == "gemini":
        return _gemini(policy_text, model or "gemini-2.0-flash", api_key)
    if provider == "offline":
        return _offline(policy_text)
    raise ValueError(f"Unknown provider: {provider!r}")
