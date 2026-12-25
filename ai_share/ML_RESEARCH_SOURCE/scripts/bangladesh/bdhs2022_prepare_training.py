#!/usr/bin/env python3
"""Prepare a local adult biomarker candidate dataset from Bangladesh DHS 2022 PR recode.

This script DOES NOT upload or transmit data and does not train a model.
It reads BDPR81FL.DTA and writes individual-level candidate data locally plus
aggregate-only audit summaries. Keep the individual-level CSV private.

Targets:
- htn_bdhs_report_label: BDHS 2022 report definition: average BP >=140/90 OR
  currently taking antihypertensive medication. Average readings 2 and 3;
  use whichever is available; fall back to reading 1 if neither 2 nor 3 exists.
- htn_v3_comparable_proxy: >=130 systolic OR >=80 diastolic OR ever told
  hypertension. This approximates the existing OneHealthNet v3 label definition.
- diabetes_bdhs_report_label: fasting glucose >=7.0 mmol/L OR currently taking
  medication for high blood glucose/diabetes. Requires >=8h fasting indicator.
- diabetes_v3_comparable_proxy: fasting glucose >=7.0 mmol/L OR ever told
  high blood glucose/diabetes. Not an exact replica of the NHANES label because
  DHS has no HbA1c in this record.

These are survey-derived research labels, not clinical diagnoses.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

try:
    import pyreadstat
except ImportError as exc:
    raise SystemExit("Missing dependencies. Run: python -m pip install pyreadstat pandas numpy") from exc


def num(df: pd.DataFrame, col: str) -> pd.Series:
    if col not in df.columns:
        return pd.Series(np.nan, index=df.index, dtype="float64")
    return pd.to_numeric(df[col], errors="coerce").astype("float64")


def by_sex(df: pd.DataFrame, female_col: str, male_col: str, sex: pd.Series) -> pd.Series:
    f = num(df, female_col).where(sex.eq(2))
    m = num(df, male_col).where(sex.eq(1))
    return f.combine_first(m)


def valid_range(s: pd.Series, lo: float, hi: float) -> pd.Series:
    return s.where(s.between(lo, hi))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dta", help="Path to BDPR81FL.DTA")
    ap.add_argument("--out", default=None, help="Output folder; default next to DTA")
    args = ap.parse_args()
    dta = Path(args.dta).expanduser().resolve()
    if not dta.is_file():
        raise SystemExit(f"DTA file not found: {dta}")
    out = Path(args.out).expanduser().resolve() if args.out else dta.parent / "BD2022_TRAINING_PREP"
    out.mkdir(parents=True, exist_ok=True)

    print(f"Reading {dta} ...", flush=True)
    df, meta = pyreadstat.read_dta(str(dta), apply_value_formats=False)
    required = ["hv104", "hv105", "shbpbg", "hv001", "hv002", "hvidx", "hv005", "hv021", "hv022"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise SystemExit("Required variables missing from DTA: " + ", ".join(missing))

    sex = num(df, "hv104")
    age_roster = num(df, "hv105").where(num(df, "hv105").between(0, 95))
    age_interview = by_sex(df, "ha1", "hb1", sex).where(by_sex(df, "ha1", "hb1", sex).between(0, 110))
    age = age_interview.combine_first(age_roster)
    selected = num(df, "shbpbg").eq(1)
    adult = age.ge(18) & age.notna()
    d = df.loc[selected & adult].copy()
    sex = sex.loc[d.index]
    age = age.loc[d.index]

    def s(f, m):
        return by_sex(d, f, m, sex)

    # Anthropometry. DHS stores weight and height in tenths, BMI in hundredths.
    hw_result = s("ha13", "hb13")
    weight_raw = s("ha2", "hb2")
    height_raw = s("ha3", "hb3")
    bmi_raw = s("ha40", "hb40")
    # Retain measurements only when result-of-measurement says "measured" (0).
    hw_ok = hw_result.eq(0)
    weight_kg = valid_range(weight_raw / 10.0, 20, 250).where(hw_ok)
    height_cm = valid_range(height_raw / 10.0, 100, 230).where(hw_ok)
    bmi = valid_range(bmi_raw / 100.0, 10, 80).where(hw_ok)

    # Blood pressure: values 994-996 etc are special codes, excluded by plausible range.
    sbp1 = valid_range(s("wbp9", "mbp9"), 50, 300)
    dbp1 = valid_range(s("wbp10", "mbp10"), 20, 200)
    sbp2 = valid_range(s("wbp13", "mbp13"), 50, 300)
    dbp2 = valid_range(s("wbp14", "mbp14"), 20, 200)
    sbp3 = valid_range(s("wbp22", "mbp22"), 50, 300)
    dbp3 = valid_range(s("wbp23", "mbp23"), 20, 200)
    # BDHS report: average readings 2 and 3; if unavailable use first reading.
    sbp23 = pd.concat([sbp2, sbp3], axis=1).mean(axis=1, skipna=True)
    dbp23 = pd.concat([dbp2, dbp3], axis=1).mean(axis=1, skipna=True)
    sbp_avg = sbp23.combine_first(sbp1)
    dbp_avg = dbp23.combine_first(dbp1)
    htn_history = s("wbp16", "mbp16").where(lambda x: x.isin([0, 1]))
    htn_meds = s("wbp19", "mbp19").where(lambda x: x.isin([0, 1]))
    bp_measured = sbp_avg.notna() | dbp_avg.notna()
    htn_report = pd.Series(np.nan, index=d.index, dtype="float64")
    htn_positive = sbp_avg.ge(140) | dbp_avg.ge(90) | htn_meds.eq(1)
    htn_report.loc[htn_positive] = 1
    # A negative requires an actual valid BP measurement; medication=no alone
    # cannot classify an unmeasured participant as non-hypertensive.
    htn_report.loc[bp_measured & ~htn_positive] = 0

    # Approximate the legacy v3 threshold/diagnosis definition for comparison.
    htn_common_known = sbp_avg.notna() | dbp_avg.notna() | htn_history.notna()
    htn_common_positive = sbp_avg.ge(130) | dbp_avg.ge(80) | htn_history.eq(1)
    htn_common = pd.Series(np.nan, index=d.index, dtype="float64")
    htn_common.loc[htn_common_known & htn_common_positive] = 1
    htn_common.loc[htn_common_known & ~htn_common_positive] = 0

    # Glucose and fasting indicators. A/B/C = first/second/third appointment.
    glucose_mgdl = valid_range(s("sb267", "sb367"), 20, 700)
    glucose_mmol = valid_range(s("sb267g", "sb367g"), 1, 40)
    # Cross-check mmol/L from mg/dL if one side is absent; do not replace valid source readings.
    glucose_mmol = glucose_mmol.combine_first(glucose_mgdl / 18.0182)
    fasting_flags = pd.concat([
        s("sb263a", "sb363a"),
        s("sb263b", "sb363b"),
        s("sb263c", "sb363c"),
    ], axis=1)
    fasting_confirmed = fasting_flags.eq(1).any(axis=1)
    diabetes_history = s("sb236", "sb336").where(lambda x: x.isin([0, 1]))
    diabetes_meds = s("sb240", "sb340").where(lambda x: x.isin([0, 1]))
    diabetes_report = pd.Series(np.nan, index=d.index, dtype="float64")
    diabetes_report.loc[diabetes_meds.eq(1)] = 1
    valid_fasting_glucose = fasting_confirmed & glucose_mmol.notna()
    diabetes_report.loc[valid_fasting_glucose & diabetes_meds.ne(1)] = glucose_mmol.loc[valid_fasting_glucose & diabetes_meds.ne(1)].ge(7.0).astype(float)

    # Approximate legacy v3 definition using glucose plus reported diagnosis.
    diabetes_common = pd.Series(np.nan, index=d.index, dtype="float64")
    common_known = valid_fasting_glucose | diabetes_history.notna()
    common_positive = (valid_fasting_glucose & glucose_mmol.ge(7.0)) | diabetes_history.eq(1)
    diabetes_common.loc[common_known & common_positive] = 1
    diabetes_common.loc[common_known & ~common_positive] = 0

    household_weight = num(d, "hv005")
    outdf = pd.DataFrame({
        "source_row": np.arange(len(d), dtype=np.int64),
        "country": "Bangladesh",
        "survey": "BDHS_2022",
        "age_years": age,
        "sex_code": sex,
        "division_code": num(d, "hv024"),
        "residence_code": num(d, "hv025"),
        "psu": num(d, "hv021"),
        "stratum": num(d, "hv022"),
        "household_weight_raw": household_weight,
        "household_weight_scaled_provisional": household_weight / 1_000_000.0,
        "selected_bp_glucose_subsample": num(d, "shbpbg"),
        "height_weight_result_code": hw_result,
        "weight_kg": weight_kg,
        "height_cm": height_cm,
        "bmi_kg_m2": bmi,
        "sbp_reading1_mmhg": sbp1,
        "dbp_reading1_mmhg": dbp1,
        "sbp_reading2_mmhg": sbp2,
        "dbp_reading2_mmhg": dbp2,
        "sbp_reading3_mmhg": sbp3,
        "dbp_reading3_mmhg": dbp3,
        "sbp_avg_bdhs_mmhg": sbp_avg,
        "dbp_avg_bdhs_mmhg": dbp_avg,
        "hypertension_history_yesno": htn_history,
        "hypertension_current_meds_yesno": htn_meds,
        "htn_bdhs_report_label": htn_report,
        "htn_v3_comparable_proxy": htn_common,
        "fasting_confirmed_8h": fasting_confirmed.astype("int8"),
        "fasting_glucose_mg_dl": glucose_mgdl,
        "fasting_glucose_mmol_l": glucose_mmol.where(fasting_confirmed),
        "diabetes_history_yesno": diabetes_history,
        "diabetes_current_meds_yesno": diabetes_meds,
        "diabetes_bdhs_report_label": diabetes_report,
        "diabetes_v3_comparable_proxy": diabetes_common,
    })

    # Outputs with participant-level rows remain local. Do not share them.
    data_path = out / "BD2022_adult_biomarker_candidates_LOCAL.csv"
    outdf.to_csv(data_path, index=False, encoding="utf-8-sig")

    summary_rows = []
    for sex_code, sex_name in [(2, "women"), (1, "men")]:
        g = outdf.loc[outdf["sex_code"].eq(sex_code)]
        summary_rows.append({
            "sex": sex_name,
            "adult_selected_subsample_n": len(g),
            "bp_any_valid_measurement_n": int((g["sbp_avg_bdhs_mmhg"].notna() | g["dbp_avg_bdhs_mmhg"].notna()).sum()),
            "htn_bdhs_label_known_n": int(g["htn_bdhs_report_label"].notna().sum()),
            "htn_bdhs_positive_n": int(g["htn_bdhs_report_label"].eq(1).sum()),
            "glucose_fast_8h_valid_n": int((g["fasting_confirmed_8h"].eq(1) & g["fasting_glucose_mmol_l"].notna()).sum()),
            "diabetes_bdhs_label_known_n": int(g["diabetes_bdhs_report_label"].notna().sum()),
            "diabetes_bdhs_positive_n": int(g["diabetes_bdhs_report_label"].eq(1).sum()),
            "htn_v3_proxy_known_n": int(g["htn_v3_comparable_proxy"].notna().sum()),
            "diabetes_v3_proxy_known_n": int(g["diabetes_v3_comparable_proxy"].notna().sum()),
        })
    pd.DataFrame(summary_rows).to_csv(out / "BD2022_aggregate_label_summary.csv", index=False, encoding="utf-8-sig")

    notes = """BANGLADESH DHS 2022 - ADULT BIOMARKER CANDIDATE PREPARATION

