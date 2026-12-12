#!/usr/bin/env python3
"""
OneHealthNet Stage 2: one-run, fail-closed BDHS 2022 <-> NHANES harmonisation.

What this does:
- Reads the deployed 104-feature order without changing it.
- Uses BDHS PR (person recode) as the adult biomarker-subsample base.
- Left-joins selected HR household context by hhid and IR women-record context
  by (cluster, household, member line), with duplicate/cardinality checks.
- Constructs comparable BDHS inputs only where definitions/units support it.
- Keeps all 104 canonical features and creates observed__ flags.
- Preserves additional BDHS-only covariates separately (not silently fed to
  the existing 104-feature model).
- Recreates the BDHS diabetes/hypertension operational labels used in V4.
- Stacks NHANES and BDHS into one local file with cohort-specific labels.
- Produces audit, coverage, crosswalk and limitation reports.

This is a data harmonisation export, NOT a clinical validation or approval to train.
Keep all participant-level outputs local/private. Do not upload DHS participant
data to cloud services without written permission covering that use.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

CANONICAL_COUNT = 104

# Exact canonical variables for which this BDHS recode package contains a
# comparable measurement or concept. DMDMARTL is applied only when its
# runtime value labels can be mapped unambiguously.
DIRECT_MAP_NOTES = {
    "BMXBMI": ("BDPR81FL.DTA", "ha40/hb40", "kg/m^2", "Measured BMI; source stores hundredths; require ha13/hb13 == 0."),
    "BMXHT": ("BDPR81FL.DTA", "ha3/hb3", "cm", "Measured height; source stores tenths of cm; require ha13/hb13 == 0."),
    "BMXWT": ("BDPR81FL.DTA", "ha2/hb2", "kg", "Measured weight; source stores tenths of kg; require ha13/hb13 == 0."),
    "BPXDI1": ("BDPR81FL.DTA", "wbp10/mbp10", "mmHg", "First measured diastolic BP reading."),
    "BPXDI2": ("BDPR81FL.DTA", "wbp14/mbp14", "mmHg", "Second measured diastolic BP reading."),
    "BPXDI3": ("BDPR81FL.DTA", "wbp23/mbp23", "mmHg", "Third measured diastolic BP reading."),
    "BPXSY1": ("BDPR81FL.DTA", "wbp9/mbp9", "mmHg", "First measured systolic BP reading."),
    "BPXSY2": ("BDPR81FL.DTA", "wbp13/mbp13", "mmHg", "Second measured systolic BP reading."),
    "BPXSY3": ("BDPR81FL.DTA", "wbp22/mbp22", "mmHg", "Third measured systolic BP reading."),
    "DMDHHSIZ": ("BDPR81FL.DTA", "hv009", "persons", "Household member count."),
    "RIAGENDR": ("BDPR81FL.DTA", "hv104", "NHANES codes 1/2", "Sex code aligned to NHANES: 1 male, 2 female."),
    "RIDAGEYR": ("BDPR81FL.DTA", "ha1/hb1; fallback hv105", "years", "Age in years; sex-specific interview age preferred, roster age fallback."),
    "LBXGLU": ("BDPR81FL.DTA", "sb267/sb367; sb267g/sb367g", "mg/dL", "Populate only when the fasting response is matched to the actual glucose-test date and confirms >=8 hours; mmol/L converted if needed."),
    "DMDMARTL": ("BDPR81FL.DTA", "hv115", "NHANES categories 1-6", "Apply only after reading BDHS value labels and mapping every category by meaning; otherwise leave missing."),
}

AUX_PR = [
    "hv024", "hv025", "hv005", "hv028", "hv270", "hv271",
    "hv106", "hv107", "hv108", "hv109", "hv115",
    "ha35", "hb35", "wbp5", "mbp5", "wbp7", "mbp7",
    "wbp16", "mbp16", "sb236", "sb336", "sb239", "sb339",
    "sb240", "sb340", "wbp18", "mbp18", "wbp19", "mbp19",
]
AUX_HR = ["hv201", "hv205", "hv206", "hv208", "hv209", "hv210", "hv211", "hv212"]
AUX_IR = ["v005", "v106", "v107", "v133", "v149", "v190", "v191",
          "v463a", "v463b", "v463c", "v463i", "v485a", "v485b"]


def locate(root: Path, filename: str) -> Path:
    matches = list(root.rglob(filename))
    if not matches:
        matches = [p for p in root.rglob("*") if p.is_file() and p.name.lower() == filename.lower()]
    if not matches:
        raise SystemExit(f"Required file not found under {root}: {filename}")
    if len(matches) > 1:
        # Prefer a unique exact basename and fail rather than guessing among duplicates.
        exact = [p for p in matches if p.name == filename]
        if len(exact) == 1:
            return exact[0]
        raise SystemExit(f"Multiple copies of {filename} found; keep one authoritative file or pass a clean extraction folder.")
    return matches[0]


def get_dta_columns_and_meta(pyreadstat: Any, path: Path):
    _, meta = pyreadstat.read_dta(str(path), metadataonly=True)
    return set(meta.column_names), meta


def read_selected_dta(pyreadstat: Any, path: Path, wanted: set[str] | list[str]):
    available, _ = get_dta_columns_and_meta(pyreadstat, path)
    usecols = sorted(available.intersection(set(wanted)))
    if not usecols:
        raise SystemExit(f"No requested columns found in {path.name}.")
    df, meta = pyreadstat.read_dta(str(path), usecols=usecols, apply_value_formats=False)
    return df, meta, available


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
    d = day.where(day.between(1, 31))
    m = month.where(month.between(1, 12))
    y = year.where(year.between(2000, 2035))
    return pd.to_datetime(pd.DataFrame({"year": y, "month": m, "day": d}), errors="coerce")


def matched_fasting_status(df: pd.DataFrame, sex: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Same appointment-date logic as the reviewed BDHS V4 preparation."""
    test_date = make_date(
        by_sex(df, "sb266d", "sb366d", sex),
        by_sex(df, "sb266m", "sb366m", sex),
        by_sex(df, "sb266y", "sb366y", sex),
    )
    fasting_out = pd.Series(np.nan, index=df.index, dtype="float64")
    appointment_out = pd.Series(np.nan, index=df.index, dtype="float64")
    appointment_matches = []
    for appt in (1, 2, 3):
        appt_date = make_date(
            by_sex(df, f"sb258d{appt}", f"sb358d{appt}", sex),
            by_sex(df, f"sb258m{appt}", f"sb358m{appt}", sex),
            by_sex(df, f"sb258y{appt}", f"sb358y{appt}", sex),
        )
        fasting_code = by_sex(df, f"sb263{'abc'[appt-1]}", f"sb363{'abc'[appt-1]}", sex)
        matched = test_date.notna() & appt_date.eq(test_date)
        code = fasting_code.where(fasting_code.isin([1, 2]))
        appointment_matches.append((appt, matched, code))

    for idx in df.index:
        hits = [(a, int(c.loc[idx])) for a, m, c in appointment_matches
                if bool(m.loc[idx]) and pd.notna(c.loc[idx])]
        if len(hits) == 1:
            appointment_out.loc[idx] = hits[0][0]
            fasting_out.loc[idx] = 1.0 if hits[0][1] == 1 else 0.0
        elif len(hits) > 1 and len({code for _, code in hits}) == 1:
            appointment_out.loc[idx] = hits[0][0]
            fasting_out.loc[idx] = 1.0 if hits[0][1] == 1 else 0.0
    return fasting_out, appointment_out


