"""
Phase 1B correction — MCQ160L is NOT a liver label source.

Context
-------
Master_Feature_Catalog classifies MCQ160L ("ever diagnosed with any liver condition")
as a supplementary liver label, but the deployed label_generation.py uses only
ALT/AST/GGT + BMI. The deployed leakage_map.json does not mask MCQ160L for liver.

Decision
--------
Follow the deployed artifacts: MCQ160L is a predictor, not a label source.
Defer the "should it be masked for liver?" question to Phase 1C clinical review.

This script is idempotent — running it twice has no additional effect.
"""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSV = ROOT / "data" / "graph" / "phase1b" / "feature_to_concept_mapping_v1.csv"

df = pd.read_csv(CSV, dtype=str).fillna("")
mask = df["nhanes_variable"] == "MCQ160L"

if not mask.any():
    raise SystemExit("ERROR: MCQ160L row not found in mapping CSV.")

df.loc[mask, "is_label_source_for"] = ""
df.loc[mask, "leakage_diseases"] = ""
df.loc[mask, "evidence_status"] = "needs_review"
df.loc[mask, "mapping_notes"] = (
    "Master_Feature_Catalog labels MCQ160L as supplementary liver label, but "
    "label_generation.py uses only ALT/AST/GGT+BMI. Defer to Phase 1C clinician "
    "review whether it should be a liver label source."
)

df.to_csv(CSV, index=False)
print(f"Patched MCQ160L. Row now:")
print(df.loc[mask, [
    "nhanes_variable", "is_label_source_for", "leakage_diseases", "evidence_status"
]].to_string(index=False))
print(f"\nTotal rows: {len(df)}")