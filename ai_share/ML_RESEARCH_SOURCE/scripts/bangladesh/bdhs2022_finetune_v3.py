#!/usr/bin/env python3
"""Research-only Bangladesh adaptation of the deployed OneHealthNet v3 ensemble.

What this does:
- Uses the existing 4 trained OneHealthNet v3 checkpoints (never overwrites them).
- Uses the exact deployed 104-feature order and seed-specific NHANES imputers/scalers.
- Maps the available BDHS 2022 PR variables to five directly comparable NHANES features:
  age, sex, weight, height, BMI. All other BDHS input features remain missing and
  are imputed using the original NHANES seed-specific imputer.
- Fine-tunes ONLY the diabetes and hypertension disease queries/output heads.
  The shared transformer and other five disease heads remain frozen.
- Mixes NHANES 2013-2018 training examples with BDHS training examples 50:50.
- Holds out BDHS PSUs for validation and testing (cluster-level split).
- Saves new Bangladesh checkpoints in a separate output folder; original files remain untouched.

Targets:
- Hypertension: BDHS proxy >=130/80 or reported prior diagnosis; NHANES uses label_hypertension.
- Diabetes: BDHS proxy fasting glucose >=7 mmol/L or prior diagnosis; NHANES uses fasting
  glucose >=126 mg/dL or DIQ010=1. This intentionally excludes HbA1c in the common fine-tuning
  target because the BDHS PR record used here does not provide HbA1c.

This is exploratory research adaptation, NOT clinical validation or a deployment-ready model.
Confirm DHS data-use permissions before any commercial model training/deployment.
"""
from __future__ import annotations
import argparse
import copy
import json
import random
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss
from torch.utils.data import DataLoader, TensorDataset, WeightedRandomSampler

DISEASES = ["diabetes", "hypertension", "ckd", "dyslipidemia", "cvd", "metabolic_syndrome", "liver_disease"]
TARGET_IDX = [0, 1]
SEEDS = [42, 123, 456, 789]
MODEL_FILES = {
    42: "onehealth_net_v3_leakfix.pt",
    123: "onehealth_v3_seed123.pt",
    456: "onehealth_v3_seed456.pt",
    789: "onehealth_v3_seed789.pt",
}
BD_FEATURES = {
    "RIDAGEYR": "age_years",
    "RIAGENDR": "sex_code",
    "BMXWT": "weight_kg",
    "BMXHT": "height_cm",
    "BMXBMI": "bmi_kg_m2",
}


class OneHealthNetV3(nn.Module):
    def __init__(self, n_features: int, n_diseases: int, leak_mask: np.ndarray,
                 d_model: int = 96, n_heads: int = 6, n_layers: int = 2, dropout: float = 0.15):
        super().__init__()
        self.n_features = n_features
        self.n_diseases = n_diseases
        self.register_buffer("leak_mask", torch.tensor(leak_mask, dtype=torch.bool))
        self.tok_weight = nn.Parameter(torch.randn(n_features, d_model) * 0.02)
        self.tok_bias = nn.Parameter(torch.zeros(n_features, d_model))
        self.mask_embed = nn.Parameter(torch.randn(d_model) * 0.02)
        layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=n_heads, dim_feedforward=d_model * 4,
            dropout=dropout, batch_first=True, activation="gelu", norm_first=True
        )
        self.encoder = nn.TransformerEncoder(layer, num_layers=n_layers)
        self.norm = nn.LayerNorm(d_model)
        self.disease_queries = nn.Parameter(torch.randn(n_diseases, d_model) * 0.02)
        self.pool_attn = nn.MultiheadAttention(d_model, n_heads, dropout=dropout, batch_first=True)
        self.heads = nn.ModuleList([nn.Linear(d_model, 1) for _ in range(n_diseases)])
        self.aux_head = nn.Linear(d_model, 1)

    def forward(self, x: torch.Tensor):
        B, Fdim = x.shape
        D = self.n_diseases
        base = x.unsqueeze(-1) * self.tok_weight.unsqueeze(0) + self.tok_bias.unsqueeze(0)
        tokens = base.unsqueeze(1).expand(B, D, Fdim, -1).clone()
        mask = self.leak_mask.unsqueeze(0).expand(B, D, Fdim)
        tokens[mask] = self.mask_embed
        tokens = tokens.reshape(B * D, Fdim, -1)
        h = self.norm(self.encoder(tokens))
        q = self.disease_queries.unsqueeze(0).expand(B, D, -1).reshape(B * D, 1, -1)
        pooled, _ = self.pool_attn(q, h, h)
        pooled = pooled.reshape(B, D, -1)
        logits = torch.stack([self.heads[i](pooled[:, i]).squeeze(-1) for i in range(D)], dim=1)
        return logits, self.aux_head(pooled.mean(dim=1))

    def forward_targets(self, x: torch.Tensor):
        """Compute only diabetes + hypertension branches for faster adaptation."""
        B, Fdim = x.shape
        D = len(TARGET_IDX)
        base = x.unsqueeze(-1) * self.tok_weight.unsqueeze(0) + self.tok_bias.unsqueeze(0)
        leak = self.leak_mask[TARGET_IDX]
        tokens = base.unsqueeze(1).expand(B, D, Fdim, -1).clone()
        mask = leak.unsqueeze(0).expand(B, D, Fdim)
        tokens[mask] = self.mask_embed
        tokens = tokens.reshape(B * D, Fdim, -1)
        h = self.norm(self.encoder(tokens))
        q = self.disease_queries[TARGET_IDX].unsqueeze(0).expand(B, D, -1).reshape(B * D, 1, -1)
        pooled, _ = self.pool_attn(q, h, h)
        pooled = pooled.reshape(B, D, -1)
        return torch.stack([self.heads[i](pooled[:, j]).squeeze(-1) for j, i in enumerate(TARGET_IDX)], dim=1)


