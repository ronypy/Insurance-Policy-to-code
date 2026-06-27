"""Deterministic claim-edit engine.

Takes a structured rule (a plain dict, as emitted by the LLM in ``llm.py``)
and applies it to a pandas DataFrame of claim lines. The engine is fully
deterministic and auditable: the LLM only *authors* the rule, it never
decides which claims to flag. That separation is the whole point of the
human-in-the-loop design (see specs/system-design.md).

Supported rule types
--------------------
- ``ptp_pair``    Procedure-to-Procedure edit (two codes not payable together
                  same patient / same day unless a bypass modifier is present).
- ``mue_units``   Medically Unlikely Edit (max units of a code per patient/day).
- ``demographic`` Age/sex-style edit (a code is only valid when patient
                  attributes satisfy a list of conditions).
"""

from __future__ import annotations

import operator
import pandas as pd

_OPS = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    "<": operator.lt,
    ">=": operator.ge,
    "<=": operator.le,
}


def _coerce(actual, value):
    """Compare numerically when possible, else fall back to string compare."""
    try:
        return float(actual), float(value)
    except (TypeError, ValueError):
        return str(actual).strip().upper(), str(value).strip().upper()


def _check(actual, op: str, value) -> bool:
    a, v = _coerce(actual, value)
    return _OPS[op](a, v)


def apply_rule(rule: dict, claims: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of ``claims`` with ``flagged`` and ``flag_reason`` columns."""
    df = claims.copy()
    df["modifier"] = df.get("modifier", "").fillna("").astype(str)
    df["cpt_code"] = df["cpt_code"].astype(str)
    df["flagged"] = False
    df["flag_reason"] = ""

    rtype = rule.get("rule_type")
    logic = rule.get("logic", {}) or {}

    if rtype == "ptp_pair":
        code_a = str(logic.get("code_a"))          # column-one / comprehensive code
        code_b = str(logic.get("code_b"))          # column-two / component code (denied)
        bypass = {str(m).strip().upper() for m in logic.get("bypass_modifiers", [])}
        for (_, _), grp in df.groupby(["patient_id", "date_of_service"]):
            codes = set(grp["cpt_code"])
            if code_a in codes and code_b in codes:
                for idx, row in grp.iterrows():
                    if row["cpt_code"] == code_b and row["modifier"].strip().upper() not in bypass:
                        df.at[idx, "flagged"] = True
                        df.at[idx, "flag_reason"] = (
                            f"{code_b} is not separately payable with {code_a} for the same "
                            f"patient on the same day, and no bypass modifier was reported."
                        )

    elif rtype == "mue_units":
        code = str(logic.get("code"))
        max_units = float(logic.get("max_units_per_day", 1))
        mask = df["cpt_code"] == code
        if mask.any():
            daily = df[mask].groupby(["patient_id", "date_of_service"])["units"].sum()
            for (pid, dos), total in daily.items():
                if total > max_units:
                    sel = mask & (df["patient_id"] == pid) & (df["date_of_service"] == dos)
                    df.loc[sel, "flagged"] = True
                    df.loc[sel, "flag_reason"] = (
                        f"{code} billed {int(total)} unit(s) on {dos}; MUE allows a maximum of "
                        f"{int(max_units)} per patient per day."
                    )

    elif rtype == "demographic":
        code = str(logic.get("code"))
        conditions = logic.get("conditions", []) or []
        mask = df["cpt_code"] == code
        for idx in df[mask].index:
            row = df.loc[idx]
            failures = []
            for cond in conditions:
                field, op, value = cond.get("field"), cond.get("operator"), cond.get("value")
                if field not in df.columns:
                    continue
                if not _check(row[field], op, value):
                    failures.append(f"{field}={row[field]} (requires {op} {value})")
            if failures:
                df.at[idx, "flagged"] = True
                df.at[idx, "flag_reason"] = f"{code} demographic edit: " + "; ".join(failures)

    else:
        raise ValueError(f"Unsupported rule_type: {rtype!r}")

    return df


def summarize(result: pd.DataFrame) -> dict:
    """Small summary used by the UI and tests."""
    flagged = result[result["flagged"]]
    return {
        "total_claims": int(len(result)),
        "flagged_claims": int(len(flagged)),
        "flagged_claim_ids": flagged["claim_id"].tolist() if "claim_id" in flagged else [],
    }