def variable_value_labels(meta: Any, var: str) -> dict:
    direct = getattr(meta, "variable_value_labels", None)
    if isinstance(direct, dict) and var in direct:
        return direct[var] or {}
    v_to_l = getattr(meta, "variable_to_label", {}) or {}
    vlabels = getattr(meta, "value_labels", {}) or {}
    label_name = v_to_l.get(var)
    return vlabels.get(label_name, {}) if label_name else {}


def map_marital_codes(raw: pd.Series, meta: Any) -> tuple[pd.Series, str]:
    """Map DHS marital labels to NHANES DMDMARTL categories; fail closed."""
    labels = variable_value_labels(meta, "hv115")
    if not labels:
        return pd.Series(np.nan, index=raw.index, dtype="float64"), "not_applied_value_labels_missing"

    code_map: dict[float, float] = {}
    unresolved = []
    for code, label in labels.items():
        s = str(label).strip().lower()
        target = None
        if "never" in s and ("marri" in s or "union" in s):
            target = 5
        elif "widow" in s:
            target = 2
        elif "divorc" in s:
            target = 3
        elif "separat" in s or "no longer living together" in s:
            target = 4
        elif "living together" in s or "cohabit" in s:
            target = 6
        elif "married" in s:
            target = 1
        try:
            numeric_code = float(code)
        except (TypeError, ValueError):
            continue
        if target is None:
            # Ignore explicit nonresponse/special codes; reject only substantive
            # categories that cannot be translated safely.
            if not any(token in s for token in (
                "don't know", "do not know", "refused", "not applicable",
                "missing", "no response", "not stated", "not available"
            )):
                unresolved.append(str(label))
        else:
            code_map[numeric_code] = float(target)

    # Require at least the core statuses and no unrecognized non-missing categories.
    required_targets = {1, 2, 3, 4, 5}
    if not required_targets.issubset(set(code_map.values())) or unresolved:
        return pd.Series(np.nan, index=raw.index, dtype="float64"), (
            "not_applied_label_crosswalk_incomplete:" + "; ".join(unresolved[:8])
        )
    out = pd.to_numeric(raw, errors="coerce").map(code_map)
    return out.astype("float64"), "applied_label_based_crosswalk:" + json.dumps(
        {str(k): int(v) for k, v in code_map.items()}, ensure_ascii=False
    )


def normalise_key(s: pd.Series) -> pd.Series:
    n = pd.to_numeric(s, errors="coerce")
    out = pd.Series(pd.NA, index=s.index, dtype="string")
    ok = n.notna()
    out.loc[ok] = n.loc[ok].round().astype("int64").astype(str)
    return out


def assert_unique(df: pd.DataFrame, cols: list[str], label: str):
    if any(c not in df.columns for c in cols):
        raise SystemExit(f"{label} is missing merge key column(s): {cols}")
    if df[cols].isna().any(axis=None):
        raise SystemExit(f"{label} contains missing values in merge keys {cols}; refusing unsafe join.")
    dup = df.duplicated(cols, keep=False)
    if dup.any():
        raise SystemExit(
            f"{label} has {int(dup.sum())} rows with duplicate key {cols}; refusing join. "
            "Inspect source recode/cardinality before proceeding."
        )


