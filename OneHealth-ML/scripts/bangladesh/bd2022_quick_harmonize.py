#!/usr/bin/env python3
"""Quick audit + conservative first-pass harmonisation for Bangladesh DHS 2022 PR recode.

Reads BDPR81FL.DTA and writes:
  - BD2022_PR_variable_dictionary.csv
  - BD2022_PR_value_labels.csv
  - BD2022_PR_variable_profile.csv
  - BD2022_PR_harmonized_candidates.csv
  - BD2022_PR_crosswalk.csv

This intentionally does NOT create disease labels or train a model. It retains raw
source variables and emits provisional normalized measurements for clinical review.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import sys
import numpy as np
import pandas as pd

try:
    import pyreadstat
except ImportError as exc:
    raise SystemExit("Missing dependency. Run: python -m pip install pyreadstat pandas numpy") from exc


def first_existing(df: pd.DataFrame, names: list[str]) -> pd.Series:
    out = pd.Series(np.nan, index=df.index, dtype="float64")
    for name in names:
        if name in df.columns:
            vals = pd.to_numeric(df[name], errors="coerce")
            out = out.where(out.notna(), vals)
    return out


def numeric_series(df: pd.DataFrame, name: str) -> pd.Series:
    if name not in df.columns:
        return pd.Series(np.nan, index=df.index, dtype="float64")
    return pd.to_numeric(df[name], errors="coerce")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dta", help="Path to BDPR81FL.DTA")
    ap.add_argument("--out", default=None, help="Output directory (default: sibling BD2022_AUDIT_OUTPUT)")
    args = ap.parse_args()
    dta_path = Path(args.dta).expanduser().resolve()
    if not dta_path.is_file():
        raise SystemExit(f"DTA file not found: {dta_path}")
    out_dir = Path(args.out).expanduser().resolve() if args.out else dta_path.parent / "BD2022_AUDIT_OUTPUT"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Reading {dta_path} ...", flush=True)
    df, meta = pyreadstat.read_dta(str(dta_path), apply_value_formats=False)
    print(f"Rows: {len(df):,} | Columns: {len(df.columns):,}", flush=True)

    # Variable dictionary and value labels from the Stata metadata.
    labels = getattr(meta, "column_names_to_labels", {}) or {}
    types = getattr(meta, "readstat_variable_types", {}) or {}
    originals = getattr(meta, "original_variable_types", {}) or {}
    dictionary = pd.DataFrame({
        "variable": list(df.columns),
        "variable_label": [labels.get(c, "") for c in df.columns],
        "readstat_type": [types.get(c, "") for c in df.columns],
        "original_type": [originals.get(c, "") for c in df.columns],
    })
    dictionary.to_csv(out_dir / "BD2022_PR_variable_dictionary.csv", index=False, encoding="utf-8-sig")

    vl = getattr(meta, "variable_value_labels", {}) or {}
    label_rows = []
    for var, mapping in vl.items():
        for code, text in mapping.items():
            label_rows.append({"variable": var, "code": code, "value_label": text})
    pd.DataFrame(label_rows, columns=["variable", "code", "value_label"]).to_csv(
        out_dir / "BD2022_PR_value_labels.csv", index=False, encoding="utf-8-sig"
    )

    # Candidate variables from the Bangladesh 2022 PR record codebook.
    candidate_vars = [
        "hv001", "hv002", "hvidx", "hv005", "hv021", "hv022", "hv023", "hv024", "hv025",
        "hv104", "hv105", "shbpbg",
        "ha1", "ha2", "ha3", "ha13", "ha40", "ha50",
        "hb1", "hb2", "hb3", "hb13", "hb40", "hb50",
        "wbp2", "wbp9", "wbp10", "wbp12", "wbp13", "wbp14", "wbp21", "wbp22", "wbp23", "wbp24", "wbp25",
        "wbp16", "wbp18", "wbp19",
        "mbp2", "mbp9", "mbp10", "mbp12", "mbp13", "mbp14", "mbp21", "mbp22", "mbp23", "mbp24", "mbp25",
        "mbp16", "mbp18", "mbp19",
        "sb236", "sb238", "sb239", "sb240", "sb257a", "sb261a", "sb262a", "sb263a", "sb267", "sb267g",
        "sb336", "sb338", "sb339", "sb340", "sb357a", "sb361a", "sb362a", "sb363a", "sb367", "sb367g",
    ]
    present = [c for c in candidate_vars if c in df.columns]
    absent = [c for c in candidate_vars if c not in df.columns]

    profile_rows = []
    for c in present:
        s = pd.to_numeric(df[c], errors="coerce")
        nonmissing = s.dropna()
        profile_rows.append({
            "variable": c,
            "variable_label": labels.get(c, ""),
            "n_total": len(s),
            "n_nonmissing": int(s.notna().sum()),
            "missing_pct": round(float(s.isna().mean() * 100), 3),
            "min": float(nonmissing.min()) if len(nonmissing) else np.nan,
            "p01": float(nonmissing.quantile(.01)) if len(nonmissing) else np.nan,
            "median": float(nonmissing.median()) if len(nonmissing) else np.nan,
            "p99": float(nonmissing.quantile(.99)) if len(nonmissing) else np.nan,
            "max": float(nonmissing.max()) if len(nonmissing) else np.nan,
            "n_unique": int(nonmissing.nunique()) if len(nonmissing) else 0,
        })
    pd.DataFrame(profile_rows).to_csv(out_dir / "BD2022_PR_variable_profile.csv", index=False, encoding="utf-8-sig")

    # Source-sex-specific values. DHS codebook labels identify these as separate
    # women/men measurements; hv104 is the household-member sex field.
    sex = numeric_series(df, "hv104")
    roster_age = numeric_series(df, "hv105")
    female = sex.eq(2)
    male = sex.eq(1)

    def sex_specific(female_var: str, male_var: str) -> pd.Series:
        a = numeric_series(df, female_var).where(female)
        b = numeric_series(df, male_var).where(male)
        return a.combine_first(b)

    # DHS anthropometry recodes store weight/height in tenths and BMI in hundredths.
    # Keep originals and expose normalized candidate values separately.
    age = sex_specific("ha1", "hb1").combine_first(roster_age)
    weight_raw = sex_specific("ha2", "hb2")
    height_raw = sex_specific("ha3", "hb3")
    bmi_raw = sex_specific("ha40", "hb40")
    weight_kg = weight_raw / 10.0
    height_cm = height_raw / 10.0
    bmi = bmi_raw / 100.0

    # BP readings are documented as systolic/diastolic mmHg. Keep all readings and
    # the survey's own final value. Do not assume they equal the NHANES averaging rule.
    sbp_1 = sex_specific("wbp9", "mbp9")
    dbp_1 = sex_specific("wbp10", "mbp10")
    sbp_2 = sex_specific("wbp13", "mbp13")
    dbp_2 = sex_specific("wbp14", "mbp14")
    sbp_3 = sex_specific("wbp22", "mbp22")
    dbp_3 = sex_specific("wbp23", "mbp23")
    sbp_final = sex_specific("wbp24", "mbp24")
    dbp_final = sex_specific("wbp25", "mbp25")

    glucose_mgdl = sex_specific("sb267", "sb367")
    glucose_mmol = sex_specific("sb267g", "sb367g")
    diabetes_history = sex_specific("sb236", "sb336")
    diabetes_last12m = sex_specific("sb238", "sb338")
    diabetes_med = sex_specific("sb240", "sb340")
    htn_history = sex_specific("wbp16", "mbp16")
    htn_med = sex_specific("wbp19", "mbp19")
    bp_consent = sex_specific("wbp2", "mbp2")
    glucose_consent = sex_specific("sb257a", "sb357a")
    glucose_last_ate = sex_specific("sb261a", "sb361a")
    glucose_last_drink = sex_specific("sb262a", "sb362a")

    # Conservative range filters create *_candidate columns, while retaining the
    # corresponding unfiltered normalized values for audit. They are not a substitute
    # for the study's specific missing-code and measurement-result checks.
    def in_range(s: pd.Series, lo: float, hi: float) -> pd.Series:
        return s.where(s.between(lo, hi))

    household_id = df["hhid"].astype("string") if "hhid" in df else (
        numeric_series(df, "hv001").astype("Int64").astype(str) + "_" +
        numeric_series(df, "hv002").astype("Int64").astype(str)
    )
    participant_id = household_id.astype("string") + "_" + numeric_series(df, "hvidx").astype("Int64").astype("string")
    result = pd.DataFrame({
        "participant_id": participant_id,
        "household_id": household_id,
        "country": "Bangladesh",
        "survey": "BDHS_2022",
        "source_record": "BDPR81FL",
        "cluster_id": numeric_series(df, "hv001"),
        "psu": numeric_series(df, "hv021"),
        "stratum": numeric_series(df, "hv022"),
        "household_weight_raw": numeric_series(df, "hv005"),
        "household_weight_scaled": numeric_series(df, "hv005") / 1_000_000.0,
        "division_code": numeric_series(df, "hv024"),
        "residence_type_code": numeric_series(df, "hv025"),
        "sex_code": sex,
        "age_years": age,
        "selected_for_bp_glucose_subsample": numeric_series(df, "shbpbg"),
        "height_weight_measurement_result_code": sex_specific("ha13", "hb13"),
        "weight_raw": weight_raw,
        "weight_kg_provisional": in_range(weight_kg, 20, 250),
        "height_raw": height_raw,
        "height_cm_provisional": in_range(height_cm, 100, 230),
        "bmi_raw": bmi_raw,
        "bmi_provisional": in_range(bmi, 10, 80),
        "sbp_reading1_mmhg": in_range(sbp_1, 50, 300),
        "dbp_reading1_mmhg": in_range(dbp_1, 20, 200),
        "sbp_reading2_mmhg": in_range(sbp_2, 50, 300),
        "dbp_reading2_mmhg": in_range(dbp_2, 20, 200),
        "sbp_reading3_mmhg": in_range(sbp_3, 50, 300),
        "dbp_reading3_mmhg": in_range(dbp_3, 20, 200),
        "sbp_final_survey_mmhg": in_range(sbp_final, 50, 300),
        "dbp_final_survey_mmhg": in_range(dbp_final, 20, 200),
        "bp_consent_code": bp_consent,
        "hypertension_history_code": htn_history,
        "hypertension_medication_current_code": htn_med,
        "glucose_mg_dl_provisional": in_range(glucose_mgdl, 20, 700),
        "glucose_mmol_l_provisional": in_range(glucose_mmol, 1, 40),
        "glucose_consent_code": glucose_consent,
        "glucose_time_since_last_ate_code": glucose_last_ate,
        "glucose_time_since_last_drink_code": glucose_last_drink,
        "diabetes_history_code": diabetes_history,
        "diabetes_diagnosed_last12m_code": diabetes_last12m,
        "diabetes_medication_current_code": diabetes_med,
    })
    # Limit to adults for the first adult-screening candidate export; raw source
    # data remains untouched in the original DTA file.
    result = result.loc[result["age_years"].ge(18)].copy()
    result.to_csv(out_dir / "BD2022_PR_harmonized_candidates.csv", index=False, encoding="utf-8-sig")

    crosswalk = [
        ("age_years", "ha1 for women / hb1 for men; fallback hv105", "years", "A", "Direct age in years; verify special missing codes from value labels."),
        ("sex_code", "hv104", "1=male, 2=female (verify labels)", "A", "Keep numeric code and value labels."),
        ("weight_kg_provisional", "ha2 for women / hb2 for men", "kg; stored in tenths, divide by 10", "B", "Provisional scale conversion; confirm against questionnaire/codebook and ranges."),
        ("height_cm_provisional", "ha3 for women / hb3 for men", "cm; stored in tenths, divide by 10", "B", "Provisional scale conversion; confirm against questionnaire/codebook and ranges."),
        ("bmi_provisional", "ha40 for women / hb40 for men", "kg/m2; stored in hundredths, divide by 100", "B", "Provisional scale conversion; verify special values and measurement flags."),
        ("sbp_final_survey_mmhg", "wbp24 for women / mbp24 for men", "mmHg", "B", "Codebook calls this final systolic BP; measurement protocol differs from NHANES readings."),
        ("dbp_final_survey_mmhg", "wbp25 for women / mbp25 for men", "mmHg", "B", "Codebook calls this final diastolic BP; measurement protocol differs from NHANES readings."),
        ("sbp_reading1_mmhg", "wbp9 / mbp9", "mmHg", "B", "First BP reading; retain consent and result codes."),
        ("dbp_reading1_mmhg", "wbp10 / mbp10", "mmHg", "B", "First BP reading; retain consent and result codes."),
        ("sbp_reading2_mmhg", "wbp13 / mbp13", "mmHg", "B", "Second BP reading."),
        ("dbp_reading2_mmhg", "wbp14 / mbp14", "mmHg", "B", "Second BP reading."),
        ("sbp_reading3_mmhg", "wbp22 / mbp22", "mmHg", "B", "Third BP reading."),
        ("dbp_reading3_mmhg", "wbp23 / mbp23", "mmHg", "B", "Third BP reading."),
        ("glucose_mg_dl_provisional", "sb267 for women / sb367 for men", "mg/dL", "C", "Plasma glucose measured; do not call it fasting until fasting/time-since-food coding is verified."),
        ("glucose_mmol_l_provisional", "sb267g for women / sb367g for men", "mmol/L", "C", "Same plasma glucose in mmol/L; cross-check conversion."),
        ("diabetes_history_code", "sb236 for women / sb336 for men", "survey response code", "C", "Self-reported diagnosis; inspect value labels before recoding."),
        ("hypertension_history_code", "wbp16 for women / mbp16 for men", "survey response code", "C", "Self-reported diagnosis; inspect value labels before recoding."),
        ("household_weight_scaled", "hv005", "household weight / 1,000,000", "C", "Household weight only; determine correct biomarker-sub-sample weighting before population estimates."),
        ("psu", "hv021", "PSU code", "A", "Preserve for survey-design evaluation."),
        ("stratum", "hv022", "stratum code", "A", "Preserve for survey-design evaluation."),
    ]
    pd.DataFrame(crosswalk, columns=["canonical_candidate", "DHS_variable", "unit_or_coding", "comparability_grade", "review_note"]).to_csv(
        out_dir / "BD2022_PR_crosswalk.csv", index=False, encoding="utf-8-sig"
    )

    report = [
        "BANGLADESH DHS 2022 - QUICK PR RECODE AUDIT",
        f"Input: {dta_path}",
        f"Rows: {len(df):,}",
        f"Columns: {len(df.columns):,}",
        f"Adult candidate rows (age >=18): {len(result):,}",
        f"Candidate variables present: {len(present)} / {len(candidate_vars)}",
        "Missing candidate variables: " + (", ".join(absent) if absent else "None"),
        "",
        "Outputs:",
        "BD2022_PR_variable_dictionary.csv",
        "BD2022_PR_value_labels.csv",
        "BD2022_PR_variable_profile.csv",
        "BD2022_PR_harmonized_candidates.csv",
        "BD2022_PR_crosswalk.csv",
        "",
        "IMPORTANT: Candidate values are not clinical labels. Review variable value labels, measurement-result flags, consent, glucose fasting/time-since-food status, sampling weights and comparability before model training.",
    ]
    (out_dir / "AUDIT_README.txt").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))
    print(f"\nSaved outputs to: {out_dir}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