def make_leak_mask(feature_order: list[str], leakage_map: dict) -> np.ndarray:
    mask = np.zeros((len(DISEASES), len(feature_order)), dtype=bool)
    for i, disease in enumerate(DISEASES):
        leaked = set(leakage_map.get(f"label_{disease}", leakage_map.get(disease, [])))
        for j, f in enumerate(feature_order):
            mask[i, j] = f in leaked
    return mask


def safe_metric_rows(y: np.ndarray, p: np.ndarray, masks: np.ndarray, split: str, model_name: str,
                     htn_report: np.ndarray | None = None, diabetes_report: np.ndarray | None = None) -> list[dict]:
    rows = []
    names = ["diabetes_common_proxy", "hypertension_common_proxy"]
    for j, name in enumerate(names):
        ok = masks[:, j].astype(bool)
        if ok.sum() and np.unique(y[ok, j]).size == 2:
            rows.append({
                "split": split, "model": model_name, "target": name, "n": int(ok.sum()),
                "positives": int(y[ok, j].sum()),
                "auroc": float(roc_auc_score(y[ok, j], p[ok, j])),
                "auprc": float(average_precision_score(y[ok, j], p[ok, j])),
                "brier": float(brier_score_loss(y[ok, j], p[ok, j])),
            })
        else:
            rows.append({"split": split, "model": model_name, "target": name,
                         "n": int(ok.sum()), "positives": int(y[ok, j].sum()),
                         "auroc": np.nan, "auprc": np.nan, "brier": np.nan})
    # Secondary evaluation against the BDHS report definitions; not training targets.
    for j, (name, labels) in enumerate([
        ("diabetes_BDHS_report_definition", diabetes_report),
        ("hypertension_BDHS_report_definition", htn_report),
    ]):
        if labels is None:
            continue
        ok = np.isfinite(labels)
        if ok.sum() and np.unique(labels[ok]).size == 2:
            rows.append({
                "split": split, "model": model_name, "target": name, "n": int(ok.sum()),
                "positives": int(labels[ok].sum()),
                "auroc": float(roc_auc_score(labels[ok], p[ok, j])),
                "auprc": float(average_precision_score(labels[ok], p[ok, j])),
                "brier": float(brier_score_loss(labels[ok], p[ok, j])),
            })
    return rows


def predict_two(model: OneHealthNetV3, x: np.ndarray, device: torch.device, batch_size: int = 1024) -> np.ndarray:
    model.eval()
    result = []
    with torch.inference_mode():
        for start in range(0, len(x), batch_size):
            xb = torch.from_numpy(x[start:start + batch_size]).to(device)
            logits = model.forward_targets(xb)
            result.append(torch.sigmoid(logits).cpu().numpy())
    return np.concatenate(result, axis=0) if result else np.empty((0, 2), dtype=np.float32)


