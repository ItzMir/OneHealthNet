"""
Regenerate per-seed imputers and scalers for OneHealth-Net.

The originals were computed as local variables during Kaggle training and
were not saved. Because median/mean computation is deterministic given the
same data and same train split, we can regenerate them exactly here.

Run: python -m src.models.deep_learning.regenerate_scalers
"""

import os
import json
import numpy as np
import pandas as pd
import joblib
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split

# --- Paths ---
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PROCESSED_DIR = os.path.join(PROJECT_ROOT, "data", "processed")
MODEL_DIR = os.path.join(PROJECT_ROOT, "models", "deep_learning")
SCALER_DIR = os.path.join(MODEL_DIR, "scalers")
os.makedirs(SCALER_DIR, exist_ok=True)

# --- Constants (must match training) ---
DISEASES = [
    "diabetes", "hypertension", "ckd", "dyslipidemia",
    "cvd", "metabolic_syndrome", "liver_disease",
]
SEEDS = [42, 123, 456, 789]
TEST_SIZE = 0.2

# --- Step 1: rebuild the canonical feature order ---
# This is the exact same procedure used in Kaggle Cell 1
with open(os.path.join(PROCESSED_DIR, "feature_names.json")) as f:
    FEATURE_NAMES = json.load(f)

master = pd.read_csv(os.path.join(PROCESSED_DIR, "labeled_master_all_cycles.csv"))

all_features = set()
for label, feats in FEATURE_NAMES.items():
    all_features.update(feats)
all_features = sorted([f for f in all_features if f in master.columns])
n_features = len(all_features)
print(f"Canonical feature count: {n_features}")

# Save the canonical order so it matches what Kaggle saved
with open(os.path.join(MODEL_DIR, "kg_feature_order.json"), "w") as f:
    json.dump(all_features, f)
print(f"Saved kg_feature_order.json ({n_features} features)")

# --- Step 2: build X_raw exactly as in training ---
label_cols = [f"label_{d}" for d in DISEASES]
mask = master[label_cols].notna().any(axis=1)
X_raw = master.loc[mask, all_features].apply(
    pd.to_numeric, errors="coerce"
).values.astype(np.float32)
print(f"X_raw shape: {X_raw.shape}")

# --- Step 3: regenerate per-seed imputer + scaler ---
for seed in SEEDS:
    idx_tr, _ = train_test_split(
        np.arange(X_raw.shape[0]),
        test_size=TEST_SIZE,
        random_state=seed,
        shuffle=True,
    )
    imp_s = SimpleImputer(strategy="median").fit(X_raw[idx_tr])
    sc_s = StandardScaler().fit(imp_s.transform(X_raw[idx_tr]))

    imp_path = os.path.join(SCALER_DIR, f"seed{seed}_imputer.pkl")
    sc_path = os.path.join(SCALER_DIR, f"seed{seed}_scaler.pkl")
    joblib.dump(imp_s, imp_path)
    joblib.dump(sc_s, sc_path)

    print(f"Seed {seed}: saved imputer ({imp_s.n_features_in_} features) "
          f"and scaler ({sc_s.n_features_in_} features)")

# --- Step 4: also save global medians (documentation) ---
global_medians = SimpleImputer(strategy="median").fit(X_raw)
medians_series = pd.Series(global_medians.statistics_, index=all_features)
medians_series.to_json(
    os.path.join(SCALER_DIR, "feature_medians.json"), indent=2
)
print(f"Saved feature_medians.json")

print(f"\n✅ All artifacts saved to {SCALER_DIR}")