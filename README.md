# Policy-to-Code 🧾

> Turn a **written payment policy** into an **executable claim edit** — then run it against
> claims and see exactly which lines are flagged and why.

A proof-of-concept for the Cotiviti GenAI Science assessment (Topic 3: *Content Management —
converting written billing/coding policy into rules and code*). It demonstrates one idea, end
to end, in a small amount of code:

```
unstructured policy  →  structured rule (LLM)  →  deterministic edit  →  flagged claims
```

An LLM reads the policy and **authors** a machine-readable rule. A human reviews it. A plain,
deterministic engine **applies** it to claims. The LLM never decides which claims to deny —
that separation keeps the system auditable and avoids per-claim hallucination.

---

## Project Deliverables

| Deliverable | File |
|---|---|
| Report | [Report.docx](Report.docx) |
| Video Demo | [Video_Demo_Policy to code.mp4](Video_Demo_Policy%20to%20code.mp4) |
| Presentation Slides | [Presentation_Policy-to-Code.pptx](Presentation_Policy-to-Code.pptx) |

---

## Why this matters

Health plans translate large bodies of written content — billing/coding policies, clinical
guidelines, payer–provider contracts — into the rules that adjudicate claims. The corpus is
big and changes constantly (CMS NCCI edits are revised quarterly), and improper payments are a
multi-billion-dollar problem. Accelerating *policy → rule* with GenAI, while keeping a human
and a deterministic engine in the loop, is squarely the work of a payment-integrity vendor.

---

## What it does

1. **Paste a policy** (or load one of three bundled examples).
2. **Generate a rule** — the LLM emits a small JSON rule and a short quote from the policy that
   justifies it (for human review).
3. **Review** the rule and its citation.
4. **Run** the rule against a synthetic claims table.
5. **Inspect** the flagged lines, each with a plain-language reason, and download them as CSV.

Three real edit archetypes are supported:

| Type          | Example policy                                              | Flags…                                                  |
|---------------|------------------------------------------------------------|---------------------------------------------------------|
| `ptp_pair`    | "97010 is bundled into 97140 unless modifier 59/XE/XS/XP/XU" | 97010 billed with 97140 same patient/day, no modifier   |
| `mue_units`   | "11055 MUE is 1 unit per beneficiary per day"               | 11055 with >1 unit/day                                  |
| `demographic` | "99386 is appropriate only for ages 40–64"                  | 99386 for a patient outside 40–64                       |

---

## Quickstart

```bash
# 1. Install
pip install -r requirements.txt

# 2. (optional) configure keys for live LLM calls
cp .env.example .env        # then add GROQ_API_KEY and/or GOOGLE_API_KEY

# 3. Run
streamlit run app.py
```

Then open the URL Streamlit prints (usually http://localhost:8501).

**No API key?** Use **Offline demo (no API)** in the sidebar — it recognizes the three bundled
example policies and needs no network. This is the recommended mode for a live demo/recording.

**With a key?** Pick **Groq** (default model `llama-3.3-70b-versatile`) or **Google Gemini**
(default `gemini-2.0-flash`) and paste any policy snippet. *Model names change over time — if a
default is retired, just update the Model box in the sidebar.*

---

## Usage walkthrough

1. Sidebar → choose a provider. Start with **Offline demo**.
2. Step 1 → "Load an example" → **PTP edit (97140 / 97010)**.
3. Click **Generate rule**. You'll see the JSON rule and the cited snippet.
4. Step 3 shows the bundled claims. Click **Run edit against claims**.
5. Claim `C002` is flagged (97010 with 97140, no modifier); `C004` is *not* (it has modifier 59).
6. Repeat with the MUE and demographic examples to see the other rule types.

---

## Project structure

```
policy-to-code/
├── app.py                     # Streamlit UI (the 5-step flow)
├── src/
│   ├── llm.py                 # policy → JSON rule (groq / gemini / offline)
│   └── rule_engine.py         # JSON rule + claims → flagged claims (pure pandas)
├── data/
│   ├── sample_claims.csv      # 16 synthetic claim lines
│   └── sample_policies.md     # the three illustrative policy snippets
├── specs/
│   └── system-design.md       # architecture, data model, decisions, tradeoffs
├── tests/
│   └── test_rule_engine.py    # asserts exact flagged sets per rule type
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## The rule schema

The LLM and the engine communicate through one small JSON contract:

```json
{
  "rule_id": "PTP_97140_97010",
  "rule_type": "ptp_pair",
  "description": "Flag 97010 billed with 97140 same patient/day without a bypass modifier.",
  "source_quote": "97010 is not separately payable unless an appropriate ... modifier ... is appended",
  "logic": { "code_a": "97140", "code_b": "97010", "bypass_modifiers": ["59","XE","XS","XP","XU"] }
}
```

`logic` shapes per type:

- **ptp_pair** — `{code_a, code_b, bypass_modifiers[]}` (`code_b` is the denied / column-two code)
- **mue_units** — `{code, max_units_per_day}`
- **demographic** — `{code, conditions:[{field, operator, value}]}` (age range = two conditions)

See `specs/system-design.md` for the full design.

---

## Tests

```bash
python tests/test_rule_engine.py      # prints "All rule-engine tests passed."
# or, if you have pytest:
python -m pytest -q
```

The tests pin the exact set of flagged claims for each rule type, verifying the deterministic
engine independently of any LLM.

---

## Limitations & disclaimers

- **Illustrative, not production.** Tiny schema, 16 synthetic claims, three rule types.
- **Synthetic data only — no PHI.** Do not feed real patient data into this demo.
- **Policy snippets are paraphrased**, not verbatim CMS text, and real edits change quarterly.
- **The LLM is not an autonomous coder.** Out-of-the-box LLMs are unreliable at raw medical
  coding; that is precisely why adjudication here is deterministic and human-reviewed.

---

## References

- CMS — National Correct Coding Initiative (NCCI): https://www.cms.gov/national-correct-coding-initiative-ncci
- CMS — FY2024 Improper Payments Fact Sheet: https://www.cms.gov/newsroom/fact-sheets/fiscal-year-2024-improper-payments-fact-sheet
- Soroush et al., "Large Language Models Are Poor Medical Coders," *NEJM AI* (2024): https://doi.org/10.1056/AIdbp2300040
- Hou et al., "Enhancing Medical Coding Efficiency through Domain-Specific Fine-Tuned LLMs," *npj Health Systems* (2025): https://doi.org/10.1038/s44401-025-00018-3

---

## License

MIT (for the assessment).