def build_crosswalk(feature_order: list[str], marital_status: str) -> pd.DataFrame:
    rows = []
    applied = set(DIRECT_MAP_NOTES)
    applied.add("DMDMARTL")
    for feature in feature_order:
        if feature in DIRECT_MAP_NOTES:
            src, var, unit, rationale = DIRECT_MAP_NOTES[feature]
            status = "mapped_subject_to_runtime_range_checks"
        elif feature == "DMDMARTL":
            src, var, unit = "BDPR81FL.DTA", "hv115", "NHANES categories 1-6"
            rationale = marital_status
            status = "mapped" if marital_status.startswith("applied_") else "not_mapped_value_label_check_failed"
        elif feature == "BMXARMC":
            src, var, unit = "BDPR81FL.DTA", "wbp7/mbp7", "cm"
            rationale = "Candidate only: DHS arm circumference may be cuff-sizing circumference; exact anatomical site/protocol needs source documentation. Not inserted into the 104-feature model input."
            status = "candidate_requires_protocol_confirmation"
        else:
            src, var, unit = "", "", ""
            if feature.startswith(("LBX", "URD")):
                rationale = "No equivalent lab analyte/urine measurement identified in the Bangladesh 2022 PR/HR/IR metadata (e.g. HbA1c, creatinine, lipids, liver enzymes, urine albumin)."
            elif feature.startswith(("ALQ", "PAQ", "DBQ")):
                rationale = "No directly equivalent adult alcohol, physical-activity or NHANES diet questionnaire measure identified in the Bangladesh 2022 recode metadata."
            elif feature.startswith(("SMQ", "SMD")):
                rationale = "DHS smoking items found are not equivalent to NHANES lifetime/current smoking definitions; retained as separate auxiliary fields."
            elif feature.startswith(("MCQ", "KIQ", "DIQ", "DID")):
                rationale = "No validated equivalent predictor found; some diabetes/hypertension diagnosis or medication items are retained separately as label/audit information to avoid target leakage."
            elif feature in ("DMDEDUC2", "INDFMPIR", "INDHHIN2", "RIDRETH3", "DMDBORN4", "DMDYRSUS", "RIDEXMON", "HSD010"):
                rationale = "Related demographic/context variables exist, but their meaning/category definitions are not equivalent to this NHANES field; retained separately where available."
            else:
                rationale = "No verified semantically equivalent BDHS variable identified; leave missing rather than guessing."
            status = "not_available_or_not_comparable"
        rows.append({
            "canonical_feature": feature,
            "bdhs_source_file": src,
            "bdhs_source_variable": var,
            "unit": unit,
            "mapping_status": status,
            "mapping_rationale": rationale,
        })
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bdhs-root", required=True, help="Folder containing extracted BDHS 2022 recode DTA files")
    ap.add_argument("--nhanes-csv", required=True, help="Existing NHANES labeled master CSV")
    ap.add_argument("--feature-order-json", required=True, help="OneHealthNet deployed 104-feature order JSON")
    ap.add_argument("--out", required=True, help="New local output directory; will not overwrite original models")
    args = ap.parse_args()

    try:
        import pyreadstat
    except ImportError:
        raise SystemExit("Missing pyreadstat. Install with: python -m pip install pyreadstat pandas numpy")

    root = Path(args.bdhs_root).expanduser().resolve()
    nhanes_path = Path(args.nhanes_csv).expanduser().resolve()
    feature_path = Path(args.feature_order_json).expanduser().resolve()
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    if not nhanes_path.is_file():
        raise SystemExit(f"NHANES master not found: {nhanes_path}")
    if not feature_path.is_file():
        raise SystemExit(f"Canonical feature JSON not found: {feature_path}")

    features = json.loads(feature_path.read_text(encoding="utf-8"))
    if len(features) != CANONICAL_COUNT or len(set(features)) != CANONICAL_COUNT:
        raise SystemExit(f"Expected exactly {CANONICAL_COUNT} unique canonical features; found {len(features)}.")

    pr_path = locate(root, "BDPR81FL.DTA")
    hr_path = locate(root, "BDHR81FL.DTA")
    ir_path = locate(root, "BDIR81FL.DTA")

    # Read person-level data and its value-label metadata.
    pr_cols = {
        "hhid", "hv001", "hv002", "hvidx", "hv104", "hv105", "hv009", "hv005",
        "hv028", "hv021", "hv022", "hv024", "hv025", "hv270", "hv271",
        "hv106", "hv107", "hv108", "hv109", "hv115", "shbpbg",
        "ha1", "hb1", "ha2", "hb2", "ha3", "hb3", "ha13", "hb13", "ha35", "hb35",
        "ha40", "hb40", "ha60", "hb60",
        "wbp5", "mbp5", "wbp7", "mbp7",
        "wbp9", "mbp9", "wbp10", "mbp10", "wbp13", "mbp13", "wbp14", "mbp14",
        "wbp16", "mbp16", "wbp18", "mbp18", "wbp19", "mbp19", "wbp22", "mbp22", "wbp23", "mbp23",
        "sb236", "sb336", "sb239", "sb339", "sb240", "sb340",
        "sb266d", "sb266m", "sb266y", "sb267", "sb267g",
        "sb366d", "sb366m", "sb366y", "sb367", "sb367g",
        "sb258d1", "sb258m1", "sb258y1", "sb258d2", "sb258m2", "sb258y2", "sb258d3", "sb258m3", "sb258y3",
        "sb358d1", "sb358m1", "sb358y1", "sb358d2", "sb358m2", "sb358y2", "sb358d3", "sb358m3", "sb358y3",
        "sb263a", "sb263b", "sb263c", "sb363a", "sb363b", "sb363c",
    }
    pr, pr_meta, pr_available = read_selected_dta(pyreadstat, pr_path, pr_cols)
    required = [
        "hhid", "hv001", "hv002", "hvidx", "hv104", "hv105", "shbpbg",
        "hv009", "hv005", "hv021", "hv022",
        "ha1", "hb1", "ha2", "hb2", "ha3", "hb3", "ha13", "hb13",
        "ha40", "hb40",
        "wbp9", "mbp9", "wbp10", "mbp10", "wbp13", "mbp13", "wbp14", "mbp14",
        "wbp22", "mbp22", "wbp23", "mbp23",
        "wbp16", "mbp16", "wbp18", "mbp18", "wbp19", "mbp19",
        "sb236", "sb336", "sb239", "sb339", "sb240", "sb340",
        "sb266d", "sb266m", "sb266y", "sb267", "sb267g",
        "sb366d", "sb366m", "sb366y", "sb367", "sb367g",
        "sb258d1", "sb258m1", "sb258y1", "sb258d2", "sb258m2", "sb258y2",
        "sb258d3", "sb258m3", "sb258y3",
        "sb358d1", "sb358m1", "sb358y1", "sb358d2", "sb358m2", "sb358y2",
        "sb358d3", "sb358m3", "sb358y3",
        "sb263a", "sb263b", "sb263c", "sb363a", "sb363b", "sb363c",
    ]
    missing = [c for c in required if c not in pr.columns]
    if missing:
        raise SystemExit("BDPR is missing required person-level variables: " + ", ".join(missing))

    sex_all = num(pr, "hv104")
    age_interview = by_sex(pr, "ha1", "hb1", sex_all)
    age_interview = age_interview.where(age_interview.between(0, 110))
    # Match the reviewed V4 rule: roster ages 95+ are top-coded/special and
    # are not used as the fallback age value.
    age_roster = num(pr, "hv105").where(num(pr, "hv105").between(0, 94))
    age = age_interview.combine_first(age_roster)

    selected = num(pr, "shbpbg").eq(1)
    adult = age.ge(18) & sex_all.isin([1, 2])
    keep = selected & adult
    base = pr.loc[keep].copy().reset_index(drop=True)
    sex = sex_all.loc[keep].reset_index(drop=True)
    age = age.loc[keep].reset_index(drop=True)
    if len(base) == 0:
        raise SystemExit("No adult records found in the BDHS BP/glucose selected subsample.")
    if not {"hhid", "hv001", "hv002", "hvidx"}.issubset(base.columns):
        raise SystemExit("BDHS person-level linking identifiers are missing.")
    assert_unique(base, ["hv001", "hv002", "hvidx"], "BDHS adult selected PR base")

    # Household merge: selected household fields only, not the 3,751-column HR file.
    hr_wanted = {"hhid"} | set(AUX_HR)
    hr, hr_meta, hr_available = read_selected_dta(pyreadstat, hr_path, hr_wanted)
    if "hhid" not in hr.columns:
        raise SystemExit("BDHR file has no hhid key.")
    hr = hr.drop_duplicates().copy()
    base["hhid"] = base["hhid"].astype("string").str.strip()
    hr["hhid"] = hr["hhid"].astype("string").str.strip()
    assert_unique(hr, ["hhid"], "BDHS HR household file")
    hr_keep = ["hhid"] + [c for c in AUX_HR if c in hr.columns]
    # HR and PR intentionally contain overlapping household fields. Prefix the
    # HR copy so neither source is silently overwritten or suffixed by pandas.
    hr_payload = hr[hr_keep].rename(
        columns={c: f"hr__{c}" for c in hr_keep if c != "hhid"}
    )
    merged = base.merge(hr_payload, on="hhid", how="left", validate="many_to_one", indicator="__hr_merge")
    hr_matched = int(merged["__hr_merge"].eq("both").sum())
    merged.drop(columns="__hr_merge", inplace=True)

    # IR join: only applicable women respondents will match; never drop PR people.
    ir_wanted = {"v001", "v002", "v003"} | set(AUX_IR)
    ir, ir_meta, ir_available = read_selected_dta(pyreadstat, ir_path, ir_wanted)
    ir_key = ["v001", "v002", "v003"]
    if not set(ir_key).issubset(ir.columns):
        raise SystemExit("BDIR is missing one or more respondent-person join keys.")
    ir_join = ir.copy()
    for c in ir_key:
        ir_join[f"__k_{c}"] = normalise_key(ir_join[c])
    assert_unique(ir_join, [f"__k_{c}" for c in ir_key], "BDHS IR respondent file")
    merged["__k_v001"] = normalise_key(merged["hv001"])
    merged["__k_v002"] = normalise_key(merged["hv002"])
    merged["__k_v003"] = normalise_key(merged["hvidx"])
    ir_join_cols = [f"__k_{c}" for c in ir_key] + [c for c in AUX_IR if c in ir_join.columns]
    merged = merged.merge(
        ir_join[ir_join_cols], on=[f"__k_{c}" for c in ir_key],
        how="left", validate="one_to_one", indicator="__ir_merge"
    )
    ir_matched = int(merged["__ir_merge"].eq("both").sum())
    merged["bdhs_context__ir_record_present"] = merged["__ir_merge"].eq("both").astype("uint8")
    merged.drop(columns=["__ir_merge"] + [f"__k_{c}" for c in ir_key], inplace=True)
    for c in AUX_IR:
        if c in merged.columns:
            merged.rename(columns={c: f"bdhs_ir__{c}"}, inplace=True)

    # Recompute aligned identity covariates after joins (left joins preserve the
    # PR base, but this avoids relying on positional assumptions).
    sex = num(merged, "hv104")
    age_interview_merged = by_sex(merged, "ha1", "hb1", sex).where(
        by_sex(merged, "ha1", "hb1", sex).between(0, 110)
    )
    age_roster_merged = num(merged, "hv105").where(num(merged, "hv105").between(0, 94))
    age = age_interview_merged.combine_first(age_roster_merged)

    # Construct canonical feature matrix in exact deployed order.
    x = pd.DataFrame(np.nan, index=merged.index, columns=features, dtype="float64")
    x["RIAGENDR"] = num(merged, "hv104").where(num(merged, "hv104").isin([1, 2]))
    x["RIDAGEYR"] = age.to_numpy()
    x["DMDHHSIZ"] = num(merged, "hv009").where(num(merged, "hv009").between(1, 50))

    hw_result = by_sex(merged, "ha13", "hb13", sex)
    hw_ok = hw_result.eq(0)
    x["BMXWT"] = valid_range(
        by_sex(merged, "ha2", "hb2", sex) / 10.0, 20, 250
    ).where(hw_ok)
    x["BMXHT"] = valid_range(
        by_sex(merged, "ha3", "hb3", sex) / 10.0, 100, 230
    ).where(hw_ok)
    x["BMXBMI"] = valid_range(
        by_sex(merged, "ha40", "hb40", sex) / 100.0, 10, 80
    ).where(hw_ok)

    bp_map = {
        "BPXSY1": ("wbp9", "mbp9", 50, 300),
        "BPXSY2": ("wbp13", "mbp13", 50, 300),
        "BPXSY3": ("wbp22", "mbp22", 50, 300),
        "BPXDI1": ("wbp10", "mbp10", 20, 200),
        "BPXDI2": ("wbp14", "mbp14", 20, 200),
        "BPXDI3": ("wbp23", "mbp23", 20, 200),
    }
    for feature, (fcol, mcol, lo, hi) in bp_map.items():
        x[feature] = valid_range(by_sex(merged, fcol, mcol, sex), lo, hi)

    fasting_8h, glucose_appt = matched_fasting_status(merged, sex)
    glucose_mg = valid_range(by_sex(merged, "sb267", "sb367", sex), 20, 700)
    glucose_mmol = valid_range(by_sex(merged, "sb267g", "sb367g", sex), 1, 40)
    glucose_mg_from_mmol = glucose_mmol * 18.0182
    glucose_mg = glucose_mg.combine_first(glucose_mg_from_mmol)
    fasting_glucose_mg = glucose_mg.where(fasting_8h.eq(1))
    x["LBXGLU"] = fasting_glucose_mg

    marital, marital_status = map_marital_codes(num(merged, "hv115"), pr_meta)
    if marital_status.startswith("applied_"):
        x["DMDMARTL"] = marital

    observed = x.notna().astype("uint8")

    # Recreate V4-compatible survey labels. Labels are NOT used as predictors.
    sbp2 = valid_range(by_sex(merged, "wbp13", "mbp13", sex), 50, 300)
    sbp3 = valid_range(by_sex(merged, "wbp22", "mbp22", sex), 50, 300)
    sbp1 = valid_range(by_sex(merged, "wbp9", "mbp9", sex), 50, 300)
    dbp2 = valid_range(by_sex(merged, "wbp14", "mbp14", sex), 20, 200)
    dbp3 = valid_range(by_sex(merged, "wbp23", "mbp23", sex), 20, 200)
    dbp1 = valid_range(by_sex(merged, "wbp10", "mbp10", sex), 20, 200)
    sbp_avg = pd.concat([sbp2, sbp3], axis=1).mean(axis=1).combine_first(sbp1)
    dbp_avg = pd.concat([dbp2, dbp3], axis=1).mean(axis=1).combine_first(dbp1)
    bp_measured = sbp_avg.notna() | dbp_avg.notna()

    htn_history = by_sex(merged, "wbp16", "mbp16", sex).where(
        by_sex(merged, "wbp16", "mbp16", sex).isin([0, 1])
    )
    htn_prescribed = by_sex(merged, "wbp18", "mbp18", sex).where(
        by_sex(merged, "wbp18", "mbp18", sex).isin([0, 1])
    )
    htn_taking = by_sex(merged, "wbp19", "mbp19", sex).where(
        by_sex(merged, "wbp19", "mbp19", sex).isin([0, 1])
    )
    htn_meds_yes = htn_prescribed.eq(1) & htn_taking.eq(1)
    htn_meds_no = htn_prescribed.eq(0) | (htn_prescribed.eq(1) & htn_taking.eq(0))
    htn_meds_no |= htn_history.eq(0) & htn_prescribed.isna()
    htn_meds_known = htn_meds_yes | htn_meds_no

    htn_common = pd.Series(np.nan, index=merged.index, dtype="float64")
    htn_common_known = bp_measured | htn_history.notna()
    htn_common_positive = sbp_avg.ge(130) | dbp_avg.ge(80) | htn_history.eq(1)
    htn_common.loc[htn_common_known & htn_common_positive] = 1.0
    htn_common.loc[htn_common_known & ~htn_common_positive] = 0.0

    htn_report = pd.Series(np.nan, index=merged.index, dtype="float64")
    htn_report_positive = sbp_avg.ge(140) | dbp_avg.ge(90) | htn_meds_yes
    htn_report_negative = bp_measured & htn_meds_known & ~htn_report_positive
    htn_report.loc[htn_report_positive] = 1.0
    htn_report.loc[htn_report_negative] = 0.0

    dm_history = by_sex(merged, "sb236", "sb336", sex).where(
        by_sex(merged, "sb236", "sb336", sex).isin([0, 1])
    )
    dm_prescribed = by_sex(merged, "sb239", "sb339", sex).where(
        by_sex(merged, "sb239", "sb339", sex).isin([0, 1])
    )
    dm_taking = by_sex(merged, "sb240", "sb340", sex).where(
        by_sex(merged, "sb240", "sb340", sex).isin([0, 1])
    )
    dm_meds_yes = dm_prescribed.eq(1) & dm_taking.eq(1)
    dm_meds_no = dm_prescribed.eq(0) | (dm_prescribed.eq(1) & dm_taking.eq(0))
    dm_meds_no |= dm_history.eq(0) & dm_prescribed.isna()
    dm_meds_known = dm_meds_yes | dm_meds_no
    fasting_glucose_mmol = glucose_mmol.combine_first(glucose_mg / 18.0182).where(fasting_8h.eq(1))
    diabetes_common = pd.Series(np.nan, index=merged.index, dtype="float64")
    diabetes_known = fasting_glucose_mmol.notna() | dm_history.notna()
    diabetes_positive = fasting_glucose_mmol.ge(7.0) | dm_history.eq(1)
    diabetes_common.loc[diabetes_known & diabetes_positive] = 1.0
    diabetes_common.loc[diabetes_known & ~diabetes_positive] = 0.0
    diabetes_report = pd.Series(np.nan, index=merged.index, dtype="float64")
    diabetes_positive_report = fasting_glucose_mmol.ge(7.0) | dm_meds_yes
    diabetes_negative_report = fasting_glucose_mmol.notna() & dm_meds_known & ~diabetes_positive_report
    diabetes_report.loc[diabetes_positive_report] = 1.0
    diabetes_report.loc[diabetes_negative_report] = 0.0

    # Only metadata/aggregate context is created. Direct IDs remain in memory
    # for joins and are never included in the final modeling export.
    psu = num(merged, "hv021")
    strata = num(merged, "hv022")
    hhid = merged["hhid"].astype("string")
    local_group = strata.astype("Int64").astype("string") + ":" + psu.astype("Int64").astype("string")
    source_id = [f"BDHS2022_{i+1:08d}" for i in range(len(merged))]

    bd_base = pd.DataFrame({
        "dataset_source": "BDHS_2022",
        "source_row_id": source_id,
        "source_group_id": local_group,
        "source_psu": psu,
        "source_stratum": strata,
        "source_household_weight_hv005_unverified": num(merged, "hv005"),
        "source_household_weight_hv028_unverified": num(merged, "hv028"),
        "source_individual_weight_v005_unverified": (
            num(merged, "bdhs_ir__v005") if "bdhs_ir__v005" in merged.columns
            else pd.Series(np.nan, index=merged.index)
        ),
    }, index=merged.index)

    for f in features:
        bd_base[f"feature__{f}"] = x[f].to_numpy()
        bd_base[f"observed__{f}"] = observed[f].to_numpy()

    # Disease targets kept in cohort-specific columns; no false equivalence.
    bd_base["bdhs_target__diabetes_common_proxy"] = diabetes_common.to_numpy()
    bd_base["bdhs_target__diabetes_report_definition"] = diabetes_report.to_numpy()
    bd_base["bdhs_target__hypertension_common_proxy"] = htn_common.to_numpy()
    bd_base["bdhs_target__hypertension_report_definition"] = htn_report.to_numpy()
    bd_base["bdhs_audit__fasting_confirmed_8h"] = fasting_8h.to_numpy()
    bd_base["bdhs_audit__glucose_test_appointment"] = glucose_appt.to_numpy()

    # Separate auxiliary covariates are retained for later feature engineering.
    aux_map = {
        "bdhs_context__division_code": "hv024",
        "bdhs_context__urban_rural_code": "hv025",
        "bdhs_context__education_level_raw": "hv106",
        "bdhs_context__education_years_raw": "hv107",
        "bdhs_context__marital_status_raw": "hv115",
        "bdhs_context__wealth_quintile": "hv270",
        "bdhs_context__ir_education_level_raw": "bdhs_ir__v106",
        "bdhs_context__ir_education_years_raw": "bdhs_ir__v133",
        "bdhs_context__ir_wealth_index": "bdhs_ir__v190",
        "bdhs_context__ir_cigarette_item_raw": "bdhs_ir__v463a",
        "bdhs_context__ir_tobacco_chew_item_raw": "bdhs_ir__v463c",
    }
    for outcol, incol in aux_map.items():
        if incol in merged.columns:
            bd_base[outcol] = pd.to_numeric(merged[incol], errors="coerce").to_numpy()
        else:
            bd_base[outcol] = np.nan

    # Extra Bangladesh-only observations are preserved under their own meaning;
    # they are not substituted for NHANES smoking or arm-circumference variables.
    bd_base["bdhs_context__smoked_cigarettes_last_24h_sex_specific"] = (
        by_sex(merged, "ha35", "hb35", sex).to_numpy()
    )
    bd_base["bdhs_context__smoked_tobacco_last_30min_sex_specific"] = (
        by_sex(merged, "wbp5", "mbp5", sex).to_numpy()
    )
    bd_base["bdhs_context__arm_circumference_candidate_cm_sex_specific"] = (
        by_sex(merged, "wbp7", "mbp7", sex).to_numpy()
    )

    for c in AUX_HR:
        hr_col = f"hr__{c}"
        if hr_col in merged.columns:
            bd_base[f"bdhs_household_context__{c}"] = pd.to_numeric(
                merged[hr_col], errors="coerce"
            ).to_numpy()
    bd_base["bdhs_context__ir_record_present"] = merged["bdhs_context__ir_record_present"].to_numpy()

    # NHANES 104-feature matrix.
    nh = pd.read_csv(nhanes_path, low_memory=False)
    missing_nh = [f for f in features if f not in nh.columns]
    if missing_nh:
        raise SystemExit("NHANES master missing canonical deployed features: " + ", ".join(missing_nh))
    nh_age = pd.to_numeric(nh["RIDAGEYR"], errors="coerce")
    nh = nh.loc[nh_age.ge(18)].copy().reset_index(drop=True)
    nh_x = nh[features].apply(pd.to_numeric, errors="coerce")
    nh_obs = nh_x.notna().astype("uint8")
    nh_psu = num(nh, "SDMVPSU") if "SDMVPSU" in nh.columns else pd.Series(np.nan, index=nh.index)
    nh_strata = num(nh, "SDMVSTRA") if "SDMVSTRA" in nh.columns else pd.Series(np.nan, index=nh.index)
    nh_base = pd.DataFrame({
        "dataset_source": "NHANES",
        "source_row_id": [f"NHANES_{i+1:08d}" for i in range(len(nh))],
        "source_group_id": nh_strata.astype("Int64").astype("string") + ":" + nh_psu.astype("Int64").astype("string"),
        "source_psu": nh_psu,
        "source_stratum": nh_strata,
        "source_household_weight_hv005_unverified": np.nan,
        "source_household_weight_hv028_unverified": np.nan,
        "source_individual_weight_v005_unverified": np.nan,
    })
    for f in features:
        nh_base[f"feature__{f}"] = nh_x[f].to_numpy()
        nh_base[f"observed__{f}"] = nh_obs[f].to_numpy()

    # Keep all original NHANES labels under their own names, not as merged
    # common targets until their definitions have been audited.
    for c in nh.columns:
        if str(c).startswith("label_"):
            nh_base[f"nhanes_label__{c}"] = pd.to_numeric(nh[c], errors="coerce").to_numpy()
    if "LBXGLU" in nh.columns and "DIQ010" in nh.columns:
        glu = pd.to_numeric(nh["LBXGLU"], errors="coerce")
        diq = pd.to_numeric(nh["DIQ010"], errors="coerce")
        known = glu.notna() | diq.isin([1, 2])
        if "RIDEXPRG" in nh.columns:
            known &= ~pd.to_numeric(nh["RIDEXPRG"], errors="coerce").eq(1)
        lab = pd.Series(np.nan, index=nh.index, dtype="float64")
        lab.loc[known] = ((glu.ge(126)) | diq.eq(1)).loc[known].astype(float)
        nh_base["nhanes_target__diabetes_common_proxy"] = lab.to_numpy()
    if "label_hypertension" in nh.columns:
        nh_base["nhanes_target__hypertension_existing_project_label"] = pd.to_numeric(
            nh["label_hypertension"], errors="coerce"
        ).to_numpy()
    for wcol in [c for c in nh.columns if str(c).upper().startswith("WT")]:
        nh_base[f"nhanes_weight_candidate__{wcol}"] = pd.to_numeric(
            nh[wcol], errors="coerce"
        ).to_numpy()

    combined = pd.concat([nh_base, bd_base], ignore_index=True, sort=False)
    stack_path = out / "NHANES_BDHS2022_FULL104_HARMONIZED_LOCAL.csv"
    combined.to_csv(stack_path, index=False, encoding="utf-8-sig")

    # Crosswalk and coverage.
    cw = build_crosswalk(features, marital_status)
    cw_path = out / "BDHS2022_FULL104_FINAL_CROSSWALK.csv"
    cw.to_csv(cw_path, index=False, encoding="utf-8-sig")

    coverage_rows = []
    for f in features:
        coverage_rows.append({
            "canonical_feature": f,
            "nhanes_n_nonmissing": int(nh_obs[f].sum()),
            "nhanes_missing_pct": round(100 * nh_x[f].isna().mean(), 3),
            "bdhs_n_nonmissing": int(observed[f].sum()),
            "bdhs_missing_pct": round(100 * x[f].isna().mean(), 3),
            "bdhs_mapping_status": cw.loc[cw.canonical_feature.eq(f), "mapping_status"].iloc[0],
        })
    coverage = pd.DataFrame(coverage_rows)
    coverage_path = out / "BDHS2022_FULL104_FINAL_COVERAGE.csv"
    coverage.to_csv(coverage_path, index=False, encoding="utf-8-sig")

    merge_audit = pd.DataFrame([
        {"check": "BDPR rows read", "value": len(pr), "status": "info"},
        {"check": "BDHS adult selected BP/glucose PR records", "value": len(base), "status": "info"},
        {"check": "HR household matches", "value": hr_matched, "status": "info"},
        {"check": "HR match rate pct", "value": round(100 * hr_matched / len(base), 3), "status": "info"},
        {"check": "IR female respondent matches", "value": ir_matched, "status": "info"},
        {"check": "IR match rate pct among selected adults", "value": round(100 * ir_matched / len(base), 3), "status": "info"},
        {"check": "NHANES adult rows", "value": len(nh), "status": "info"},
        {"check": "BDHS canonical features with at least one value", "value": int((observed.sum(axis=0) > 0).sum()), "status": "info"},
        {"check": "Canonical feature count", "value": len(features), "status": "pass" if len(features) == 104 else "fail"},
        {"check": "PR one-person key unique", "value": "yes", "status": "pass"},
        {"check": "HR household key unique", "value": "yes", "status": "pass"},
        {"check": "IR respondent-person key unique", "value": "yes", "status": "pass"},
    ])
    merge_audit.to_csv(out / "BDHS2022_FULL104_MERGE_AUDIT.csv", index=False, encoding="utf-8-sig")

    label_summary = []
    for label in ["diabetes_common_proxy", "diabetes_report_definition",
                  "hypertension_common_proxy", "hypertension_report_definition"]:
        s = pd.to_numeric(bd_base[f"bdhs_target__{label}"], errors="coerce")
        label_summary.append({
            "bdhs_target": label, "known_n": int(s.notna().sum()),
            "positive_n": int(s.eq(1).sum()), "negative_n": int(s.eq(0).sum()),
            "positive_pct_among_known": round(100 * s.eq(1).sum() / max(s.notna().sum(), 1), 3),
            "definition_status": "survey-derived proxy; not clinician-confirmed diagnosis",
        })
    pd.DataFrame(label_summary).to_csv(out / "BDHS2022_FULL104_LABEL_AUDIT.csv", index=False)

    # Candidate variables beyond the canonical model schema. They are not
    # appended to the 104 inputs automatically.
    candidates = [
        ("BMXARMC", "wbp7/mbp7", "Arm circumference (cm)", "Protocol/site confirmation needed; kept auxiliary."),
        ("DMDEDUC2", "hv106/hv107; ha66/hb66", "Education", "Category boundaries differ; keep raw and evaluate as new engineered feature."),
        ("SMQ020/SMQ040", "ha35/hb35; wbp5/mbp5", "Smoking", "DHS items refer to last 24h/last 30 minutes and are not equivalent to NHANES smoking status."),
        ("DMDMARTL", "hv115", "Marital status", marital_status),
        ("INDFMPIR/INDHHIN2", "hv270/hv271", "Socioeconomic context", "Wealth index is not household income or poverty-income ratio."),
        ("ALQ*", "IR metadata v485a/v485b (marked not applicable)", "Alcohol", "No directly equivalent Bangladesh measure identified."),
    ]
    pd.DataFrame(candidates, columns=[
        "nhanes_feature_candidate", "bdhs_variable_candidate", "concept",
        "decision_or_limitation"
    ]).to_csv(out / "BDHS2022_FEATURE_EXPANSION_CANDIDATES.csv", index=False, encoding="utf-8-sig")

    # Metadata and aggregate notes, no direct IDs.
    notes = f"""OneHealthNet Stage 2 harmonisation completed.

BDHS source files:
- PR: {pr_path.name} (person-level selected adult BP/glucose subsample base)
- HR: {hr_path.name} (selected household context merged by hhid)
- IR: {ir_path.name} (selected women's individual context left-joined by cluster/household/line)
- BR/KR/GR/NR/VA/FW were not joined into the one-person adult screening table:
  they contain repeated births/children/pregnancies, verbal-autopsy records or fieldworker metadata.
  They must be separately aggregated only with a specific clinical feature and a documented rule.

Canonical schema:
- Exactly {len(features)} features; original deployed order preserved.
- Current verified/applied BDHS mappings are those marked mapped in FINAL_CROSSWALK.
- LBXGLU is populated only for >=8-hour fasting confirmed by matching the actual test date to the appointment date.
- DMDMARTL is populated only if the BDHS runtime value labels permit a complete category crosswalk.
- BMXARMC is not inserted because the arm-circumference anatomical site/protocol is not verified.
- Unavailable/noncomparable canonical features remain missing with observed__ flags set to 0.
- Additional Bangladesh-only covariates remain outside the 104-feature model input.

Targets:
- NHANES and BDHS targets remain in cohort-specific columns.
- BDHS common diabetes proxy: fasting-confirmed plasma glucose >=7 mmol/L OR prior reported high glucose/diabetes.
- BDHS report diabetes definition: fasting-confirmed glucose >=7 mmol/L OR currently taking prescribed diabetes medication.
- BDHS common hypertension proxy: mean valid BP readings 2/3 (fallback 1) >=130/80 OR prior reported diagnosis.
- BDHS report hypertension definition: mean valid BP readings 2/3 (fallback 1) >=140/90 OR currently taking prescribed BP medication.
- All are survey-derived operational definitions, not clinician-confirmed diagnoses.

Survey weights:
- hv005, hv028 and IR v005 are retained only as unverified weight candidates.
- No BDHS biomarker-sub-sample weight is selected automatically.
- Do not use survey weights for model fitting until the correct sample-specific weights are confirmed from official documentation.

Important:
- This file is a harmonised research dataset, not a clinically validated diagnostic model.
- Do not train all seven heads on BDHS: only target definitions with valid labels exist here.
- The 104-feature model must be made availability-mask aware before this dataset is used for training.
- Never treat absent feature values as normal or zero.
- Keep participant data local/private; do not upload to Kaggle/cloud without permission explicitly allowing commercial use and third-party processing.
"""
    (out / "BDHS2022_FULL104_HARMONIZATION_NOTES.txt").write_text(notes, encoding="utf-8")

    report = {
        "canonical_features": len(features),
        "bdhs_adult_selected_rows": int(len(base)),
        "nhanes_adult_rows": int(len(nh)),
        "hr_matches": int(hr_matched),
        "ir_matches": int(ir_matched),
        "bdhs_features_populated": int((observed.sum(axis=0) > 0).sum()),
        "dmdmartl_mapping": marital_status,
        "stack_path": str(stack_path),
        "warning": "Not clinical validation; not authorization for commercial/cloud use.",
    }
    (out / "BDHS2022_FULL104_HARMONIZATION_REPORT.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("\n=== Stage 2 one-run harmonisation finished ===")
    print(f"BDHS adult selected records: {len(base):,}")
    print(f"NHANES adult records: {len(nh):,}")
    print(f"HR matches: {hr_matched:,} ({100*hr_matched/len(base):.1f}%)")
    print(f"IR matches: {ir_matched:,} ({100*ir_matched/len(base):.1f}%)")
    print(f"Canonical schema: {len(features)} features; BDHS populated: {(observed.sum(axis=0)>0).sum()}")
    print(f"Combined local stack: {stack_path}")
    print(f"Review crosswalk: {cw_path}")
    print(f"Review coverage: {coverage_path}")
    print(f"Review merge audit: {out / 'BDHS2022_FULL104_MERGE_AUDIT.csv'}")
    print("No original model or checkpoint has been changed.")
    print("Do not start training until the availability-aware model input code is prepared.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, pd.errors.MergeError) as e:
        raise SystemExit(f"FAILED CLOSED: {e}")
