#!/usr/bin/env python3
"""Create a checked Bangladesh DHS 2022 adult biomarker candidate file.

Reads BDPR81FL.DTA locally. No network access, no upload, no participant-level
records are printed. Writes a local participant CSV and aggregate audit files.

The key correction versus v1 is that fasting status is matched to the actual
blood-glucose-test date and its corresponding appointment. It is NOT inferred
from any of the three appointment fasting flags.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import numpy as np
import pandas as pd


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


def make_date(day: pd.Series, month: pd.Series, year: pd.Series) -> pd.Series:
    # Stata special missing codes (99 / 9999) become NaT through validation.
    d = day.where(day.between(1, 31))
    m = month.where(month.between(1, 12))
    y = year.where(year.between(2000, 2035))
    return pd.to_datetime(pd.DataFrame({"year": y, "month": m, "day": d}), errors="coerce")


def matched_fasting_status(df: pd.DataFrame, sex: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Return (8h status: 1/0/NaN, appointment number: 1/2/3/NaN)."""
    test_day = by_sex(df, "sb266d", "sb366d", sex)
    test_month = by_sex(df, "sb266m", "sb366m", sex)
    test_year = by_sex(df, "sb266y", "sb366y", sex)
    test_date = make_date(test_day, test_month, test_year)

    fasting_out = pd.Series(np.nan, index=df.index, dtype="float64")
    appointment_out = pd.Series(np.nan, index=df.index, dtype="float64")

    matched_codes = []
    for appt in (1, 2, 3):
        appt_date = make_date(
            by_sex(df, f"sb258d{appt}", f"sb358d{appt}", sex),
            by_sex(df, f"sb258m{appt}", f"sb358m{appt}", sex),
            by_sex(df, f"sb258y{appt}", f"sb358y{appt}", sex),
        )
        fasting_code = by_sex(df, f"sb263{'abc'[appt-1]}", f"sb363{'abc'[appt-1]}", sex)
        matched = test_date.notna() & appt_date.eq(test_date)
        code = fasting_code.where(fasting_code.isin([1, 2]))
        matched_codes.append((appt, matched, code))

    for idx in df.index:
        matches = [(a, int(c.loc[idx])) for a, m, c in matched_codes if bool(m.loc[idx]) and pd.notna(c.loc[idx])]
        if len(matches) == 1:
            appointment_out.loc[idx] = matches[0][0]
            fasting_out.loc[idx] = 1.0 if matches[0][1] == 1 else 0.0
        elif len(matches) > 1:
            # Duplicate appointment dates are only accepted if all recorded fasting
            # responses agree; otherwise fasting status remains unknown.
            codes = {code for _, code in matches}
            if len(codes) == 1:
                appointment_out.loc[idx] = matches[0][0]
                fasting_out.loc[idx] = 1.0 if matches[0][1] == 1 else 0.0
    return fasting_out, appointment_out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dta", help="Path to BDPR81FL.DTA")
    ap.add_argument("--out", default=None, help="Output directory; defaults beside the DTA")
    args = ap.parse_args()
    dta = Path(args.dta).expanduser().resolve()
    if not dta.is_file():
        raise SystemExit(f"DTA file not found: {dta}")
    out = Path(args.out).expanduser().resolve() if args.out else dta.parent / "BD2022_TRAINING_PREP_V4"
    out.mkdir(parents=True, exist_ok=True)

    try:
        import pyreadstat
    except ImportError as exc:
        raise SystemExit("Install dependencies first: python -m pip install pyreadstat pandas numpy") from exc

    print(f"Reading {dta} ...", flush=True)
    df, meta = pyreadstat.read_dta(str(dta), apply_value_formats=False)
    required = ["hv104", "hv105", "shbpbg", "hv005", "hv021", "hv022",
                "ha1", "hb1", "ha2", "hb2", "ha3", "hb3", "ha13", "hb13",
                "hv009", "ha40", "hb40", "wbp9", "mbp9", "wbp10", "mbp10",
                "wbp13", "mbp13", "wbp14", "mbp14", "wbp22", "mbp22",
                "wbp23", "mbp23", "sb236", "sb336", "sb239", "sb339", "sb240", "sb340",
                "wbp18", "mbp18", "wbp19", "mbp19",
                "sb267", "sb367", "sb267g", "sb367g"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise SystemExit("Required variables missing from DTA: " + ", ".join(missing))

    sex_all = num(df, "hv104")
    age_roster = num(df, "hv105").where(num(df, "hv105").between(0, 94))
    age_interview_raw = by_sex(df, "ha1", "hb1", sex_all)
    age_interview = age_interview_raw.where(age_interview_raw.between(0, 110))
    age_all = age_interview.combine_first(age_roster)
    selected = num(df, "shbpbg").eq(1)
    adult = age_all.ge(18) & age_all.notna()
    keep = selected & adult & sex_all.isin([1, 2])
    d = df.loc[keep].copy()
    sex = sex_all.loc[d.index]
    age = age_all.loc[d.index]
    print(f"Adult selected biomarker sample: {len(d):,}", flush=True)

    def s(female: str, male: str) -> pd.Series:
        return by_sex(d, female, male, sex)

    # Anthropometry: DHS recode stores these to one decimal (weight/height)
    # and two decimals (BMI); convert to standard NHANES units.
    hw_result = s("ha13", "hb13")
    hw_ok = hw_result.eq(0)  # value label: 0 = Measured
    weight_kg = valid_range(s("ha2", "hb2") / 10.0, 20, 250).where(hw_ok)
    height_cm = valid_range(s("ha3", "hb3") / 10.0, 100, 230).where(hw_ok)
    bmi = valid_range(s("ha40", "hb40") / 100.0, 10, 80).where(hw_ok)

    # BP readings 2 and 3 are averaged; if both are absent, use reading 1.
    sbp1 = valid_range(s("wbp9", "mbp9"), 50, 300)
    dbp1 = valid_range(s("wbp10", "mbp10"), 20, 200)
    sbp2 = valid_range(s("wbp13", "mbp13"), 50, 300)
    dbp2 = valid_range(s("wbp14", "mbp14"), 20, 200)
    sbp3 = valid_range(s("wbp22", "mbp22"), 50, 300)
    dbp3 = valid_range(s("wbp23", "mbp23"), 20, 200)
    sbp23 = pd.concat([sbp2, sbp3], axis=1).mean(axis=1, skipna=True)
    dbp23 = pd.concat([dbp2, dbp3], axis=1).mean(axis=1, skipna=True)
    sbp_avg = sbp23.combine_first(sbp1)
    dbp_avg = dbp23.combine_first(dbp1)
    bp_measured = sbp_avg.notna() | dbp_avg.notna()
    htn_history = s("wbp16", "mbp16").where(lambda x: x.isin([0, 1]))
    htn_prescribed = s("wbp18", "mbp18").where(lambda x: x.isin([0, 1]))
    htn_taking = s("wbp19", "mbp19").where(lambda x: x.isin([0, 1]))
    # wbp19/mbp19 are asked conditionally after prescription. A skipped
    # medication item is not a positive response. Resolve known-no medication
    # from prescription=no, taking=no, or no prior hypertension diagnosis.
    htn_meds_yes = htn_prescribed.eq(1) & htn_taking.eq(1)
    htn_meds_no = htn_prescribed.eq(0) | (htn_prescribed.eq(1) & htn_taking.eq(0))
    htn_meds_no |= htn_history.eq(0) & htn_prescribed.isna()
    htn_meds_known = htn_meds_yes | htn_meds_no
    htn_meds = pd.Series(np.nan, index=d.index, dtype="float64")
    htn_meds.loc[htn_meds_yes] = 1.0
    htn_meds.loc[htn_meds_no] = 0.0

    htn_report = pd.Series(np.nan, index=d.index, dtype="float64")
    htn_high_report = sbp_avg.ge(140) | dbp_avg.ge(90)
    htn_report_positive = htn_high_report | htn_meds_yes
    htn_report_negative = bp_measured & htn_meds_known & ~htn_report_positive
    htn_report.loc[htn_report_positive] = 1.0
    htn_report.loc[htn_report_negative] = 0.0

    htn_common = pd.Series(np.nan, index=d.index, dtype="float64")
    htn_common_known = bp_measured | htn_history.notna()
    htn_common_positive = sbp_avg.ge(130) | dbp_avg.ge(80) | htn_history.eq(1)
    htn_common.loc[htn_common_known & htn_common_positive] = 1
    htn_common.loc[htn_common_known & ~htn_common_positive] = 0

    # Glucose: use the appointment fasting flag for the actual glucose-test date.
    glucose_mgdl = valid_range(s("sb267", "sb367"), 20, 700)
    glucose_mmol_raw = valid_range(s("sb267g", "sb367g"), 1, 40)
    glucose_mmol = glucose_mmol_raw.combine_first(glucose_mgdl / 18.0182)
    fasting_8h, test_appointment = matched_fasting_status(d, sex)
    glucose_fast_valid = fasting_8h.eq(1) & glucose_mmol.notna()
    glucose_fast_mmol = glucose_mmol.where(glucose_fast_valid)

    diabetes_history = s("sb236", "sb336").where(lambda x: x.isin([0, 1]))
    diabetes_prescribed = s("sb239", "sb339").where(lambda x: x.isin([0, 1]))
    diabetes_taking = s("sb240", "sb340").where(lambda x: x.isin([0, 1]))
    # sb240/sb340 are conditional on a prescription question. Treat the
    # skip pattern explicitly so undiagnosed respondents are not all left
    # unlabelled when fasting glucose is below threshold.
    diabetes_meds_yes = diabetes_prescribed.eq(1) & diabetes_taking.eq(1)
    diabetes_meds_no = diabetes_prescribed.eq(0) | (diabetes_prescribed.eq(1) & diabetes_taking.eq(0))
    diabetes_meds_no |= diabetes_history.eq(0) & diabetes_prescribed.isna()
    diabetes_meds_known = diabetes_meds_yes | diabetes_meds_no
    diabetes_meds = pd.Series(np.nan, index=d.index, dtype="float64")
    diabetes_meds.loc[diabetes_meds_yes] = 1.0
    diabetes_meds.loc[diabetes_meds_no] = 0.0

    diabetes_report = pd.Series(np.nan, index=d.index, dtype="float64")
    diabetes_high = glucose_fast_valid & glucose_fast_mmol.ge(7.0)
    diabetes_report_positive = diabetes_high | diabetes_meds_yes
    diabetes_report_negative = glucose_fast_valid & diabetes_meds_known & ~diabetes_report_positive
    diabetes_report.loc[diabetes_report_positive] = 1.0
    diabetes_report.loc[diabetes_report_negative] = 0.0

    diabetes_common = pd.Series(np.nan, index=d.index, dtype="float64")
    diabetes_common_known = glucose_fast_valid | diabetes_history.notna()
    diabetes_common_positive = (glucose_fast_valid & glucose_fast_mmol.ge(7.0)) | diabetes_history.eq(1)
    diabetes_common.loc[diabetes_common_known & diabetes_common_positive] = 1
    diabetes_common.loc[diabetes_common_known & ~diabetes_common_positive] = 0

    outdf = pd.DataFrame({
        "source_row": np.arange(len(d), dtype=np.int64),
        "country": "Bangladesh", "survey": "BDHS_2022",
        "age_years": age.to_numpy(), "sex_code": sex.to_numpy(),
        "household_size": num(d, "hv009").where(num(d, "hv009").between(1, 50)).to_numpy(),
        "division_code": num(d, "hv024").to_numpy(),
        "residence_code": num(d, "hv025").to_numpy(),
        "psu": num(d, "hv021").to_numpy(), "stratum": num(d, "hv022").to_numpy(),
        "household_weight_raw": num(d, "hv005").to_numpy(),
        "selected_bp_glucose_subsample": num(d, "shbpbg").to_numpy(),
        "height_weight_result_code": hw_result.to_numpy(),
        "weight_kg": weight_kg.to_numpy(), "height_cm": height_cm.to_numpy(),
        "bmi_kg_m2": bmi.to_numpy(),
        "sbp_reading1_mmhg": sbp1.to_numpy(), "dbp_reading1_mmhg": dbp1.to_numpy(),
        "sbp_reading2_mmhg": sbp2.to_numpy(), "dbp_reading2_mmhg": dbp2.to_numpy(),
        "sbp_reading3_mmhg": sbp3.to_numpy(), "dbp_reading3_mmhg": dbp3.to_numpy(),
        "sbp_avg_23_or_1_mmhg": sbp_avg.to_numpy(), "dbp_avg_23_or_1_mmhg": dbp_avg.to_numpy(),
        "hypertension_history_yesno": htn_history.to_numpy(),
        "hypertension_prescribed_meds_yesno": htn_prescribed.to_numpy(),
        "hypertension_taking_meds_raw_yesno": htn_taking.to_numpy(),
        "hypertension_current_meds_yesno": htn_meds.to_numpy(),
        "htn_bdhs_report_label": htn_report.to_numpy(),
        "htn_v3_comparable_proxy": htn_common.to_numpy(),
        "glucose_test_appointment_no": test_appointment.to_numpy(),
        "fasting_confirmed_8h": fasting_8h.to_numpy(),
        "fasting_glucose_mg_dl_raw": glucose_mgdl.to_numpy(),
        "fasting_glucose_mmol_l": glucose_fast_mmol.to_numpy(),
        "diabetes_history_yesno": diabetes_history.to_numpy(),
        "diabetes_prescribed_meds_yesno": diabetes_prescribed.to_numpy(),
        "diabetes_taking_meds_raw_yesno": diabetes_taking.to_numpy(),
        "diabetes_current_meds_yesno": diabetes_meds.to_numpy(),
        "diabetes_bdhs_report_label": diabetes_report.to_numpy(),
        "diabetes_v3_comparable_proxy": diabetes_common.to_numpy(),
    })

    data_path = out / "BD2022_adult_biomarker_candidates_LOCAL.csv"
    outdf.to_csv(data_path, index=False, encoding="utf-8-sig")

    # Aggregate-only audit; no direct identifiers or participant rows exported.
    summary_rows = []
    for sex_code, sex_name in [(2, "women"), (1, "men")]:
        g = outdf.loc[outdf.sex_code.eq(sex_code)]
        summary_rows.append({
            "sex": sex_name,
            "adult_selected_subsample_n": len(g),
            "valid_measured_anthropometry_n": int(g.height_weight_result_code.eq(0).sum()),
            "bp_any_valid_n": int((g.sbp_avg_23_or_1_mmhg.notna() | g.dbp_avg_23_or_1_mmhg.notna()).sum()),
            "htn_common_known_n": int(g.htn_v3_comparable_proxy.notna().sum()),
            "htn_common_positive_n": int(g.htn_v3_comparable_proxy.eq(1).sum()),
            "htn_report_known_n": int(g.htn_bdhs_report_label.notna().sum()),
            "htn_report_positive_n": int(g.htn_bdhs_report_label.eq(1).sum()),
            "glucose_test_date_matched_n": int(g.glucose_test_appointment_no.notna().sum()),
            "fasting_8h_confirmed_n": int(g.fasting_confirmed_8h.eq(1).sum()),
            "fasting_under_8h_n": int(g.fasting_confirmed_8h.eq(0).sum()),
            "fasting_status_unmatched_or_unknown_n": int(g.fasting_confirmed_8h.isna().sum()),
            "diabetes_common_known_n": int(g.diabetes_v3_comparable_proxy.notna().sum()),
            "diabetes_common_positive_n": int(g.diabetes_v3_comparable_proxy.eq(1).sum()),
            "diabetes_report_known_n": int(g.diabetes_bdhs_report_label.notna().sum()),
            "diabetes_report_positive_n": int(g.diabetes_bdhs_report_label.eq(1).sum()),
        })
    summary = pd.DataFrame(summary_rows)
    summary.to_csv(out / "BD2022_aggregate_label_summary.csv", index=False, encoding="utf-8-sig")

    # Feature profile for five candidate common predictors, aggregate only.
    profile_rows = []
    for col in ["age_years", "sex_code", "household_size", "weight_kg", "height_cm", "bmi_kg_m2",
                "sbp_reading1_mmhg", "dbp_reading1_mmhg",
                "sbp_reading2_mmhg", "dbp_reading2_mmhg",
                "sbp_reading3_mmhg", "dbp_reading3_mmhg"]:
        x = pd.to_numeric(outdf[col], errors="coerce")
        profile_rows.append({"feature": col, "n_nonmissing": int(x.notna().sum()),
                             "missing_pct": round(float(x.isna().mean() * 100), 2),
                             "min": float(x.min()) if x.notna().any() else np.nan,
                             "median": float(x.median()) if x.notna().any() else np.nan,
                             "max": float(x.max()) if x.notna().any() else np.nan})
    pd.DataFrame(profile_rows).to_csv(out / "BD2022_predictor_profile.csv", index=False)

    notes = f"""BDHS 2022 candidate-preparation v4\n\nInput: BDPR81FL.DTA\nAdult selected biomarker sample: {len(outdf):,}\n\nIMPORTANT CORRECTIONS / DEFINITIONS\n- Fasting status is linked by matching the actual glucose test date (sb266*/sb366*) to the corresponding appointment date (sb258*/sb358*). An arbitrary 'any appointment >=8h' rule is NOT used. Unmatched fasting status remains unknown.\n- Anthropometry is kept only when ha13/hb13 == 0 ('Measured'). Weight/height tenths and BMI hundredths are converted to kg/cm/kg m^-2, respectively. Check predictor profile ranges before training.\n- BP label uses mean of valid second/third readings, falling back to first if neither second nor third exists. All three raw readings are also retained as candidate predictors for non-hypertension heads.
- Household size (hv009) is retained as a candidate predictor corresponding to NHANES DMDHHSIZ.\n- Common hypertension proxy: SBP >=130 or DBP >=80 or prior diagnosis.\n- BDHS report hypertension label: SBP >=140 or DBP >=90 or currently taking BP medication. Uses wbp18/mbp18 (prescribed) and wbp19/mbp19 (taking) to resolve conditional skip patterns; negative requires measured BP and known no current medication.\n- Common diabetes proxy: fasting glucose >=7.0 mmol/L or prior diagnosis; label can be known from either fasting glucose or diagnosis history.\n- BDHS report diabetes label: fasting glucose >=7.0 mmol/L or current diabetes medication. Uses sb239/sb339 (prescribed) and sb240/sb340 (taking) to resolve conditional skip patterns; negative requires fasting glucose <7.0 and known no current medication.\n- These are survey-derived operational targets, not clinician-confirmed diagnoses.\n- Only use predictors with compatible definitions. Blood pressure is excluded from hypertension predictors; glucose/history/medication are excluded from diabetes predictors.\n- hv005 is a household weight. It is retained for audit only; it is NOT assumed to be the correct biomarker-sub-sample weight.\n- Keep participant-level CSV private and local. Do not put it in Git or upload it to a cloud notebook without permission.\n"""
    (out / "BD2022_PREPARATION_NOTES.txt").write_text(notes, encoding="utf-8")

    print("\nPreparation v4 complete.")
    print(f"Candidate records: {len(outdf):,}")
    print(f"Participant file (PRIVATE): {data_path}")
    print(f"Aggregate summary: {out / 'BD2022_aggregate_label_summary.csv'}")
    print(f"Predictor profile: {out / 'BD2022_predictor_profile.csv'}")
    print(f"Notes: {out / 'BD2022_PREPARATION_NOTES.txt'}")
    print("Share only aggregate files; keep the LOCAL participant CSV private.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
