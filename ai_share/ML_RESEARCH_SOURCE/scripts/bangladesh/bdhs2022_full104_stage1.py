#!/usr/bin/env python3
"""OneHealthNet: full 104-feature NHANES/BDHS harmonisation — Stage 1.

This script DOES NOT train a model. It:
  1) inventories all extracted Bangladesh DHS 2022 .DTA files using metadata only;
  2) writes a variable dictionary and candidate-join-key inventory;
  3) creates/reuses a 104-row canonical crosswalk template;
  4) stacks NHANES and the current BDHS V4 candidate extract in the exact
     deployed 104-feature order, retaining all 104 columns;
  5) writes one observed/missing indicator per feature, so missing DHS
     measurements are NOT silently imputed as normal values.

The BDHS side initially maps the 12 previously prepared candidate fields only.
Other features remain present but unobserved until a source variable, unit,
transformation, eligibility rule and mapping have been reviewed.

Participant-level outputs are local/private. Do not upload to Kaggle/cloud or
commit to Git unless the relevant data-use permissions explicitly allow it.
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

try:
    import pyreadstat
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Missing pyreadstat. Install with: python -m pip install pyreadstat pandas numpy"
    ) from exc


# Established mappings from the user's V4 Bangladesh preparation script.
# These are retained as provisional harmonisations, not claimed as fully
# clinically equivalent without reviewing the survey questionnaire/codebook.
INITIAL_MAP: dict[str, dict[str, str]] = {
    "RIDAGEYR": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "ha1/hb1; fallback hv105",
        "bdhs_prepared_column": "age_years",
        "unit": "years",
        "transformation": "V4 sex-specific interview age; fallback household roster age",
        "mapping_status": "existing_v4_provisional",
        "notes": "Adult age; inspect source value labels and age source precedence.",
    },
    "RIAGENDR": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "hv104",
        "bdhs_prepared_column": "sex_code",
        "unit": "NHANES coding: 1=male, 2=female",
        "transformation": "Retain DHS hv104 after code-label verification",
        "mapping_status": "existing_v4_provisional",
        "notes": "Confirm labels in Bangladesh 2022 codebook before final approval.",
    },
    "BMXWT": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "ha2/hb2",
        "bdhs_prepared_column": "weight_kg",
        "unit": "kg",
        "transformation": "V4 converts DHS tenths of kg to kg and checks measurement result code",
        "mapping_status": "existing_v4_provisional",
        "notes": "Compare measurement protocol and units with NHANES.",
    },
    "BMXHT": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "ha3/hb3",
        "bdhs_prepared_column": "height_cm",
        "unit": "cm",
        "transformation": "V4 converts DHS tenths of cm to cm and checks measurement result code",
        "mapping_status": "existing_v4_provisional",
        "notes": "Compare measurement protocol and units with NHANES.",
    },
    "BMXBMI": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "ha40/hb40",
        "bdhs_prepared_column": "bmi_kg_m2",
        "unit": "kg/m^2",
        "transformation": "V4 converts DHS hundredths to kg/m^2 and checks measurement result code",
        "mapping_status": "existing_v4_provisional",
        "notes": "Check formula/rounding and measurement-result conditions.",
    },
    "DMDHHSIZ": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "hv009",
        "bdhs_prepared_column": "household_size",
        "unit": "persons",
        "transformation": "Use household-member count; assess whether de jure/de facto definition matches",
        "mapping_status": "existing_v4_provisional",
        "notes": "Household size is contextual, not a clinical measurement.",
    },
    "BPXSY1": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "wbp9/mbp9",
        "bdhs_prepared_column": "sbp_reading1_mmhg",
        "unit": "mmHg",
        "transformation": "V4 sex-specific systolic reading 1",
        "mapping_status": "existing_v4_provisional",
        "notes": "Review measurement protocol and respondent eligibility.",
    },
    "BPXSY2": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "wbp13/mbp13",
        "bdhs_prepared_column": "sbp_reading2_mmhg",
        "unit": "mmHg",
        "transformation": "V4 sex-specific systolic reading 2",
        "mapping_status": "existing_v4_provisional",
        "notes": "Review measurement protocol and respondent eligibility.",
    },
    "BPXSY3": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "wbp22/mbp22",
        "bdhs_prepared_column": "sbp_reading3_mmhg",
        "unit": "mmHg",
        "transformation": "V4 sex-specific systolic reading 3",
        "mapping_status": "existing_v4_provisional",
        "notes": "Review measurement protocol and respondent eligibility.",
    },
    "BPXDI1": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "wbp10/mbp10",
        "bdhs_prepared_column": "dbp_reading1_mmhg",
        "unit": "mmHg",
        "transformation": "V4 sex-specific diastolic reading 1",
        "mapping_status": "existing_v4_provisional",
        "notes": "Review measurement protocol and respondent eligibility.",
    },
    "BPXDI2": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "wbp14/mbp14",
        "bdhs_prepared_column": "dbp_reading2_mmhg",
        "unit": "mmHg",
        "transformation": "V4 sex-specific diastolic reading 2",
        "mapping_status": "existing_v4_provisional",
        "notes": "Review measurement protocol and respondent eligibility.",
    },
    "BPXDI3": {
        "bdhs_source_file": "BDPR81FL.DTA",
        "bdhs_source_variable": "wbp23/mbp23",
        "bdhs_prepared_column": "dbp_reading3_mmhg",
        "unit": "mmHg",
        "transformation": "V4 sex-specific diastolic reading 3",
        "mapping_status": "existing_v4_provisional",
        "notes": "Review measurement protocol and respondent eligibility.",
    },
}

APPLY_STATUSES = {"existing_v4_provisional", "approved", "approved_after_clinical_review"}

JOIN_HINTS = {
    "PR": "Person/household-member base: hhid + hvidx (also hv001 + hv002 + hvidx).",
    "HR": "Household recode: hhid; many PR people can match one HR household row.",
    "IR": "Women recode: caseid or v001 + v002 + v003; match to PR hv001 + hv002 + hvidx after verifying IDs/cardinality.",
    "MR": "Men recode if supplied: mcaseid or mv001 + mv002 + mv003; match by person line only after verification.",
    "NR": "Nutrition recode: inspect pidx/cardinality and the 2022 recode documentation before joining to a person row.",
    "GR": "Pregnancy-history recode: repeated pregnancy records; do NOT merge raw rows directly into one-person-per-row model data.",
    "BR": "Birth-history recode: repeated births per woman; do NOT merge raw rows directly into one-person-per-row model data.",
    "KR": "Child recode: child-level records; not direct adult-person predictors without a defined aggregation.",
    "CR": "Couples recode if supplied: verify spouse/wife identifiers and sampling before using.",
    "VA": "Verbal-autopsy records: separate deceased-person/household process; not a routine adult-screening merge.",
    "FW": "Fieldworker records: interviewer-level metadata, not participant predictors.",
}


def record_type_from_name(path: Path) -> str:
    # Example BDPR81FL.DTA -> PR, BDIR81FL.DTA -> IR
    m = re.match(r"^[A-Z]{2}([A-Z]{2})\d{2}FL$", path.stem.upper())
    if m:
        return m.group(1)
    return path.stem[:4].upper()


def safe_read_metadata(path: Path) -> tuple[Any, Any]:
    try:
        df, meta = pyreadstat.read_dta(str(path), metadataonly=True, apply_value_formats=False)
        return df, meta
    except TypeError:
        # Compatibility fallback for older pyreadstat; reads one file at a time.
        return pyreadstat.read_dta(str(path), apply_value_formats=False)


def build_inventory(bdhs_root: Path, out: Path) -> pd.DataFrame:
    dta_files = sorted([p for p in bdhs_root.rglob("*") if p.is_file() and p.suffix.lower() == ".dta"])
    if not dta_files:
        raise SystemExit(f"No .DTA files found recursively under: {bdhs_root}\nExtract the FULL Bangladesh 2022 DHS archive first.")

    inv_rows: list[dict[str, Any]] = []
    dict_rows: list[dict[str, Any]] = []
    for file_path in dta_files:
        print(f"Inspecting metadata: {file_path.name}", flush=True)
        _df, meta = safe_read_metadata(file_path)
        var_names = list(getattr(meta, "column_names", []) or [])
        var_labels = getattr(meta, "column_names_to_labels", {}) or {}
        readstat_types = getattr(meta, "readstat_variable_types", {}) or {}
        orig_types = getattr(meta, "original_variable_types", {}) or {}
        rt = record_type_from_name(file_path)
        lower_names = {str(x).lower() for x in var_names}
        inv_rows.append({
            "file": file_path.name,
            "relative_path": str(file_path.relative_to(bdhs_root)),
            "record_type": rt,
            "rows_metadata": getattr(meta, "number_rows", None),
            "columns": len(var_names),
            "join_hint": JOIN_HINTS.get(rt, "Inspect record type and documented unit of analysis before merging."),
            "has_hhid": "hhid" in lower_names,
            "has_hvidx": "hvidx" in lower_names,
            "has_caseid": "caseid" in lower_names,
            "has_pidx": "pidx" in lower_names,
            "has_v001": "v001" in lower_names,
            "has_v002": "v002" in lower_names,
            "has_v003": "v003" in lower_names,
        })
        for i, v in enumerate(var_names):
            label = var_labels.get(v, "")
            dict_rows.append({
                "file": file_path.name,
                "relative_path": str(file_path.relative_to(bdhs_root)),
                "record_type": rt,
                "variable_order": i,
                "variable": v,
                "variable_label": label,
                "readstat_type": readstat_types.get(v, ""),
                "original_type": orig_types.get(v, ""),
            })

    inv = pd.DataFrame(inv_rows)
    var_dict = pd.DataFrame(dict_rows)
    inv.to_csv(out / "BDHS2022_DTA_file_inventory.csv", index=False, encoding="utf-8-sig")
    var_dict.to_csv(out / "BDHS2022_DTA_variable_dictionary.csv", index=False, encoding="utf-8-sig")
    return inv


def build_crosswalk(feature_order: list[str], out: Path, rebuild: bool = False) -> Path:
    path = out / "BDHS2022_full104_crosswalk_TEMPLATE.csv"
    if path.exists() and not rebuild:
        existing = pd.read_csv(path, dtype=str).fillna("")
        if "canonical_feature" in existing.columns and set(existing["canonical_feature"]) == set(feature_order):
            print(f"Reusing existing crosswalk (your edits are preserved): {path}", flush=True)
            return path

    rows = []
    for feature in feature_order:
        row = {
            "canonical_feature": feature,
            "bdhs_source_file": "",
            "bdhs_source_variable": "",
            "bdhs_prepared_column": "",
            "unit": "",
            "transformation": "",
            "mapping_status": "unmapped",
            "evidence": "",
            "notes": "Do not map on name similarity alone; verify questionnaire, value labels, unit, method and eligible population.",
        }
        row.update(INITIAL_MAP.get(feature, {}))
        rows.append(row)
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return path


def build_feature_stack(
    feature_order: list[str], nhanes_csv: Path, bdhs_candidates_csv: Path,
    crosswalk_csv: Path, out: Path,
) -> tuple[Path, Path]:
    if not nhanes_csv.is_file():
        raise SystemExit(f"NHANES master CSV not found: {nhanes_csv}")
    if not bdhs_candidates_csv.is_file():
        raise SystemExit(
            f"BDHS V4 candidate CSV not found: {bdhs_candidates_csv}\n"
            "Run the existing bdhs2022_prepare_training_v4.py first."
        )

    print("Loading NHANES master (local)...", flush=True)
    nh = pd.read_csv(nhanes_csv, low_memory=False)
    missing_nh = [f for f in feature_order if f not in nh.columns]
    if missing_nh:
        raise SystemExit(
            "NHANES master is missing canonical deployed features. Stop; do not silently reorder or invent values:\n"
            + ", ".join(missing_nh)
        )

    print("Loading BDHS V4 candidate extract (local)...", flush=True)
    bd = pd.read_csv(bdhs_candidates_csv, low_memory=False)
    cw = pd.read_csv(crosswalk_csv, dtype=str).fillna("")
    if cw["canonical_feature"].duplicated().any():
        raise SystemExit("Crosswalk has duplicate canonical_feature rows. Each of the 104 features must have exactly one row.")

    # NHANES participant matrix. Missingness is preserved explicitly.
    nh_x = nh.reindex(columns=feature_order).apply(pd.to_numeric, errors="coerce")
    if "RIDAGEYR" in nh_x.columns:
        adult_mask = nh_x["RIDAGEYR"].ge(18)
        nh = nh.loc[adult_mask].copy().reset_index(drop=True)
        nh_x = nh_x.loc[adult_mask].reset_index(drop=True)
    nh_obs = nh_x.notna().astype(np.uint8)

    # BDHS matrix always contains all 104 canonical features. Only reviewed
    # crosswalk mappings are populated. All remaining features stay NaN.
    bd_x = pd.DataFrame(np.nan, index=bd.index, columns=feature_order, dtype="float64")
    mapping_rows = []
    for _, row in cw.iterrows():
        feature = str(row.get("canonical_feature", "")).strip()
        prepared_col = str(row.get("bdhs_prepared_column", "")).strip()
        status = str(row.get("mapping_status", "")).strip().lower()
        if feature not in feature_order or not prepared_col:
            continue
        if status not in APPLY_STATUSES:
            continue
        if prepared_col not in bd.columns:
            mapping_rows.append({"feature": feature, "prepared_column": prepared_col, "status": "column_not_found_in_candidate_csv"})
            continue
        bd_x[feature] = pd.to_numeric(bd[prepared_col], errors="coerce")
        mapping_rows.append({"feature": feature, "prepared_column": prepared_col, "status": status})
    bd_obs = bd_x.notna().astype(np.uint8)

    # Only retain adults with at least age/sex as identity covariates. No
    # feature-count pruning: every output record still has all 104 columns.
    if "RIDAGEYR" in bd_x and "RIAGENDR" in bd_x:
        keep_bd = bd_x["RIDAGEYR"].ge(18) & bd_x["RIAGENDR"].isin([1, 2])
        bd = bd.loc[keep_bd].reset_index(drop=True)
        bd_x = bd_x.loc[keep_bd].reset_index(drop=True)
        bd_obs = bd_obs.loc[keep_bd].reset_index(drop=True)

    def make_source_frame(
        x: pd.DataFrame, obs: pd.DataFrame, source: str, n: int,
        psu: pd.Series | None = None, strata: pd.Series | None = None,
        source_labels: pd.DataFrame | None = None,
    ) -> pd.DataFrame:
        # Construct columns in one pass to avoid pandas fragmentation warnings.
        data: dict[str, Any] = {
            "dataset_source": np.repeat(source, n),
            "source_row_id": [f"{source}_{i+1:08d}" for i in range(n)],
            "source_psu": np.asarray(psu) if psu is not None else np.repeat(np.nan, n),
            "source_stratum": np.asarray(strata) if strata is not None else np.repeat(np.nan, n),
        }
        for c in x.columns:
            data[f"feature__{c}"] = pd.to_numeric(x[c], errors="coerce").to_numpy()
        for c in obs.columns:
            data[f"observed__{c}"] = obs[c].astype(np.uint8).to_numpy()
        if source_labels is not None:
            labels = source_labels.reset_index(drop=True)
            for col in labels.columns:
                data[col] = labels[col].to_numpy()
        return pd.DataFrame(data)

    # Keep target definitions separate by cohort: no label is merged into a
    # shared target field unless the definitions are explicitly audited first.
    nh_labels = pd.DataFrame(index=nh.index)
    for col in nh.columns:
        if str(col).startswith("label_"):
            nh_labels[f"nhanes_{col}"] = pd.to_numeric(nh[col], errors="coerce")
    if "LBXGLU" in nh.columns and "DIQ010" in nh.columns:
        glu = pd.to_numeric(nh["LBXGLU"], errors="coerce")
        diq = pd.to_numeric(nh["DIQ010"], errors="coerce")
        known = glu.notna() | diq.isin([1, 2])
        if "RIDEXPRG" in nh.columns:
            preg = pd.to_numeric(nh["RIDEXPRG"], errors="coerce").eq(1)
            known &= ~preg
        dm = pd.Series(np.nan, index=nh.index, dtype="float64")
        dm.loc[known] = ((glu.ge(126)) | diq.eq(1)).loc[known].astype(float)
        nh_labels["nhanes_diabetes_common_proxy_used_in_transfer_run"] = dm
    if "label_hypertension" in nh.columns:
        nh_labels["nhanes_hypertension_existing_project_label"] = pd.to_numeric(
            nh["label_hypertension"], errors="coerce"
        )
    # Preserve available NHANES weight columns separately. Different analytes
    # can require different subsample weights; none is selected automatically.
    for weight_col in [c for c in nh.columns if str(c).upper().startswith("WT")]:
        nh_labels[f"nhanes_weight_candidate__{weight_col}"] = pd.to_numeric(nh[weight_col], errors="coerce")
    nh_psu = nh["SDMVPSU"] if "SDMVPSU" in nh.columns else None
    nh_strata = nh["SDMVSTRA"] if "SDMVSTRA" in nh.columns else None
    nh_frame = make_source_frame(nh_x, nh_obs, "NHANES", len(nh), nh_psu, nh_strata, nh_labels)
    nh_frame["bdhs_household_weight_hv005_unverified"] = np.nan

    bd_labels = pd.DataFrame(index=bd.index)
    for col, new_col in [
        ("diabetes_v3_comparable_proxy", "bdhs_diabetes_common_proxy"),
        ("htn_v3_comparable_proxy", "bdhs_hypertension_common_proxy"),
        ("diabetes_bdhs_report_label", "bdhs_diabetes_report_definition"),
        ("htn_bdhs_report_label", "bdhs_hypertension_report_definition"),
    ]:
        if col in bd.columns:
            bd_labels[new_col] = pd.to_numeric(bd[col], errors="coerce")
    bd_psu = bd["psu"] if "psu" in bd.columns else None
    bd_strata = bd["stratum"] if "stratum" in bd.columns else None
    bd_frame = make_source_frame(bd_x, bd_obs, "BDHS_2022", len(bd), bd_psu, bd_strata, bd_labels)
    bd_frame["bdhs_household_weight_hv005_unverified"] = (
        pd.to_numeric(bd["household_weight_raw"], errors="coerce").to_numpy()
        if "household_weight_raw" in bd.columns else np.nan
    )

    combined = pd.concat([nh_frame, bd_frame], ignore_index=True, sort=False)
    stack_path = out / "NHANES_BDHS2022_full104_PARTIAL_stack_LOCAL.csv"
    combined.to_csv(stack_path, index=False, encoding="utf-8-sig")

    coverage_rows = []
    for feature in feature_order:
        n_nh = int(nh_obs[feature].sum())
        n_bd = int(bd_obs[feature].sum())
        cw_row = cw.loc[cw["canonical_feature"].eq(feature)]
        map_col = str(cw_row.iloc[0].get("bdhs_prepared_column", "")) if len(cw_row) else ""
        map_status = str(cw_row.iloc[0].get("mapping_status", "")) if len(cw_row) else ""
        coverage_rows.append({
            "canonical_feature": feature,
            "nhanes_n_nonmissing": n_nh,
            "nhanes_missing_pct": round(100 * (1 - n_nh / max(len(nh), 1)), 3),
            "bdhs_n_nonmissing": n_bd,
            "bdhs_missing_pct": round(100 * (1 - n_bd / max(len(bd), 1)), 3),
            "bdhs_prepared_column": map_col,
            "bdhs_mapping_status": map_status,
        })
    coverage = pd.DataFrame(coverage_rows)
    coverage_path = out / "BDHS2022_NHANES_full104_feature_coverage.csv"
    coverage.to_csv(coverage_path, index=False, encoding="utf-8-sig")

    pd.DataFrame(mapping_rows).to_csv(out / "BDHS2022_applied_mapping_log.csv", index=False, encoding="utf-8-sig")

    print("\n=== Full 104-feature stack created ===")
    print(f"NHANES adult rows: {len(nh):,}")
    print(f"BDHS adult candidate rows: {len(bd):,}")
    print(f"Canonical features retained: {len(feature_order)}")
    print(f"BDHS features currently populated: {(bd_obs.sum(axis=0) > 0).sum()} / {len(feature_order)}")
    print(f"Stack: {stack_path}")
    print(f"Coverage: {coverage_path}")
    print("NOTE: This is a harmonised feature stack, NOT a training-ready combined target matrix.")
    print("NHANES and BDHS label definitions remain in separate columns until audited.")
    return stack_path, coverage_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bdhs-root", required=True, help="Folder containing the FULL extracted BDHS 2022 recode files")
    ap.add_argument("--web-root", required=True, help="OneHealthNet System root")
    ap.add_argument("--ml-root", required=True, help="OneHealth-ML root")
    ap.add_argument("--bdhs-candidates", default=None, help="Existing V4 adult biomarker candidate CSV")
    ap.add_argument("--nhanes-csv", default=None, help="NHANES labelled master CSV")
    ap.add_argument("--out", required=True, help="Output directory (local/private)")
    ap.add_argument("--rebuild-crosswalk", action="store_true", help="Overwrite crosswalk template; destroys manual edits")
    args = ap.parse_args()

    bdhs_root = Path(args.bdhs_root).expanduser().resolve()
    web_root = Path(args.web_root).expanduser().resolve()
    ml_root = Path(args.ml_root).expanduser().resolve()
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    artifact = web_root / "backend" / "artifacts" / "onehealthnet"
    feature_json = artifact / "models" / "kg_feature_order.json"
    if not feature_json.is_file():
        raise SystemExit(f"Deployed feature-order JSON not found: {feature_json}")
    feature_order = json.loads(feature_json.read_text(encoding="utf-8"))
    if len(feature_order) != 104 or len(set(feature_order)) != 104:
        raise SystemExit(f"Expected 104 unique deployed features; found {len(feature_order)}")

    nhanes_csv = Path(args.nhanes_csv).resolve() if args.nhanes_csv else ml_root / "data" / "processed" / "labeled_master_all_cycles.csv"
    bdhs_candidates = Path(args.bdhs_candidates).resolve() if args.bdhs_candidates else (
        ml_root.parent / "DHS-Data" / "Bangladesh" / "processed" / "BD2022_TRAINING_PREP_V4" /
        "BD2022_adult_biomarker_candidates_LOCAL.csv"
    )

    print(f"Canonical feature order: {feature_json}")
    print(f"Feature count: {len(feature_order)}")
    print("\n[1/3] Inventoring extracted BDHS 2022 DTA files (metadata only)...")
    inventory = build_inventory(bdhs_root, out)
    print(inventory[["file", "record_type", "rows_metadata", "columns"]].to_string(index=False))

    print("\n[2/3] Creating/reusing canonical crosswalk template...")
    crosswalk_path = build_crosswalk(feature_order, out, args.rebuild_crosswalk)
    print(f"Crosswalk: {crosswalk_path}")

    print("\n[3/3] Building the 104-feature NHANES + BDHS partial stack...")
    build_feature_stack(feature_order, nhanes_csv, bdhs_candidates, crosswalk_path, out)

    print("\nStage 1 complete. No training was run and no original model/checkpoint was changed.")
    print("Review DTA inventory, variable dictionary, crosswalk, feature coverage, and mapping log before training.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
