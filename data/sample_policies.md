# Example policy snippets

These are short, **illustrative** payment-policy statements written for this demo
in the style of CMS National Correct Coding Initiative (NCCI) edits. They are
paraphrased and simplified — they are **not** verbatim CMS text and should not be
used for real adjudication. Real edits change quarterly; always consult the
official source.

---

## 1. Procedure-to-Procedure (PTP) edit

> CPT code 97010 (application of hot or cold packs) is considered a component of
> CPT code 97140 (manual therapy techniques). When 97010 and 97140 are reported
> for the same patient on the same date of service, 97010 is not separately
> payable unless an appropriate NCCI-associated modifier (59, XE, XS, XP, or XU)
> is appended to indicate a distinct service.

*Expected rule:* `ptp_pair` — column-one code 97140, column-two code 97010,
bypass modifiers 59/XE/XS/XP/XU.

---

## 2. Medically Unlikely Edit (MUE)

> The Medically Unlikely Edit value for CPT code 11055 (paring or cutting of a
> single benign hyperkeratotic lesion) is 1 unit of service per beneficiary per
> day. Units of service reported in excess of this value are not payable.

*Expected rule:* `mue_units` — code 11055, max 1 unit per patient per day.

---

## 3. Demographic (age) edit

> CPT code 99386 (initial comprehensive preventive medicine evaluation for a new
> patient aged 40 through 64 years) is age-appropriate only for patients between
> 40 and 64 years of age, inclusive. Claims reported for patients outside this
> age range should be denied and the age-appropriate preventive code billed
> instead.

*Expected rule:* `demographic` — code 99386, conditions: `patient_age >= 40`
**and** `patient_age <= 64`.
