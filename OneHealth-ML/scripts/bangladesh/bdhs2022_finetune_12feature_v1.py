#!/usr/bin/env python3
"""Transfer-initialize a 12-feature Bangladesh model from OneHealthNet v3.

This is a controlled research experiment, not a deployment model.
- Reuses the exact pretrained tokenizer rows for twelve harmonised features.
- Reuses the pretrained transformer encoder, disease queries and disease heads.
- Slices the original 104-feature imputer/scaler statistics to the same twelve features.
- Trains diabetes + hypertension targets only; other outputs are not assessed.
- Mixes adult NHANES 2013-2018 and BDHS 2022 training observations 50:50.
- Splits BDHS by stratum+PSU so held-out clusters do not enter train/validation.
- Keeps original v3 checkpoints untouched; outputs go under OneHealth-ML/outputs.

No participant-level data is uploaded or printed. Keep the DHS CSV private.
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
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss
from sklearn.model_selection import GroupShuffleSplit
from torch.utils.data import DataLoader, TensorDataset, WeightedRandomSampler

DISEASES = ["diabetes", "hypertension", "ckd", "dyslipidemia", "cvd", "metabolic_syndrome", "liver_disease"]
TARGETS = ["diabetes", "hypertension"]
TARGET_IDX = [0, 1]
SEEDS = [42, 123, 456, 789]
MODEL_FILES = {
    42: "onehealth_net_v3_leakfix.pt",
    123: "onehealth_v3_seed123.pt",
    456: "onehealth_v3_seed456.pt",
    789: "onehealth_v3_seed789.pt",
}
# Only directly comparable inputs are included; six BP readings are masked from the hypertension head by the pretrained leakage mask.
BD_MAP = {
    "RIDAGEYR": "age_years",
    "RIAGENDR": "sex_code",
    "BMXWT": "weight_kg",
    "BMXHT": "height_cm",
    "BMXBMI": "bmi_kg_m2",
    "DMDHHSIZ": "household_size",
    "BPXSY1": "sbp_reading1_mmhg",
    "BPXSY2": "sbp_reading2_mmhg",
    "BPXSY3": "sbp_reading3_mmhg",
    "BPXDI1": "dbp_reading1_mmhg",
    "BPXDI2": "dbp_reading2_mmhg",
    "BPXDI3": "dbp_reading3_mmhg",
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

    def forward_targets(self, x: torch.Tensor) -> torch.Tensor:
        """Return diabetes/hypertension logits, retaining the original branch order."""
        batch, _ = x.shape
        base = x.unsqueeze(-1) * self.tok_weight.unsqueeze(0) + self.tok_bias.unsqueeze(0)
        leak = self.leak_mask[TARGET_IDX]
        tokens = base.unsqueeze(1).expand(batch, 2, self.n_features, -1).clone()
        mask = leak.unsqueeze(0).expand(batch, 2, self.n_features)
        tokens[mask] = self.mask_embed
        tokens = tokens.reshape(batch * 2, self.n_features, -1)
        hidden = self.norm(self.encoder(tokens))
        query = self.disease_queries[TARGET_IDX].unsqueeze(0).expand(batch, 2, -1).reshape(batch * 2, 1, -1)
        pooled, _ = self.pool_attn(query, hidden, hidden)
        pooled = pooled.reshape(batch, 2, -1)
        return torch.stack([
            self.heads[0](pooled[:, 0]).squeeze(-1),
            self.heads[1](pooled[:, 1]).squeeze(-1),
        ], dim=1)


def load_weights(path: Path):
    try:
        return torch.load(path, map_location="cpu", weights_only=True)
    except TypeError:
        return torch.load(path, map_location="cpu")


def make_leak_mask(feature_order: list[str], leakage_map: dict) -> np.ndarray:
    mask = np.zeros((len(DISEASES), len(feature_order)), dtype=bool)
    for i, disease in enumerate(DISEASES):
        leaked = set(leakage_map.get(f"label_{disease}", leakage_map.get(disease, [])))
        for j, feature in enumerate(feature_order):
            mask[i, j] = feature in leaked
    return mask


def subset_transform(raw: np.ndarray, imputer, scaler, feature_indices: list[int]) -> np.ndarray:
    """Exactly apply the selected columns of the original 104-feature pipeline."""
    medians = np.asarray(imputer.statistics_, dtype=np.float32)[feature_indices]
    means = np.asarray(scaler.mean_, dtype=np.float32)[feature_indices]
    scales = np.asarray(scaler.scale_, dtype=np.float32)[feature_indices]
    x = np.asarray(raw, dtype=np.float32).copy()
    x[~np.isfinite(x)] = np.nan
    missing = np.isnan(x)
    x = np.where(missing, medians.reshape(1, -1), x)
    return ((x - means.reshape(1, -1)) / scales.reshape(1, -1)).astype(np.float32)


def load_seed_subset_model(checkpoint: Path, full_mask: np.ndarray, feature_idx: list[int], device: torch.device):
    state = load_weights(checkpoint)
    saved_mask = state["leak_mask"].detach().cpu().numpy().astype(bool)
    if not np.array_equal(saved_mask, full_mask):
        raise SystemExit(f"Checkpoint leakage mask differs from leakage_map.json: {checkpoint.name}")
    # Slice only feature-specific parameters. The pretrained transformer, query
    # weights, heads and all other tensors retain their original values/shapes.
    sliced = dict(state)
    idx_tensor = torch.as_tensor(feature_idx, dtype=torch.long)
    sliced["tok_weight"] = state["tok_weight"].index_select(0, idx_tensor).clone()
    sliced["tok_bias"] = state["tok_bias"].index_select(0, idx_tensor).clone()
    sliced["leak_mask"] = state["leak_mask"].index_select(1, idx_tensor).clone()
    small_mask = sliced["leak_mask"].cpu().numpy().astype(bool)
    model = OneHealthNetV3(len(feature_idx), len(DISEASES), small_mask).to(device)
    model.load_state_dict(sliced, strict=True)
    return model


def make_targets_nhanes(nh: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    age = pd.to_numeric(nh["RIDAGEYR"], errors="coerce")
    adult = age.ge(18)
    nh = nh.loc[adult].copy()
    glu = pd.to_numeric(nh["LBXGLU"], errors="coerce")
    diq = pd.to_numeric(nh["DIQ010"], errors="coerce")
    dm_known = glu.notna() | diq.isin([1, 2])
    if "RIDEXPRG" in nh.columns:
        pregnant = pd.to_numeric(nh["RIDEXPRG"], errors="coerce").eq(1)
        dm_known = dm_known & ~pregnant
    dm = pd.Series(np.nan, index=nh.index, dtype="float64")
    dm.loc[dm_known] = ((glu.ge(126)) | diq.eq(1)).loc[dm_known].astype(float)
    htn = pd.to_numeric(nh["label_hypertension"], errors="coerce")
    y = np.column_stack([dm.to_numpy(dtype=float), htn.to_numpy(dtype=float)]).astype(np.float32)
    mask = np.isfinite(y).astype(np.float32)
    y = np.nan_to_num(y, nan=0.0)
    return y, mask, nh


def metrics_for(y: np.ndarray, p: np.ndarray, mask: np.ndarray, split: str, model_name: str,
                bd_report: pd.DataFrame | None = None) -> list[dict]:
    rows: list[dict] = []
    for j, target in enumerate(TARGETS):
        valid = mask[:, j].astype(bool)
        if valid.sum() and np.unique(y[valid, j]).size == 2:
            rows.append({"split": split, "model": model_name, "target": target + "_common_proxy",
                         "n": int(valid.sum()), "positives": int(y[valid, j].sum()),
                         "auroc": float(roc_auc_score(y[valid, j], p[valid, j])),
                         "auprc": float(average_precision_score(y[valid, j], p[valid, j])),
                         "brier": float(brier_score_loss(y[valid, j], p[valid, j]))})
        else:
            rows.append({"split": split, "model": model_name, "target": target + "_common_proxy",
                         "n": int(valid.sum()), "positives": int(y[valid, j].sum()),
                         "auroc": np.nan, "auprc": np.nan, "brier": np.nan})
    if bd_report is not None:
        for j, (target, col) in enumerate([
            ("diabetes_BDHS_report_definition", "diabetes_bdhs_report_label"),
            ("hypertension_BDHS_report_definition", "htn_bdhs_report_label"),
        ]):
            if col not in bd_report:
                continue
            lab = pd.to_numeric(bd_report[col], errors="coerce").to_numpy(dtype=float)
            valid = np.isfinite(lab)
            if valid.sum() and np.unique(lab[valid]).size == 2:
                rows.append({"split": split, "model": model_name, "target": target,
                             "n": int(valid.sum()), "positives": int(lab[valid].sum()),
                             "auroc": float(roc_auc_score(lab[valid], p[valid, j])),
                             "auprc": float(average_precision_score(lab[valid], p[valid, j])),
                             "brier": float(brier_score_loss(lab[valid], p[valid, j]))})
    return rows


def predict_two(model, x: np.ndarray, device: torch.device, batch_size: int = 1024) -> np.ndarray:
    model.eval()
    parts = []
    with torch.inference_mode():
        for start in range(0, len(x), batch_size):
            xb = torch.from_numpy(x[start:start + batch_size]).to(device)
            parts.append(torch.sigmoid(model.forward_targets(xb)).cpu().numpy())
    return np.concatenate(parts, axis=0) if parts else np.empty((0, 2), dtype=np.float32)


def has_both_classes(y: np.ndarray, mask: np.ndarray, indices: np.ndarray) -> bool:
    for j in range(2):
        ok = mask[indices, j].astype(bool)
        if ok.sum() < 20 or np.unique(y[indices[ok], j]).size < 2:
            return False
    return True


def grouped_split(groups: np.ndarray, y: np.ndarray, mask: np.ndarray):
    all_idx = np.arange(len(groups))
    # Retry split seeds until train, validation and test all contain both classes
    # for each target. The split unit is the sampling stratum + PSU, not person.
    for seed in range(2026, 2126):
        test_split = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=seed)
        trainval, test = next(test_split.split(all_idx, groups=groups))
        val_split = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=seed + 1000)
        train_rel, val_rel = next(val_split.split(trainval, groups=groups[trainval]))
        train, val = trainval[train_rel], trainval[val_rel]
        if has_both_classes(y, mask, train) and has_both_classes(y, mask, val) and has_both_classes(y, mask, test):
            return train, val, test, seed
    raise SystemExit("Could not create PSU-held-out train/validation/test splits with both classes for both targets. Inspect label availability and PSU coding.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-root", required=True, help="OneHealthNet System repository root")
    parser.add_argument("--ml-root", required=True, help="OneHealth-ML repository root")
    parser.add_argument("--bd-csv", required=True, help="Private local BD2022_adult_biomarker_candidates_LOCAL.csv")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--patience", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--lr-head", type=float, default=2e-4)
    parser.add_argument("--lr-shared", type=float, default=1e-5)
    parser.add_argument("--unfreeze-shared", action="store_true", help="Also fine-tune tokenizer/transformer/pooler at low learning rate")
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    args = parser.parse_args()

    web_root, ml_root, bd_csv = map(lambda p: Path(p).expanduser().resolve(),
                                    [args.web_root, args.ml_root, args.bd_csv])
    artifact = web_root / "backend" / "artifacts" / "onehealthnet"
    model_dir, scaler_dir = artifact / "models", artifact / "scalers"
    feature_json, leak_json = model_dir / "kg_feature_order.json", artifact / "leakage_map.json"
    nhanes_csv = ml_root / "data" / "processed" / "labeled_master_all_cycles.csv"
    required_paths = [bd_csv, nhanes_csv, feature_json, leak_json]
    required_paths += [model_dir / MODEL_FILES[s] for s in SEEDS]
    required_paths += [scaler_dir / f"seed{s}_imputer.pkl" for s in SEEDS]
    required_paths += [scaler_dir / f"seed{s}_scaler.pkl" for s in SEEDS]
    missing = [str(p) for p in required_paths if not p.is_file()]
    if missing:
        raise SystemExit("Required files not found:\n" + "\n".join(missing))

    if args.device == "auto":
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    else:
        if args.device == "cuda" and not torch.cuda.is_available():
            raise SystemExit("CUDA requested but torch.cuda.is_available() is False.")
        device = torch.device(args.device)
    random.seed(42); np.random.seed(42); torch.manual_seed(42)
    if device.type == "cuda":
        torch.cuda.manual_seed_all(42)
    print(f"Device: {device}", flush=True)

    full_feature_order = json.loads(feature_json.read_text(encoding="utf-8"))
    if len(full_feature_order) != 104 or len(set(full_feature_order)) != 104:
        raise SystemExit(f"Expected 104 unique deployed features; received {len(full_feature_order)}")
    # Follow the deployed v3 order exactly; no independent sorting.
    features = [f for f in full_feature_order if f in BD_MAP]
    if set(features) != set(BD_MAP):
        raise SystemExit("Not all twelve mapped BDHS features exist in the deployed model feature order.")
    feature_idx = [full_feature_order.index(f) for f in features]
    print("Bangladesh model input features (deployed order):", features, flush=True)

    leakage_map = json.loads(leak_json.read_text(encoding="utf-8"))
    full_leak_mask = make_leak_mask(full_feature_order, leakage_map)

    print("Loading NHANES 2013-2018 master data...", flush=True)
    nh = pd.read_csv(nhanes_csv, low_memory=False)
    required_nh = set(features + ["label_hypertension", "LBXGLU", "DIQ010"])
    missing_nh = sorted(required_nh - set(nh.columns))
    if missing_nh:
        raise SystemExit("NHANES master missing columns: " + ", ".join(missing_nh))
    # The project's stated training cohort is NHANES 2013-2018 (SDDSRVYR 8,9,10).
    if "SDDSRVYR" in nh.columns:
        cycle = pd.to_numeric(nh["SDDSRVYR"], errors="coerce")
        cycle_values = sorted(cycle.dropna().unique().tolist())
        if set(cycle_values).issubset({8, 9, 10}):
            nh = nh.loc[cycle.isin([8, 9, 10])].copy()
        else:
            raise SystemExit(f"NHANES master has unexpected SDDSRVYR values {cycle_values}; check cohort provenance before training.")
    y_nh, mask_nh, nh = make_targets_nhanes(nh)
    nh_raw = nh.reindex(columns=features).apply(pd.to_numeric, errors="coerce").to_numpy(dtype=np.float32)
    nh_keep = mask_nh.sum(axis=1) > 0
    nh_raw, y_nh, mask_nh = nh_raw[nh_keep], y_nh[nh_keep], mask_nh[nh_keep]
    print(f"Adult NHANES rows with at least one common target: {len(nh_raw):,}", flush=True)
    if len(nh_raw) < 500:
        raise SystemExit("Too few compatible adult NHANES rows; do not proceed.")

    print("Loading local Bangladesh candidate file...", flush=True)
    bd = pd.read_csv(bd_csv, low_memory=False)
    required_bd = list(BD_MAP.values()) + ["psu", "stratum", "htn_v3_comparable_proxy", "diabetes_v3_comparable_proxy",
                                             "htn_bdhs_report_label", "diabetes_bdhs_report_label"]
    missing_bd = [c for c in required_bd if c not in bd.columns]
    if missing_bd:
        raise SystemExit("Bangladesh candidate file missing fields: " + ", ".join(missing_bd))

    bd_raw = np.column_stack([
        pd.to_numeric(bd[BD_MAP[f]], errors="coerce").to_numpy(dtype=np.float32)
        for f in features
    ]).astype(np.float32)
    # Safety/range checks protect against decimal scaling and coding mistakes.
    ranges = {"RIDAGEYR": (18, 110), "RIAGENDR": (1, 2), "BMXWT": (20, 250),
              "BMXHT": (100, 230), "BMXBMI": (10, 80), "DMDHHSIZ": (1, 50),
              "BPXSY1": (50, 300), "BPXSY2": (50, 300), "BPXSY3": (50, 300),
              "BPXDI1": (20, 200), "BPXDI2": (20, 200), "BPXDI3": (20, 200)}
    for j, f in enumerate(features):
        lo, hi = ranges[f]
        vals = bd_raw[:, j]
        valid = np.isfinite(vals)
        if valid.any() and ((vals[valid] < lo).any() or (vals[valid] > hi).any()):
            bad_min, bad_max = float(np.nanmin(vals)), float(np.nanmax(vals))
            raise SystemExit(f"Bangladesh {f} has values outside expected {lo}..{hi}: min={bad_min}, max={bad_max}. Check scaling before training.")
    bd_y = np.column_stack([
        pd.to_numeric(bd["diabetes_v3_comparable_proxy"], errors="coerce").to_numpy(dtype=np.float32),
        pd.to_numeric(bd["htn_v3_comparable_proxy"], errors="coerce").to_numpy(dtype=np.float32),
    ]).astype(np.float32)
    bd_mask = np.isfinite(bd_y).astype(np.float32)
    bd_y = np.nan_to_num(bd_y, nan=0.0)
    stratum_values = pd.to_numeric(bd["stratum"], errors="coerce")
    psu_values = pd.to_numeric(bd["psu"], errors="coerce")
    groups = (stratum_values.astype("Int64").astype(str) + "_" +
              psu_values.astype("Int64").astype(str)).to_numpy()
    valid_features = np.isfinite(bd_raw).sum(axis=1)
    keep_bd = np.isfinite(bd_raw[:, features.index("RIDAGEYR")]) & np.isfinite(bd_raw[:, features.index("RIAGENDR")]) & (valid_features >= 3)
    keep_bd &= stratum_values.notna().to_numpy() & psu_values.notna().to_numpy()
    bd = bd.loc[keep_bd].reset_index(drop=True)
    bd_raw, bd_y, bd_mask, groups = bd_raw[keep_bd], bd_y[keep_bd], bd_mask[keep_bd], groups[keep_bd]
    print(f"Bangladesh rows retained after predictor-quality checks: {len(bd):,}", flush=True)
    if len(bd) < 1000 or np.unique(groups).size < 10:
        raise SystemExit("Insufficient BDHS records/PSUs after quality checks.")
    bd_train_idx, bd_val_idx, bd_test_idx, split_seed = grouped_split(groups, bd_y, bd_mask)
    print(f"BDHS grouped split (stratum+PSU), seed={split_seed}: train={len(bd_train_idx):,}, validation={len(bd_val_idx):,}, test={len(bd_test_idx):,}", flush=True)
    for j, target in enumerate(TARGETS):
        known = bd_mask[:, j].astype(bool)
        print(f"BDHS {target}: known={int(known.sum()):,}; positives={int(bd_y[known, j].sum()):,}; retained prevalence={bd_y[known, j].mean():.1%}", flush=True)

    outdir = ml_root / "outputs" / "bangladesh" / "BDHS2022_12feature_transfer"
    outdir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    seed_base_probs, seed_ft_probs = [], []

    for seed in SEEDS:
        print(f"\n=== Seed {seed} ===", flush=True)
        torch.manual_seed(1000 + seed)
        imputer = joblib.load(scaler_dir / f"seed{seed}_imputer.pkl")
        scaler = joblib.load(scaler_dir / f"seed{seed}_scaler.pkl")
        if getattr(imputer, "n_features_in_", None) != 104 or getattr(scaler, "n_features_in_", None) != 104:
            raise SystemExit(f"Seed {seed}: original imputer/scaler must expect 104 features.")
        x_nh = subset_transform(nh_raw, imputer, scaler, feature_idx)
        x_bd = subset_transform(bd_raw, imputer, scaler, feature_idx)

        model = load_seed_subset_model(model_dir / MODEL_FILES[seed], full_leak_mask, feature_idx, device)
        base_prob = predict_two(model, x_bd[bd_test_idx], device)
        seed_base_probs.append(base_prob)

        # Freeze all components, then adapt only the two target disease queries/heads.
        for param in model.parameters():
            param.requires_grad_(False)
        model.disease_queries.requires_grad_(True)
        model.heads[0].requires_grad_(True)
        model.heads[1].requires_grad_(True)
        query_grad_mask = torch.zeros_like(model.disease_queries)
        query_grad_mask[:2, :] = 1.0
        model.disease_queries.register_hook(lambda grad, m=query_grad_mask: grad * m)
        target_params = [model.disease_queries]
        optimizer_groups = [{"params": target_params, "lr": args.lr_head, "weight_decay": 0.0}]
        optimizer_groups.append({"params": list(model.heads[0].parameters()) + list(model.heads[1].parameters()),
                                 "lr": args.lr_head, "weight_decay": 1e-4})
        if args.unfreeze_shared:
            for param in [model.tok_weight, model.tok_bias, model.mask_embed]:
                param.requires_grad_(True)
            for module in [model.encoder, model.norm, model.pool_attn]:
                for param in module.parameters():
                    param.requires_grad_(True)
            shared = [model.tok_weight, model.tok_bias, model.mask_embed]
            shared += list(model.encoder.parameters()) + list(model.norm.parameters()) + list(model.pool_attn.parameters())
            optimizer_groups.append({"params": shared, "lr": args.lr_shared, "weight_decay": 1e-4})
        optimizer = torch.optim.AdamW(optimizer_groups)

        bd_train_x = x_bd[bd_train_idx]
        bd_train_y = bd_y[bd_train_idx]
        bd_train_m = bd_mask[bd_train_idx]
        combined_x = np.concatenate([x_nh, bd_train_x]).astype(np.float32)
        combined_y = np.concatenate([y_nh, bd_train_y]).astype(np.float32)
        combined_m = np.concatenate([mask_nh, bd_train_m]).astype(np.float32)
        sample_weights = np.concatenate([
            np.full(len(x_nh), 0.5 / len(x_nh), dtype=np.float64),
            np.full(len(bd_train_x), 0.5 / len(bd_train_x), dtype=np.float64),
        ])
        draws = 2 * max(len(x_nh), len(bd_train_x))
        sampler = WeightedRandomSampler(torch.as_tensor(sample_weights), num_samples=draws, replacement=True)
        ds = TensorDataset(torch.from_numpy(combined_x), torch.from_numpy(combined_y), torch.from_numpy(combined_m))
        loader = DataLoader(ds, batch_size=args.batch_size, sampler=sampler, num_workers=0, pin_memory=(device.type == "cuda"))

        best_score = -np.inf
        best_state = copy.deepcopy(model.state_dict())
        stale = 0
        for epoch in range(1, args.epochs + 1):
            model.train(args.unfreeze_shared)
            epoch_loss = 0.0
            for xb, yb, mb in loader:
                xb = xb.to(device, non_blocking=True)
                yb = yb.to(device, non_blocking=True)
                mb = mb.to(device, non_blocking=True)
                optimizer.zero_grad(set_to_none=True)
                logits = model.forward_targets(xb)
                loss_mat = F.binary_cross_entropy_with_logits(logits, yb, reduction="none")
                loss = (loss_mat * mb).sum() / mb.sum().clamp(min=1.0)
                loss.backward()
                torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
                optimizer.step()
                epoch_loss += float(loss.detach().cpu())

            val_pred = predict_two(model, x_bd[bd_val_idx], device)
            val_scores = []
            for j in range(2):
                valid = bd_mask[bd_val_idx, j].astype(bool)
                val_scores.append(roc_auc_score(bd_y[bd_val_idx][valid, j], val_pred[valid, j]))
            score = float(np.mean(val_scores))
            print(f"seed={seed} epoch={epoch:02d} loss={epoch_loss/max(len(loader),1):.4f} val_AUROC_DM={val_scores[0]:.4f} HTN={val_scores[1]:.4f} mean={score:.4f}", flush=True)
            if score > best_score + 1e-4:
                best_score = score
                best_state = copy.deepcopy(model.state_dict())
                stale = 0
            else:
                stale += 1
                if stale >= args.patience:
                    print(f"Early stopping seed {seed} at epoch {epoch}", flush=True)
                    break

        model.load_state_dict(best_state, strict=True)
        tuned_prob = predict_two(model, x_bd[bd_test_idx], device)
        seed_ft_probs.append(tuned_prob)
        torch.save(model.state_dict(), outdir / f"onehealthnet_bdhs2022_12feature_seed{seed}.pt")
        print(f"Saved seed {seed}.", flush=True)

    base_ensemble = np.mean(np.stack(seed_base_probs, axis=0), axis=0)
    ft_ensemble = np.mean(np.stack(seed_ft_probs, axis=0), axis=0)
    test_y = bd_y[bd_test_idx]
    test_mask = bd_mask[bd_test_idx]
    report_cols = ["diabetes_bdhs_report_label", "htn_bdhs_report_label"]
    test_report = bd.iloc[bd_test_idx][report_cols].reset_index(drop=True)
    rows += metrics_for(test_y, base_ensemble, test_mask, "BDHS_PSU_heldout_test", "pretrained_v3_12feature_transfer", test_report)
    rows += metrics_for(test_y, ft_ensemble, test_mask, "BDHS_PSU_heldout_test", "bdhs2022_12feature_finetuned", test_report)
    metrics_path = outdir / "bdhs2022_12feature_transfer_metrics.csv"
    pd.DataFrame(rows).to_csv(metrics_path, index=False)

    manifest = {
        "model": "OneHealthNet v3 transferred to a 12-feature Bangladesh input model",
        "seed_checkpoints": MODEL_FILES,
        "features_in_exact_deployed_order": features,
        "feature_indices_in_original_104_order": feature_idx,
        "target_outputs_adapted": TARGETS,
        "training_sources": ["NHANES 2013-2018 adult subset", "BDHS 2022 adult selected BP/glucose subsample"],
        "source_mix": "50% NHANES / 50% BDHS by weighted sampling",
        "BDHS_split": "Grouped by sampling stratum + PSU; 20% test and 16% validation, both held out by group",
        "nhanes_diabetes_common_target": "Fasting glucose >=126 mg/dL OR DIQ010=1; pregnancy excluded; HbA1c excluded to match BDHS measurements",
        "bdhs_diabetes_common_target": "Fasting-confirmed glucose >=7 mmol/L OR prior high-glucose/diabetes diagnosis",
        "nhanes_hypertension_target": "Existing label_hypertension from project master dataset",
        "bdhs_hypertension_common_target": "Average available second/third BP (fallback first) >=130/80 OR prior hypertension diagnosis",
        "preprocessing": "Selected columns of original seed-specific 104-feature NHANES median imputers and StandardScalers; no newly fitted BDHS scaler",
        "fine_tuning": "Disease queries + diabetes/hypertension heads; shared encoder/tokenizer frozen unless --unfreeze-shared is supplied",
        "limitations": [
            "Twelve predictors are used: age, sex, measured weight, measured height, BMI, household size, and three systolic/diastolic BP readings. BP readings are masked from the hypertension head by the pretrained leakage mask; they remain available to the diabetes head.",
            "This is a 12-input transfer experiment, not a complete 104-input deployment model.",
            "Only diabetes and hypertension outputs are adapted and evaluated. The remaining five disease outputs are not validated for this reduced input.",
            "A small set of inputs may not support clinically useful discrimination; compare baseline and fine-tuned results and do not assume improvement.",
            "No survey weights are applied to predictive fitting. Household hv005 is not treated as a verified biomarker-subsample weight.",
            "Do not use these outputs for clinical decisions or commercial deployment without provider permissions and independent Bangladesh clinical validation."
        ]
    }
    (outdir / "bdhs2022_12feature_transfer_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (outdir / "bdhs2022_12feature_order.json").write_text(json.dumps(features, indent=2), encoding="utf-8")
    print("\n=== Held-out Bangladesh test metrics ===")
    print(pd.DataFrame(rows).to_string(index=False))
    print(f"\nMetrics: {metrics_path}")
    print(f"Checkpoints: {outdir}")
    print("Original deployed v3 files were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
