"""Sanity tests for the deterministic rule engine.

Run from the project root:  python -m pytest -q   (or)   python tests/test_rule_engine.py
"""

import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src import llm
from src.rule_engine import apply_rule, summarize

CLAIMS = pd.read_csv(
    os.path.join(os.path.dirname(__file__), "..", "data", "sample_claims.csv"),
    dtype={"cpt_code": str, "modifier": str},
)


def _flagged_ids(rule):
    return set(summarize(apply_rule(rule, CLAIMS))["flagged_claim_ids"])


def test_ptp_pair():
    rule = llm.policy_to_rule("policy mentions 97010 and 97140", provider="offline")
    # C002 is 97010 with 97140 same day, no modifier -> flagged.
    # C004 has modifier 59 -> bypassed. C005 has no same-day 97140 -> not flagged.
    assert _flagged_ids(rule) == {"C002"}


def test_mue_units():
    rule = llm.policy_to_rule("policy mentions 11055", provider="offline")
    # C006 (3 units) and C008 (2 units) exceed MUE of 1; C007 (1 unit) is fine.
    assert _flagged_ids(rule) == {"C006", "C008"}


def test_demographic():
    rule = llm.policy_to_rule("policy mentions 99386", provider="offline")
    # C009 (age 38) and C011 (age 70) are out of 40-64; C010 (age 50) is fine.
    assert _flagged_ids(rule) == {"C009", "C011"}


if __name__ == "__main__":
    test_ptp_pair()
    test_mue_units()
    test_demographic()
    print("All rule-engine tests passed.")
