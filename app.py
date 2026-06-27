"""Policy-to-Code — Streamlit demo.

Pipeline:  written policy --(LLM)--> JSON rule --(deterministic engine)--> flagged claims
The LLM authors the rule; a human reviews it; the engine applies it. The LLM
never touches the claims.
"""

import os
import json

import pandas as pd
import streamlit as st

from src import llm
from src.rule_engine import apply_rule, summarize

# Load .env if present (optional convenience)
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

ROOT = os.path.dirname(__file__)
CLAIMS_PATH = os.path.join(ROOT, "data", "sample_claims.csv")

EXAMPLES = {
    "— pick an example —": "",
    "PTP edit (97140 / 97010)": (
        "CPT code 97010 (application of hot or cold packs) is considered a component of "
        "CPT code 97140 (manual therapy techniques). When 97010 and 97140 are reported for "
        "the same patient on the same date of service, 97010 is not separately payable unless "
        "an appropriate NCCI-associated modifier (59, XE, XS, XP, or XU) is appended."
    ),
    "MUE edit (11055)": (
        "The Medically Unlikely Edit value for CPT code 11055 (paring or cutting of a single "
        "benign hyperkeratotic lesion) is 1 unit of service per beneficiary per day. Units of "
        "service reported in excess of this value are not payable."
    ),
    "Demographic edit (99386 age 40-64)": (
        "CPT code 99386 (initial comprehensive preventive medicine evaluation for a new patient "
        "aged 40 through 64 years) is age-appropriate only for patients between 40 and 64 years "
        "of age, inclusive. Claims reported for patients outside this age range should be denied."
    ),
}

st.set_page_config(page_title="Policy-to-Code", page_icon="🧾", layout="wide")
st.title("🧾 Policy-to-Code")
st.caption(
    "Turn a written payment policy into an executable claim edit. "
    "An LLM drafts a structured rule, a human reviews it, and a deterministic engine "
    "applies it to claims. Synthetic data only — no PHI."
)

# ---------------- Sidebar: provider config ----------------
with st.sidebar:
    st.header("Model")
    provider = st.selectbox(
        "Provider",
        ["Offline demo (no API)", "Groq", "Google Gemini"],
        help="Offline demo recognizes the three bundled example policies and needs no key.",
    )
    provider_key = {"Offline demo (no API)": "offline", "Groq": "groq", "Google Gemini": "gemini"}[provider]

    default_model = {"groq": "llama-3.3-70b-versatile", "gemini": "gemini-2.0-flash", "offline": ""}[provider_key]
    model = st.text_input("Model", value=default_model, disabled=(provider_key == "offline"))

    env_key = {"groq": "GROQ_API_KEY", "gemini": "GOOGLE_API_KEY", "offline": ""}.get(provider_key, "")
    api_key = os.getenv(env_key, "") if provider_key != "offline" else ""

    st.divider()
    st.markdown(
        "**How it works**\n\n"
        "1. Paste a policy\n2. LLM → JSON rule\n3. Review the rule + citation\n"
        "4. Run it against claims\n5. Inspect flagged lines"
    )

# ---------------- Step 1: policy in ----------------
st.subheader("1 · Written policy")
example_choice = st.selectbox("Load an example", list(EXAMPLES.keys()))
default_text = EXAMPLES[example_choice]
policy_text = st.text_area("Policy text", value=default_text, height=160,
                           placeholder="Paste a billing/coding policy snippet…")

generate = st.button("⚙️ Generate rule", type="primary")

if generate:
    try:
        with st.spinner("Extracting rule…"):
            rule = llm.policy_to_rule(policy_text, provider=provider_key, model=model, api_key=api_key)
        st.session_state["rule"] = rule
    except Exception as e:  # noqa: BLE001 — surface any provider/parse error to the user
        st.error(f"Could not generate a rule: {e}")

# ---------------- Step 2: review rule (human-in-the-loop) ----------------
if "rule" in st.session_state:
    rule = st.session_state["rule"]
    st.subheader("2 · Generated rule (review before applying)")
    c1, c2 = st.columns([1, 1])
    with c1:
        st.markdown(f"**{rule.get('rule_id', '—')}**  ·  type: `{rule.get('rule_type', '—')}`")
        st.write(rule.get("description", ""))
        quote = rule.get("source_quote", "")
        if quote:
            st.markdown("**Cited from policy** (human-in-the-loop):")
            st.info(f"“{quote}”")
    with c2:
        st.json(rule)

    # ---------------- Step 3: claims + run ----------------
    st.subheader("3 · Claims")
    uploaded = st.file_uploader("Upload claims CSV (optional)", type="csv")
    claims = pd.read_csv(uploaded if uploaded else CLAIMS_PATH,
                         dtype={"cpt_code": str, "modifier": str})
    claims["modifier"] = claims["modifier"].fillna("")
    st.dataframe(claims, use_container_width=True, hide_index=True)

    if st.button("▶️ Run edit against claims", type="primary"):
        try:
            result = apply_rule(rule, claims)
            stats = summarize(result)
            st.subheader("4 · Results")
            m1, m2 = st.columns(2)
            m1.metric("Claim lines reviewed", stats["total_claims"])
            m2.metric("Lines flagged", stats["flagged_claims"])

            def _hl(row):
                return ["background-color: #ff0000" if row["flagged"] else "" for _ in row]

            st.dataframe(result.style.apply(_hl, axis=1), use_container_width=True, hide_index=True)

            flagged = result[result["flagged"]]
            if len(flagged):
                st.markdown("**Why these were flagged:**")
                for _, r in flagged.iterrows():
                    st.write(f"- `{r['claim_id']}` (patient {r['patient_id']}, {r['cpt_code']}): {r['flag_reason']}")
                st.download_button(
                    "⬇️ Download flagged claims (CSV)",
                    flagged.to_csv(index=False).encode("utf-8"),
                    file_name="flagged_claims.csv",
                    mime="text/csv",
                )
            else:
                st.success("No claims violated this rule.")
        except Exception as e:  # noqa: BLE001
            st.error(f"Could not apply the rule: {e}")