def evaluate_validation(model, x: np.ndarray, y: np.ndarray, mask: np.ndarray, device: torch.device) -> float:
    p = predict_two(model, x, device)
    scores = []
    for j in range(2):
        ok = mask[:, j].astype(bool)
        if ok.sum() and np.unique(y[ok, j]).size == 2:
            scores.append(roc_auc_score(y[ok, j], p[ok, j]))
    return float(np.mean(scores)) if scores else -np.inf


def load_weights(path: Path):
    try:
        return torch.load(path, map_location="cpu", weights_only=True)
    except TypeError:  # older PyTorch
        return torch.load(path, map_location="cpu")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--web-root", required=True, help="Local OneHealthNet repository root")
    ap.add_argument("--ml-root", required=True, help="Local OneHealth-ML repository root")
    ap.add_argument("--bd-csv", required=True, help="Path to BD2022_adult_biomarker_candidates_LOCAL.csv")
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--patience", type=int, default=4)
    ap.add_argument("--batch-size", type=int, default=512)
    ap.add_argument("--lr", type=float, default=2e-4, help="Learning rate for the two target queries/heads")
    ap.add_argument("--unfreeze-shared", action="store_true", help="Also fine-tune tokenizer/transformer/pooling at 1e-5; other disease outputs then require revalidation")
    ap.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    args = ap.parse_args()

    web_root = Path(args.web_root).resolve()
    ml_root = Path(args.ml_root).resolve()
    bd_csv = Path(args.bd_csv).resolve()
    artifact = web_root / "backend" / "artifacts" / "onehealthnet"
    model_dir = artifact / "models"
    scaler_dir = artifact / "scalers"
    nhanes_csv = ml_root / "data" / "processed" / "labeled_master_all_cycles.csv"
    feature_json = model_dir / "kg_feature_order.json"
    leak_json = artifact / "leakage_map.json"

    for p in [bd_csv, nhanes_csv, feature_json, leak_json]:
        if not p.is_file():
            raise SystemExit(f"Required file not found: {p}")
    for seed, fname in MODEL_FILES.items():
        for p in [model_dir / fname, scaler_dir / f"seed{seed}_imputer.pkl", scaler_dir / f"seed{seed}_scaler.pkl"]:
            if not p.is_file():
                raise SystemExit(f"Required v3 artifact not found: {p}")

    if args.device == "auto":
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    else:
        if args.device == "cuda" and not torch.cuda.is_available():
            raise SystemExit("CUDA requested but no CUDA-enabled PyTorch device is available.")
        device = torch.device(args.device)

    random.seed(42); np.random.seed(42); torch.manual_seed(42)
    if device.type == "cuda": torch.cuda.manual_seed_all(42)
    print(f"Device: {device}")

    feature_order = json.loads(feature_json.read_text(encoding="utf-8"))
    if len(feature_order) != 104:
        raise SystemExit(f"Expected deployed 104-feature order; found {len(feature_order)}")
    missing_shared = [f for f in BD_FEATURES if f not in feature_order]
    if missing_shared:
        raise SystemExit("Expected shared features missing from model order: " + ", ".join(missing_shared))
    feat_idx = [feature_order.index(f) for f in BD_FEATURES]
    leak_map = json.loads(leak_json.read_text(encoding="utf-8"))
    leak_mask = make_leak_mask(feature_order, leak_map)

    print("Loading NHANES training cohort...")
    nh = pd.read_csv(nhanes_csv, low_memory=False)
    required_nh = ["label_hypertension", "LBXGLU", "DIQ010"] + feature_order
    missing_nh = [c for c in required_nh if c not in nh.columns]
    if missing_nh:
        raise SystemExit("NHANES master missing required columns: " + ", ".join(missing_nh[:30]))

    # NHANES hypertension target uses the original label. Diabetes common target omits HbA1c
    # so that it is closer to the BDHS fasting-glucose/history proxy.
    nh_htn = pd.to_numeric(nh["label_hypertension"], errors="coerce")
    nh_glu = pd.to_numeric(nh["LBXGLU"], errors="coerce")
    nh_diq = pd.to_numeric(nh["DIQ010"], errors="coerce")
    nh_dm_known = nh_glu.notna() | nh_diq.isin([1, 2])
    nh_dm_pos = nh_glu.ge(126) | nh_diq.eq(1)
    nh_y = np.column_stack([
        np.where(nh_dm_known, nh_dm_pos.astype(float), np.nan),
        nh_htn.to_numpy(dtype=float),
    ]).astype(np.float32)
    nh_mask = np.isfinite(nh_y).astype(np.float32)
    nh_y = np.nan_to_num(nh_y, nan=0.0)
    nh_x = nh.reindex(columns=feature_order).apply(pd.to_numeric, errors="coerce").to_numpy(dtype=np.float32)
    keep_nh = nh_mask.sum(axis=1) > 0
    nh_x, nh_y, nh_mask = nh_x[keep_nh], nh_y[keep_nh], nh_mask[keep_nh]
    if len(nh_x) < 1000:
        raise SystemExit(f"Too few NHANES training rows with compatible labels: {len(nh_x)}")
    print(f"NHANES rows retained: {len(nh_x):,}")

    print("Loading Bangladesh candidate data...")
    bd = pd.read_csv(bd_csv, low_memory=False)
    required_bd = ["age_years", "sex_code", "weight_kg", "height_cm", "bmi_kg_m2",
                   "psu", "htn_v3_comparable_proxy", "diabetes_v3_comparable_proxy",
                   "htn_bdhs_report_label", "diabetes_bdhs_report_label"]
    missing_bd = [c for c in required_bd if c not in bd.columns]
    if missing_bd:
        raise SystemExit("Bangladesh candidate CSV missing columns: " + ", ".join(missing_bd))

    bd_x = np.full((len(bd), len(feature_order)), np.nan, dtype=np.float32)
    bd_map = {
        "RIDAGEYR": "age_years", "RIAGENDR": "sex_code", "BMXWT": "weight_kg",
        "BMXHT": "height_cm", "BMXBMI": "bmi_kg_m2",
    }
    for model_feature, bd_col in bd_map.items():
        bd_x[:, feature_order.index(model_feature)] = pd.to_numeric(bd[bd_col], errors="coerce").to_numpy(dtype=np.float32)

    bd_y = np.column_stack([
        pd.to_numeric(bd["diabetes_v3_comparable_proxy"], errors="coerce").to_numpy(dtype=np.float32),
        pd.to_numeric(bd["htn_v3_comparable_proxy"], errors="coerce").to_numpy(dtype=np.float32),
    ])
    bd_mask = np.isfinite(bd_y).astype(np.float32)
    bd_y = np.nan_to_num(bd_y, nan=0.0)
    bd_groups = pd.to_numeric(bd["psu"], errors="coerce").fillna(-1).to_numpy()
    if np.unique(bd_groups).size < 10:
        raise SystemExit("Not enough distinct PSUs to create cluster-level validation/test splits.")

    idx_all = np.arange(len(bd))
    gss_test = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=2026)
    idx_trainval, idx_test = next(gss_test.split(idx_all, groups=bd_groups))
    gss_val = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=2027)
    rel_train, rel_val = next(gss_val.split(idx_trainval, groups=bd_groups[idx_trainval]))
    idx_train = idx_trainval[rel_train]
    idx_val = idx_trainval[rel_val]
    print(f"BDHS split by PSU: train={len(idx_train):,}, val={len(idx_val):,}, test={len(idx_test):,} (test PSUs held out)")
    for label_name, col in [("diabetes", 0), ("hypertension", 1)]:
        known = int(bd_mask[:, col].sum())
        positive = int(bd_y[:, col].sum())
        print(f"BDHS {label_name} common proxy: known={known:,}, positive={positive:,}, prevalence among known={positive/max(known,1):.1%}")

    outdir = artifact / "models" / "bdhs2022_transfer"
    outdir.mkdir(parents=True, exist_ok=True)
    all_seed_base_probs, all_seed_ft_probs = [], []
    output_rows = []

    for seed in SEEDS:
        print(f"\n=== Fine-tuning seed {seed} ===", flush=True)
        torch.manual_seed(1000 + seed)
        imp = joblib.load(scaler_dir / f"seed{seed}_imputer.pkl")
        sc = joblib.load(scaler_dir / f"seed{seed}_scaler.pkl")
        if getattr(imp, "n_features_in_", None) != len(feature_order) or getattr(sc, "n_features_in_", None) != len(feature_order):
            raise SystemExit(f"Seed {seed}: imputer/scaler feature count does not match 104-feature model.")

        # Keep the original v3 preprocessing exactly; this is important for token meaning.
        x_nh = sc.transform(imp.transform(nh_x)).astype(np.float32)
        x_bd = sc.transform(imp.transform(bd_x)).astype(np.float32)
        x_bd_train, x_bd_val, x_bd_test = x_bd[idx_train], x_bd[idx_val], x_bd[idx_test]

        ckpt_path = model_dir / MODEL_FILES[seed]
        model = OneHealthNetV3(len(feature_order), len(DISEASES), leak_mask).to(device)
        state = load_weights(ckpt_path)
        model.load_state_dict(state, strict=True)
        saved_mask = model.leak_mask.detach().cpu().numpy().astype(bool)
        if not np.array_equal(saved_mask, leak_mask):
            raise SystemExit(f"Seed {seed}: checkpoint leakage mask differs from deployed leakage_map.json")
        model.eval()

        base_p = predict_two(model, x_bd_test, device)
        all_seed_base_probs.append(base_p)

        # Freeze all parameters first. Always adapt only diabetes + hypertension queries/heads.
        for param in model.parameters():
            param.requires_grad_(False)
        model.disease_queries.requires_grad_(True)
        model.heads[0].requires_grad_(True)
        model.heads[1].requires_grad_(True)
        query_gradient_mask = torch.zeros_like(model.disease_queries)
        query_gradient_mask[:2, :] = 1.0
        model.disease_queries.register_hook(lambda grad, m=query_gradient_mask: grad * m)

        target_params = [model.disease_queries, *list(model.heads[0].parameters()), *list(model.heads[1].parameters())]
        param_groups = [{"params": target_params, "lr": args.lr}]
        if args.unfreeze_shared:
            # Optional second-stage transfer: update shared feature tokens + transformer + pooler.
            # Other five output heads are not trained and must not be used without revalidation.
            model.tok_weight.requires_grad_(True)
            model.tok_bias.requires_grad_(True)
            model.mask_embed.requires_grad_(True)
            for module in [model.encoder, model.norm, model.pool_attn]:
                for param in module.parameters():
                    param.requires_grad_(True)
            shared_params = [model.tok_weight, model.tok_bias, model.mask_embed]
            shared_params += list(model.encoder.parameters()) + list(model.norm.parameters()) + list(model.pool_attn.parameters())
            param_groups.append({"params": shared_params, "lr": 1e-5})
        optimizer = torch.optim.AdamW(param_groups, weight_decay=1e-4)

        x_train = np.concatenate([x_nh, x_bd_train], axis=0).astype(np.float32)
        y_train = np.concatenate([nh_y, bd_y[idx_train]], axis=0).astype(np.float32)
        m_train = np.concatenate([nh_mask, bd_mask[idx_train]], axis=0).astype(np.float32)
        # Equal expected source contribution (50% NHANES, 50% Bangladesh).
        weights = np.concatenate([
            np.full(len(x_nh), 0.5 / max(len(x_nh), 1), dtype=np.float64),
            np.full(len(x_bd_train), 0.5 / max(len(x_bd_train), 1), dtype=np.float64),
        ])
        sampler = WeightedRandomSampler(torch.from_numpy(weights), num_samples=2 * max(len(x_nh), len(x_bd_train)), replacement=True)
        dataset = TensorDataset(torch.from_numpy(x_train), torch.from_numpy(y_train), torch.from_numpy(m_train))
        loader = DataLoader(dataset, batch_size=args.batch_size, sampler=sampler, num_workers=0)

        best_auc = -np.inf
        best_state = copy.deepcopy(model.state_dict())
        bad_epochs = 0
        for epoch in range(1, args.epochs + 1):
            model.eval()  # keep frozen transformer dropout disabled; train only two disease heads/queries
            total_loss = 0.0
            for xb, yb, mb in loader:
                xb = xb.to(device); yb = yb.to(device); mb = mb.to(device)
                optimizer.zero_grad(set_to_none=True)
                logits = model.forward_targets(xb)
                loss_mat = F.binary_cross_entropy_with_logits(logits, yb, reduction="none")
                loss = (loss_mat * mb).sum() / mb.sum().clamp(min=1.0)
                loss.backward()
                trainable_params = [p for p in model.parameters() if p.requires_grad]
                torch.nn.utils.clip_grad_norm_(trainable_params, 1.0)
                optimizer.step()
                total_loss += float(loss.detach().cpu())

            val_auc = evaluate_validation(model, x_bd[idx_val], bd_y[idx_val], bd_mask[idx_val], device)
            print(f"seed={seed} epoch={epoch:02d} loss={total_loss/max(len(loader),1):.4f} BD-val mean-AUROC={val_auc:.4f}", flush=True)
            if val_auc > best_auc + 1e-4:
                best_auc = val_auc
                best_state = copy.deepcopy(model.state_dict())
                bad_epochs = 0
            else:
                bad_epochs += 1
                if bad_epochs >= args.patience:
                    print(f"Early stopping seed {seed} at epoch {epoch}")
                    break

        model.load_state_dict(best_state, strict=True)
        ft_p = predict_two(model, x_bd_test, device)
        all_seed_ft_probs.append(ft_p)
        save_path = outdir / f"onehealthnet_bdhs2022_seed{seed}.pt"
        torch.save(model.state_dict(), save_path)
        print(f"Saved: {save_path}")

    base_ensemble = np.mean(np.stack(all_seed_base_probs, axis=0), axis=0)
    ft_ensemble = np.mean(np.stack(all_seed_ft_probs, axis=0), axis=0)
    test_y = bd_y[idx_test]
    test_mask = bd_mask[idx_test]
    test_htn_report = pd.to_numeric(bd.iloc[idx_test]["htn_bdhs_report_label"], errors="coerce").to_numpy(dtype=float)
    test_dm_report = pd.to_numeric(bd.iloc[idx_test]["diabetes_bdhs_report_label"], errors="coerce").to_numpy(dtype=float)
    output_rows.extend(safe_metric_rows(test_y, base_ensemble, test_mask, "BDHS_cluster_holdout", "original_v3",
                                         htn_report=test_htn_report, diabetes_report=test_dm_report))
    output_rows.extend(safe_metric_rows(test_y, ft_ensemble, test_mask, "BDHS_cluster_holdout", "bdhs2022_head_finetuned",
                                         htn_report=test_htn_report, diabetes_report=test_dm_report))

    metrics = pd.DataFrame(output_rows)
    metrics_path = outdir / "bdhs2022_transfer_metrics.csv"
    metrics.to_csv(metrics_path, index=False)
    manifest = {
        "model": "OneHealthNet v3, Bangladesh 2022 head-only transfer adaptation",
        "seeds": SEEDS,
        "feature_count": len(feature_order),
        "Bangladesh_observed_model_features": BD_FEATURES,
        "fine_tuned_targets": ["diabetes", "hypertension"],
        "frozen": ["feature tokenizer", "shared transformer encoder", "pool attention", "aux head", "other five disease queries/heads"],
        "train_mix": "50% NHANES training observations / 50% BDHS training observations by weighted sampling",
        "BDHS_split": "cluster/PSU grouped; 20% test, 16% validation, remainder training",
        "NHANES_diabetes_target": "fasting LBXGLU >=126 mg/dL OR DIQ010=1 (HbA1c intentionally excluded for common target)",
        "BDHS_diabetes_target": "fasting glucose >=7 mmol/L OR prior diagnosis (proxy)",
        "BDHS_hypertension_target": "average second/third BP >=130/80 OR prior diagnosis (proxy)",
        "notes": [
            "Only five BDHS predictors were directly mapped; all other 99 features are imputed using original NHANES seed-specific imputers.",
            "This is an exploratory research model. Five-feature coverage may limit discrimination and calibration.",
            "The BDHS report-definition outcomes are evaluated separately and are not the fine-tuning target.",
            "No survey weights are used for predictive fitting; hv005 in the candidate file is not a validated biomarker-subsample weight.",
            "Original v3 checkpoints and preprocessing files are not modified.",
            "Only diabetes/hypertension are adaptation targets; other five disease outputs are not Bangladesh-validated. If --unfreeze-shared is used, their shared representation changes and they require revalidation before any use.",
        ],
    }
    (outdir / "bdhs2022_transfer_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("\n=== Bangladesh PSU-held-out ensemble metrics ===")
    print(metrics.to_string(index=False))
    print(f"\nMetrics: {metrics_path}")
    print(f"New model checkpoints: {outdir}")
    print("Original v3 checkpoints were not changed.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
