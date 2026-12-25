"""
Verify that regenerated scalers produce the correct predictions.

Loads seed 42's model + imputer + scaler, runs inference on the external
cohort, and compares the resulting AUROC to the known 0.8245.
"""

import os
import json
import numpy as np
import pandas as pd
import joblib
import torch
import torch.nn as nn
from sklearn.metrics import roc_auc_score

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PROCESSED_DIR = os.path.join(PROJECT_ROOT, "data", "processed")
MODEL_DIR = os.path.join(PROJECT_ROOT, "models", "deep_learning")
SCALER_DIR = os.path.join(MODEL_DIR, "scalers")

DISEASES = ["diabetes", "hypertension", "ckd", "dyslipidemia",
            "cvd", "metabolic_syndrome", "liver_disease"]

# --- Reproduce OneHealthNet class ---
class OneHealthNet(nn.Module):
    def __init__(self, n_features, n_diseases, leak_mask,
                 d_model=96, n_heads=6, n_layers=2, dropout=0.15):
        super().__init__()
        self.n_features, self.n_diseases = n_features, n_diseases
        self.register_buffer("leak_mask", torch.tensor(leak_mask, dtype=torch.bool))
        self.tok_weight = nn.Parameter(torch.randn(n_features, d_model) * 0.02)
        self.tok_bias   = nn.Parameter(torch.zeros(n_features, d_model))
        self.mask_embed = nn.Parameter(torch.randn(d_model) * 0.02)
        el = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=n_heads, dim_feedforward=d_model * 4,
            dropout=dropout, batch_first=True, activation="gelu", norm_first=True,
        )
        self.encoder = nn.TransformerEncoder(el, num_layers=n_layers)
        self.norm = nn.LayerNorm(d_model)
        self.disease_queries = nn.Parameter(torch.randn(n_diseases, d_model) * 0.02)
        self.pool_attn = nn.MultiheadAttention(d_model, n_heads,
                                               dropout=dropout, batch_first=True)
        self.heads = nn.ModuleList([nn.Linear(d_model, 1) for _ in range(n_diseases)])
        self.aux_head = nn.Linear(d_model, 1)

    def forward(self, x):
        B, F = x.shape
        D = self.n_diseases
        base = x.unsqueeze(-1) * self.tok_weight.unsqueeze(0) + self.tok_bias.unsqueeze(0)
        tokens = base.unsqueeze(1).expand(B, D, F, -1).clone()
        m = self.leak_mask.unsqueeze(0).expand(B, D, F)
        tokens[m] = self.mask_embed
        tokens = tokens.reshape(B * D, F, -1)
        h = self.norm(self.encoder(tokens))
        q = self.disease_queries.unsqueeze(0).expand(B, D, -1).reshape(B * D, 1, -1)
        pooled, _ = self.pool_attn(q, h, h)
        pooled = pooled.reshape(B, D, -1)
        logits = torch.stack([self.heads[i](pooled[:, i]).squeeze(-1) for i in range(D)], dim=1)
        return logits, self.aux_head(pooled.mean(dim=1))


# --- Load features, leakage map, and scalers ---
with open(os.path.join(MODEL_DIR, "kg_feature_order.json")) as f:
    all_features = json.load(f)
n_features = len(all_features)

with open(os.path.join(PROCESSED_DIR, "leakage_map.json")) as f:
    LEAKAGE_MAP = json.load(f)

use_bare = "diabetes" in LEAKAGE_MAP and "label_diabetes" not in LEAKAGE_MAP
def get_leaks(d):
    return LEAKAGE_MAP.get(d if use_bare else f"label_{d}", [])

LEAK_MASK = np.zeros((len(DISEASES), n_features), dtype=bool)
for i, d in enumerate(DISEASES):
    for j, f in enumerate(all_features):
        if f in set(get_leaks(d)): LEAK_MASK[i, j] = True

# --- Load external data ---
ext = pd.read_csv(os.path.join(PROCESSED_DIR, "external_full_curated.csv"))
X_ext = np.full((ext.shape[0], n_features), np.nan, dtype=np.float32)
for j, f in enumerate(all_features):
    if f in ext.columns:
        X_ext[:, j] = pd.to_numeric(ext[f], errors="coerce").values

label_cols = [f"label_{d}" for d in DISEASES]
Y_ext = ext[label_cols].values.astype(np.float32)
Y_ext_present = (~np.isnan(Y_ext)).astype(np.float32)
Y_ext = np.nan_to_num(Y_ext, nan=0.0)

# --- Load seed 42's model + scaler ---
model = OneHealthNet(n_features, len(DISEASES), LEAK_MASK)
model.load_state_dict(torch.load(
    os.path.join(MODEL_DIR, "onehealth_net_v3_leakfix.pt"), map_location="cpu"
))
model.eval()

imp = joblib.load(os.path.join(SCALER_DIR, "seed42_imputer.pkl"))
sc  = joblib.load(os.path.join(SCALER_DIR, "seed42_scaler.pkl"))

X_ext_scaled = sc.transform(imp.transform(X_ext)).astype(np.float32)

# --- Inference ---
with torch.no_grad():
    logits, _ = model(torch.tensor(X_ext_scaled))
    probs = torch.sigmoid(logits).numpy()

# --- Compute AUROC ---
print("Seed 42 external AUROC (expected 0.8245):")
aurocs = []
for i, d in enumerate(DISEASES):
    lab = Y_ext_present[:, i] == 1
    a = roc_auc_score(Y_ext[lab, i], probs[lab, i])
    aurocs.append(a)
    print(f"  {d:22s} {a:.4f}")

print(f"\nMean AUROC: {np.mean(aurocs):.4f}")
print("Expected:  0.8245")
print("Match:" , "✅" if abs(np.mean(aurocs) - 0.8245) < 0.005 else "❌ MISMATCH")