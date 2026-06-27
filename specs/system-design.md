# System Design — Policy-to-Code

**Status:** proof of concept · **Author:** MD Rakibul · **Audience:** Cotiviti GenAI Science assessment

---

## 1. Overview

Policy-to-Code is a small demonstrator that turns a **written payment policy** into an
**executable claim edit** and runs it against claims. It proves one first-principles idea
end to end:

```
unstructured policy  →  structured rule (LLM)  →  deterministic edit  →  flagged claims
```

The design deliberately splits *language understanding* from *adjudication*. A large
language model reads prose and **authors** a machine-readable rule; a plain, auditable
engine **applies** that rule to data. The LLM never decides which claims to deny.

## 2. Problem & motivation

Health plans translate large bodies of written content — billing/coding policies, clinical
practice guidelines, payer–provider contracts — into the rules that adjudicate claims. Doing
this by hand is slow and the corpus changes constantly (CMS NCCI edits, for example, are
revised quarterly). Improper payments remain a multi-billion-dollar problem. This is the core
of a payment-integrity vendor's work, so accelerating *policy → rule* with GenAI — while
keeping a human and a deterministic engine in the loop — is a direct, defensible use case.

## 3. Goals & non-goals

**Goals**
- Show the full pipeline working on three real edit archetypes (PTP, MUE, demographic).
- Keep the engine deterministic, inspectable, and unit-tested.
- Make the LLM's output reviewable: every rule carries a citation back to the policy text.
- Run live with Groq or Gemini, and run offline for a reliable demo/recording.

**Non-goals**
- Production accuracy, full CPT/ICD coverage, or real claim volumes.
- Autonomous coding or denial. The model proposes; a human approves.
- Touching real or protected health information (PHI). Synthetic data only.

## 4. Architecture

```
                ┌─────────────────────────────────────────────┐
                │                app.py (Streamlit)            │
                │  policy box → rule review → run → results    │
                └───────────────┬──────────────────┬───────────┘
                                │                  │
                   policy text  │                  │  rule + claims
                                ▼                  ▼
                    ┌───────────────────┐   ┌──────────────────────┐
                    │  src/llm.py       │   │  src/rule_engine.py   │
                    │  policy → JSON    │   │  rule + claims →      │
                    │  rule             │   │  flagged claims       │
                    │  (groq/gemini/    │   │  (pure pandas, no AI) │
                    │   offline)        │   │                      │
                    └─────────┬─────────┘   └──────────┬───────────┘
                              │                        │
                       LLM provider             data/sample_claims.csv
                    (Groq / Gemini API)        (16 synthetic claim lines)
```

Two components, one boundary: **`llm.py` is the only place AI runs; `rule_engine.py` is the
only place adjudication happens.** They communicate through a single JSON contract (the rule).

## 5. Data model

### 5.1 Rule (the contract between LLM and engine)

```json
{
  "rule_id": "PTP_97140_97010",
  "rule_type": "ptp_pair | mue_units | demographic",
  "description": "one plain-language sentence",
  "source_quote": "<= ~20 word verbatim snippet from the policy",
  "logic": { ... type-specific ... }
}
```

| rule_type     | logic shape                                                                 | flags when…                                                            |
|---------------|------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| `ptp_pair`    | `{code_a, code_b, bypass_modifiers[]}`                                        | `code_a` and `code_b` on same patient/day and `code_b` has no bypass modifier |
| `mue_units`   | `{code, max_units_per_day}`                                                   | summed daily units of `code` for a patient exceed the max             |
| `demographic` | `{code, conditions:[{field, operator, value}]}`                              | `code` is present and any condition fails (e.g., age out of range)    |

`source_quote` exists purely for **human review** — it ties each generated rule back to the
sentence in the policy that justifies it.

### 5.2 Claims (synthetic)

`claim_id, patient_id, date_of_service, cpt_code, units, modifier, patient_age, patient_sex, charge`

16 rows, fabricated to exercise every rule type (true positives, a modifier-bypass case,
in-range/out-of-range demographics) plus unrelated "clean" lines.

## 6. End-to-end flow

1. User pastes a policy (or loads a bundled example).
2. `llm.policy_to_rule()` sends the policy + a strict JSON-only system prompt to the chosen
   provider and parses the response into a rule dict.
3. UI renders the rule and its `source_quote` for human review.
4. On "Run", `rule_engine.apply_rule()` evaluates the rule over the claims DataFrame and
   returns the same table plus `flagged` / `flag_reason` columns.
5. UI highlights flagged lines, lists per-line reasons, and offers a CSV download.

## 7. Key design decisions & tradeoffs

| Decision | Why | Tradeoff |
|---|---|---|
| LLM emits a rule, not a verdict | Determinism, auditability, no per-claim hallucination | Can't express edits outside the three schemas without extending them |
| Three fixed rule types | Covers the most common NCCI archetypes with minimal surface area | Real policy libraries have many more patterns |
| `source_quote` required | Forces traceability; supports human-in-the-loop sign-off | Relies on the model quoting faithfully (a reviewer still checks) |
| Offline provider | Demos/recordings never fail on network or quota | Only recognizes the bundled examples |
| `temperature=0`, JSON mode | Stable, parseable output | Slightly less flexible phrasing |
| Pure-pandas engine | Transparent and unit-testable | Not optimized for large volumes |

## 8. Human-in-the-loop & auditability

Every run produces a reviewable trail: the source policy, the structured rule, the cited
snippet, and a per-line `flag_reason`. A certified analyst can approve or reject the rule
before it is ever applied. This mirrors the report's recommendation — use GenAI to *accelerate*
rule authoring, not to autonomously adjudicate.

## 9. Evaluation

`tests/test_rule_engine.py` asserts the exact set of flagged claims for each rule type against
the synthetic dataset (e.g., the modifier-bypass line is *not* flagged; both MUE over-unit
lines *are*). This is the engineering check that the deterministic half behaves as specified,
independent of the LLM.

## 10. Limitations

- Tiny schema and dataset; illustrative, not production-grade.
- LLM extraction quality varies by model; out-of-the-box LLMs are known to be unreliable at
  raw medical coding, which is exactly why adjudication is kept deterministic here.
- Policy snippets are paraphrased and simplified, not authoritative CMS text.

## 11. Security / PHI

No real patient data. All claims are synthetic. API keys are read from environment variables
or entered at runtime and are never written to disk by the app. `.env` is git-ignored.

## 12. Future work

- Retrieval grounding: fetch the authoritative policy/code text and cite it, rather than
  trusting the model's recall (mirrors the report's "retrieval-grounded" recommendation).
- More rule types (frequency limits, place-of-service, contract terms) via a plugin schema.
- Analyst approval workflow + versioned rule store; batch evaluation metrics vs. a labeled set.