Input: BDPR81FL.DTA
Subset: adult household members (age >=18) in households selected for BP/glucose (shbpbg=1).

IMPORTANT:
- Individual-level CSV is confidential survey microdata. Keep it on your computer; do not upload or redistribute it.
- hv005 is retained as the household weight, but no biomarker-sub-sample weight has been validated here.
  Do not use the provisional weight field for population estimates until survey documentation/weighting is verified.
- BP labels follow the BDHS 2022 report definition (average readings 2/3, fallback as documented;
  SBP >=140 or DBP >=90 or currently taking antihypertensive medication). This is a cross-sectional
  survey classification, not a clinical diagnosis.
- The v3-comparable BP proxy uses >=130/80 or self-reported hypertension. Verify common definitions
  against the NHANES training labels before fine-tuning.
- Diabetes BDHS report label uses fasting glucose >=7.0 mmol/L or current diabetes medication.
  Fasting must be >=8 hours according to appointment flag. This differs from the existing NHANES
  label, which also uses HbA1c and self-reported diagnosis. The v3-comparable proxy uses fasting
  glucose >=7.0 mmol/L or self-reported diagnosis but is still not exact (DHS has no HbA1c here).
- Do not use any label-defining feature as a predictor for that disease. For hypertension exclude
  BP readings, hypertension history and current BP medication. For diabetes exclude fasting glucose,
  diabetes history and diabetes medication.
- Do not fine-tune the production four-seed ensemble until feature order, preprocessing, label
  definitions, survey weights, and train/validation/test split are reconciled.
"""
    (out / "BD2022_PREPARATION_NOTES.txt").write_text(notes, encoding="utf-8")

    print("\nPreparation complete.")
    print(f"Candidate records: {len(outdf):,}")
    print(f"Local participant data: {data_path}")
    print(f"Aggregate summary: {out / 'BD2022_aggregate_label_summary.csv'}")
    print(f"Notes: {out / 'BD2022_PREPARATION_NOTES.txt'}")
    print("Keep the LOCAL participant CSV private. Only share aggregate summary + notes.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
