"""
Phase 1B — Validate the clinical concept mapping for the 104 OneHealth-Net features.

Reads
-----
  data/graph/phase1b/feature_to_concept_mapping_v1.csv
  data/processed/feature_names.json
  data/processed/leakage_map.json
  data/graph/phase1_seed/task_feature_policy.csv

Writes
------
  data/graph/phase1b/mapping_validation_report.json
  data/graph/phase1b/mapping_review_queue.csv
  data/graph/phase1b/concept_nodes.csv
  data/graph/phase1b/feature_to_concept_edges.csv
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd  # pyright: ignore[reportMissingModuleSource]

# -----------------------------------------------------------------------------
# Paths (portable — works from the project root)
# -----------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[2]
PHASE1B = ROOT / "data" / "graph" / "phase1b"
SEED = ROOT / "data" / "graph" / "phase1_seed"
PROCESSED = ROOT / "data" / "processed"

MAPPING_CSV = PHASE1B / "feature_to_concept_mapping_v1.csv"
FEATURE_NAMES_JSON = PROCESSED / "feature_names.json"
LEAKAGE_MAP_JSON = PROCESSED / "leakage_map.json"
TASK_POLICY_CSV = SEED / "task_feature_policy.csv"

REPORT_JSON = PHASE1B / "mapping_validation_report.json"
REVIEW_QUEUE_CSV = PHASE1B / "mapping_review_queue.csv"
CONCEPT_NODES_CSV = PHASE1B / "concept_nodes.csv"
EDGES_CSV = PHASE1B / "feature_to_concept_edges.csv"

# -----------------------------------------------------------------------------
# Schemas
# -----------------------------------------------------------------------------
REQUIRED_COLS = [
    "nhanes_variable", "ml_variable", "feature_id",
    "clinical_concept_id", "clinical_concept_label", "measurement_aspect",
    "concept_type", "measurement_domain", "unit",
    "source_component", "clinical_category", "loinc_code", "snomed_code",
    "evidence_status", "is_label_source_for", "leakage_diseases", "mapping_notes",
]

VALID_CONCEPT_TYPES = {
    "demographic_attribute", "socioeconomic_indicator", "environmental_indicator",
    "anthropometric_measurement", "vital_sign", "laboratory_measurement",
    "behavioral_construct", "medical_history_construct", "family_history_construct",
    "self_rated_health_construct",
}
VALID_DOMAINS = {"questionnaire", "examination", "laboratory"}
VALID_EVIDENCE = {"guideline_aligned", "literature_supported", "needs_review"}

LOINC_RE = re.compile(r"^\d{3,5}-\d$")
SNOMED_RE = re.compile(r"^\d{6,18}$")

DISEASE_TOKENS = {
    "diabetes": "Diabetes",
    "hypertension": "Hypertension",
    "ckd": "CKD",
    "dyslipidemia": "Dyslipidemia",
    "cvd": "CVD",
    "metabolic_syndrome": "Metabolic Syndrome",
    "liver_disease": "Liver",
}

# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def load_json(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def collect_union_features(feature_names: dict) -> set:
    """Union of the seven per-disease feature lists in feature_names.json."""
    out = set()
    for _, feats in feature_names.items():
        out.update(feats)
    return out


def leakage_per_feature(leakage_map: dict) -> dict:
    """
    Returns dict: nhanes_variable -> set of disease labels (as friendly names).
    Handles both 'label_diabetes' and 'diabetes' keys.
    """
    out = {}
    for key, feats in leakage_map.items():
        disease_key = key.replace("label_", "").lower()
        friendly = DISEASE_TOKENS.get(disease_key, disease_key)
        for f in feats:
            out.setdefault(f, set()).add(friendly)
    return out


def is_placeholder(code: str) -> bool:
    return code.strip().lower() == "to_be_assigned" or code.strip() == ""


def main() -> int:
    errors = []
    warnings = []

    # 1. Load inputs ---------------------------------------------------------
    if not MAPPING_CSV.exists():
        print(f"FATAL: mapping CSV not found: {MAPPING_CSV}")
        return 1
    df = pd.read_csv(MAPPING_CSV, dtype=str).fillna("")

    feature_names = load_json(FEATURE_NAMES_JSON)
    leakage_map = load_json(LEAKAGE_MAP_JSON)
    union_features = collect_union_features(feature_names)
    expected_leaks = leakage_per_feature(leakage_map)

    # 2. Structural checks ---------------------------------------------------
    missing_cols = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing_cols:
        errors.append({"check": "missing_columns", "detail": missing_cols})

    if len(df) != 104:
        errors.append({"check": "row_count", "expected": 104, "got": len(df)})

    # 3. Coverage ------------------------------------------------------------
    provided = set(df["nhanes_variable"].str.strip())
    missing = sorted(union_features - provided)
    extra = sorted(provided - union_features)
    if missing:
        errors.append({"check": "features_missing_from_csv", "detail": missing})
    if extra:
        errors.append({"check": "features_in_csv_not_in_union", "detail": extra})

    # 4. Duplicates ----------------------------------------------------------
    dupes = df[df.duplicated(subset=["nhanes_variable"], keep=False)]
    if len(dupes):
        errors.append({
            "check": "duplicate_features",
            "detail": dupes["nhanes_variable"].tolist(),
        })

    # 5. Required fields -----------------------------------------------------
    required_non_empty = [
        "nhanes_variable", "ml_variable", "feature_id",
        "clinical_concept_id", "clinical_concept_label",
        "concept_type", "measurement_domain", "unit",
        "source_component", "clinical_category", "evidence_status",
    ]
    for col in required_non_empty:
        blanks = df[df[col].str.strip() == ""]["nhanes_variable"].tolist()
        if blanks:
            errors.append({"check": f"blank_field::{col}", "detail": blanks})

    # 6. Enumerations --------------------------------------------------------
    bad_ct = df[~df["concept_type"].isin(VALID_CONCEPT_TYPES)]["nhanes_variable"].tolist()
    if bad_ct:
        errors.append({"check": "invalid_concept_type", "detail": bad_ct})

    bad_dom = df[~df["measurement_domain"].isin(VALID_DOMAINS)]["nhanes_variable"].tolist()
    if bad_dom:
        errors.append({"check": "invalid_measurement_domain", "detail": bad_dom})

    bad_ev = df[~df["evidence_status"].isin(VALID_EVIDENCE)]["nhanes_variable"].tolist()
    if bad_ev:
        errors.append({"check": "invalid_evidence_status", "detail": bad_ev})

    # 7. LOINC/SNOMED format ------------------------------------------------
    for _, row in df.iterrows():
        loinc = row["loinc_code"].strip()
        snomed = row["snomed_code"].strip()
        if not is_placeholder(loinc) and not LOINC_RE.match(loinc):
            warnings.append({
                "feature": row["nhanes_variable"], "field": "loinc_code",
                "value": loinc, "reason": "does_not_match_loinc_pattern",
            })
        if not is_placeholder(snomed) and not SNOMED_RE.match(snomed):
            warnings.append({
                "feature": row["nhanes_variable"], "field": "snomed_code",
                "value": snomed, "reason": "does_not_match_snomed_numeric_pattern",
            })

    # 8. Label source vs leakage map consistency ---------------------------
    # Every feature with non-empty is_label_source_for must appear in leakage_map
    # for all of those diseases.
    for _, row in df.iterrows():
        feat = row["nhanes_variable"]
        declared = {d.strip() for d in row["is_label_source_for"].split("|") if d.strip()}
        if not declared:
            continue
        mapped = expected_leaks.get(feat, set())
        missing_from_leakage = declared - mapped
        if missing_from_leakage:
            errors.append({
                "check": "label_source_not_in_leakage_map",
                "feature": feat,
                "declared": sorted(declared),
                "missing": sorted(missing_from_leakage),
            })

    # 9. Leakage column vs leakage_map.json --------------------------------
    for _, row in df.iterrows():
        feat = row["nhanes_variable"]
        declared = {d.strip() for d in row["leakage_diseases"].split("|") if d.strip()}
        expected = expected_leaks.get(feat, set())
        if declared != expected:
            warnings.append({
                "feature": feat,
                "field": "leakage_diseases",
                "declared": sorted(declared),
                "expected_from_leakage_map": sorted(expected),
            })

    # 10. Concept identity sanity ------------------------------------------
    # Every concept_id must have exactly one label and one concept_type.
    conflicts = {}
    for _, row in df.iterrows():
        cid = row["clinical_concept_id"].strip()
        triplet = (row["clinical_concept_label"].strip(),
                   row["concept_type"].strip(),
                   row["measurement_domain"].strip())
        conflicts.setdefault(cid, set()).add(triplet)
    for cid, triplets in conflicts.items():
        if len(triplets) > 1:
            errors.append({
                "check": "concept_id_label_conflict",
                "concept_id": cid,
                "variants": sorted(triplets),
            })

    # 11. Emission — concept nodes -----------------------------------------
    concept_rows = []
    grouped = df.groupby("clinical_concept_id", sort=False)
    for cid, group in grouped:
        first = group.iloc[0]
        features = "|".join(sorted(group["nhanes_variable"].tolist()))
        prim_loinc = next((v for v in group["loinc_code"] if not is_placeholder(v)),
                          "to_be_assigned")
        prim_snomed = next((v for v in group["snomed_code"] if not is_placeholder(v)),
                           "to_be_assigned")
        statuses = Counter(group["evidence_status"])
        worst = "needs_review" if "needs_review" in statuses else (
            "literature_supported" if "literature_supported" in statuses
            else "guideline_aligned")
        concept_rows.append({
            "concept_id": cid,
            "concept_label": first["clinical_concept_label"],
            "concept_type": first["concept_type"],
            "measurement_domain": first["measurement_domain"],
            "clinical_category": first["clinical_category"],
            "primary_loinc": prim_loinc,
            "primary_snomed": prim_snomed,
            "source_features": features,
            "source_feature_count": len(group),
            "evidence_status_aggregate": worst,
            "notes": first["mapping_notes"],
        })
    concept_nodes = pd.DataFrame(concept_rows).sort_values("concept_id").reset_index(drop=True)
    concept_nodes.to_csv(CONCEPT_NODES_CSV, index=False)

    # 12. Emission — feature→concept edges ---------------------------------
    edge_rows = []
    for _, row in df.iterrows():
        edge_rows.append({
            "source_id": row["nhanes_variable"],
            "relation": "maps_to",
            "target_id": row["clinical_concept_id"],
            "feature_id": row["feature_id"],
            "measurement_aspect": row["measurement_aspect"],
            "evidence_status": row["evidence_status"],
            "notes": row["mapping_notes"],
        })
    edges = pd.DataFrame(edge_rows)
    edges.to_csv(EDGES_CSV, index=False)

    # 13. Review queue — only the rows the clinician should check first
    review_mask = (df["evidence_status"] == "needs_review") | \
                  (df["loinc_code"].apply(is_placeholder)) | \
                  (df["snomed_code"].apply(is_placeholder))
    queue = df.loc[review_mask, [
        "nhanes_variable", "feature_id", "clinical_concept_id",
        "clinical_concept_label", "evidence_status", "loinc_code", "snomed_code",
    ]].copy()
    queue["issues"] = queue.apply(
        lambda r: "; ".join(
            [x for x in [
                "needs_review_status" if r["evidence_status"] == "needs_review" else "",
                "loinc_missing" if is_placeholder(r["loinc_code"]) else "",
                "snomed_missing" if is_placeholder(r["snomed_code"]) else "",
            ] if x]
        ),
        axis=1,
    )
    queue.to_csv(REVIEW_QUEUE_CSV, index=False)

    # 14. Summary ------------------------------------------------------------
    status_counts = df["evidence_status"].value_counts().to_dict()
    ct_counts = df["concept_type"].value_counts().to_dict()
    dom_counts = df["measurement_domain"].value_counts().to_dict()

    report = {
        "input_csv": str(MAPPING_CSV.relative_to(ROOT)),
        "rows_in_csv": int(len(df)),
        "unique_concepts": int(df["clinical_concept_id"].nunique()),
        "features_grouped_under_shared_concepts": int(
            len(df[df.duplicated("clinical_concept_id", keep=False)])
        ),
        "errors": errors,
        "warnings": warnings,
        "evidence_status_counts": {k: int(v) for k, v in status_counts.items()},
        "concept_type_counts": {k: int(v) for k, v in ct_counts.items()},
        "measurement_domain_counts": {k: int(v) for k, v in dom_counts.items()},
        "outputs": {
            "concept_nodes": str(CONCEPT_NODES_CSV.relative_to(ROOT)),
            "feature_to_concept_edges": str(EDGES_CSV.relative_to(ROOT)),
            "review_queue": str(REVIEW_QUEUE_CSV.relative_to(ROOT)),
            "report": str(REPORT_JSON.relative_to(ROOT)),
        },
        "verdict": "PASS" if not errors else "FAIL",
    }
    with open(REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # 15. Console summary ----------------------------------------------------
    print("=" * 72)
    print(f"PHASE 1B MAPPING VALIDATION   [{report['verdict']}]")
    print("=" * 72)
    print(f"Rows               : {report['rows_in_csv']} / 104")
    print(f"Unique concepts    : {report['unique_concepts']}")
    print(f"Errors             : {len(errors)}")
    print(f"Warnings           : {len(warnings)}")
    print(f"Evidence split     : {report['evidence_status_counts']}")
    print(f"Concept types      : {report['concept_type_counts']}")
    print(f"Domains            : {report['measurement_domain_counts']}")
    print()
    if errors:
        print("--- ERRORS (must fix) ---")
        for e in errors:
            print(json.dumps(e, indent=2))
        print()
    if warnings:
        print(f"--- WARNINGS ({len(warnings)} total, first 10 shown) ---")
        for w in warnings[:10]:
            print(json.dumps(w, indent=2))
        print()
    print("Outputs:")
    for k, v in report["outputs"].items():
        print(f"  {k:28s} -> {v}")
    print()
    print(f"Review queue rows: {len(queue)}")
    print("Done.")
    return 0 if not errors else 2


if __name__ == "__main__":
    sys.exit(main())