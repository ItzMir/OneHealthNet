#!/usr/bin/env python3
"""
Phase 3 — Train R-GCN or HGT on the OneHealth KG.

Smoke test:
    python src/graph/train_phase3.py --model rgcn --smoke
Full training:
    python src/graph/train_phase3.py --model hgt
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from sklearn.metrics import roc_auc_score, average_precision_score

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

P2 = ROOT / "data" / "graph" / "phase2"
P2E = ROOT / "data" / "graph" / "phase2_external"
SCHEMA = P2 / "schema"

NODE_COUNTS = {"feature": 104, "concept": 98, "process": 30, "disease": 7}


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def load_tensors(base: Path):
    return {
        "X": torch.from_numpy(np.load(base / "feature_values.npy")).float(),
        "M": torch.from_numpy(np.load(base / "feature_missing.npy")).bool(),
        "y": torch.from_numpy(np.load(base / "labels.npy")).float(),
        "yp": torch.from_numpy(np.load(base / "labels_present.npy")).bool(),
    }


def load_schema_tensors():
    out = {}
    for f in SCHEMA.glob("edge_index_*.npy"):
        stem = f.stem.replace("edge_index_", "")
        parts = stem.split("__")
        if len(parts) != 3:
            continue
        src, rel, dst = parts
        out[(src, rel, dst)] = torch.from_numpy(np.load(f)).long()
    return out


def load_phase2():
    split = load_json(P2 / "split_index.json")
    disease_order = load_json(SCHEMA / "disease_order.json")
    mask_plan_by_d = load_json(SCHEMA / "mask_plan.json")
    disease_order_ids = [d["disease_id"] for d in disease_order]
    return {
        "train": load_tensors(P2),
        "external": load_tensors(P2E),
        "train_indices": split["train_indices"],
        "val_indices": split["val_indices"],
        "disease_order_ids": disease_order_ids,
        "mask_plan_by_d": mask_plan_by_d,
        "schema_tensors": load_schema_tensors(),
    }


def build_view_batch(X: torch.Tensor, M: torch.Tensor, mask_idx: list,
                     schema_tensors: dict, device: torch.device):
    """Returns x_feature [B*104, 3] and edge_index_dict (batched)."""
    B = X.size(0)
    feat = X.clone()
    miss = M.float().clone()
    masked = torch.zeros_like(feat)
    if mask_idx:
        idx = torch.tensor(mask_idx, dtype=torch.long, device=feat.device)
        feat[:, idx] = 0.0
        miss[:, idx] = 1.0
        masked[:, idx] = 1.0
    x_feature = torch.stack([feat, miss, masked], dim=-1).reshape(B * 104, 3)

    edge_index_dict = {}
    for (st, rel, dt), ei in schema_tensors.items():
        n_src = NODE_COUNTS[st]
        n_dst = NODE_COUNTS[dt]
        offsets_src = (torch.arange(B, device=device) * n_src).unsqueeze(1)
        offsets_dst = (torch.arange(B, device=device) * n_dst).unsqueeze(1)
        src = ei[0].unsqueeze(0) + offsets_src
        dst = ei[1].unsqueeze(0) + offsets_dst
        edge_index_dict[(st, rel, dt)] = torch.stack(
            [src.reshape(-1), dst.reshape(-1)]
        )
    return x_feature.to(device), edge_index_dict


def forward_all_diseases(model, X, M, mask_plan_by_d, disease_order_ids,
                         schema_tensors, device):
    """Run one forward per disease (mask applied) and keep only that disease's
    output column. Returns [B, 7] logits."""
    B = X.size(0)
    out = torch.zeros(B, len(disease_order_ids), device=device)
    for d_idx, d_id in enumerate(disease_order_ids):
        mask_idx = mask_plan_by_d.get(d_id, [])
        x_feature, edge_index_dict = build_view_batch(
            X, M, mask_idx, schema_tensors, device
        )
        logits_7 = model(x_feature, edge_index_dict, B)  # [B, 7]
        out[:, d_idx] = logits_7[:, d_idx]
    return out


def compute_pos_weights(y: torch.Tensor, yp: torch.Tensor) -> torch.Tensor:
    weights = []
    for d_idx in range(7):
        mask = yp[:, d_idx]
        if mask.sum() == 0:
            weights.append(1.0)
            continue
        y_d = y[mask, d_idx]
        pos = float((y_d == 1).sum())
        neg = float((y_d == 0).sum())
        weights.append(neg / max(pos, 1.0))
    return torch.tensor(weights, dtype=torch.float32)


def compute_loss(logits, y, yp, pos_weights):
    device = logits.device
    total = torch.tensor(0.0, device=device)
    n_tasks = 0
    for d_idx in range(7):
        mask = yp[:, d_idx]
        if mask.sum() == 0:
            continue
        logit_d = logits[mask, d_idx]
        y_d = y[mask, d_idx]
        pw = pos_weights[d_idx].to(device)
        loss_d = F.binary_cross_entropy_with_logits(logit_d, y_d, pos_weight=pw)
        total = total + loss_d
        n_tasks += 1
    return total / max(n_tasks, 1)


class EMA:
    def __init__(self, model, decay=0.995):
        self.decay = decay
        self.shadow = {n: p.detach().clone()
                       for n, p in model.named_parameters() if p.requires_grad}

    def update(self, model):
        with torch.no_grad():
            for n, p in model.named_parameters():
                if p.requires_grad and n in self.shadow:
                    self.shadow[n].mul_(self.decay).add_(p, alpha=1 - self.decay)

    def apply_to(self, model):
        with torch.no_grad():
            for n, p in model.named_parameters():
                if n in self.shadow:
                    p.data.copy_(self.shadow[n])


@torch.no_grad()
def evaluate(model, X, M, y, yp, idxs, mask_plan_by_d, disease_order_ids,
             schema_tensors, device, batch_size):
    model.eval()
    all_logits = []
    for i in range(0, len(idxs), batch_size):
        batch = idxs[i:i + batch_size]
        Xb = X[batch].to(device)
        Mb = M[batch].to(device)
        logits = forward_all_diseases(model, Xb, Mb, mask_plan_by_d,
                                      disease_order_ids, schema_tensors, device)
        all_logits.append(logits.cpu())
    all_logits = torch.cat(all_logits, dim=0)

    y_sel = y[idxs]
    yp_sel = yp[idxs]
    metrics = {}
    for d_idx, d_id in enumerate(disease_order_ids):
        mask = yp_sel[:, d_idx]
        if mask.sum() < 2 or (y_sel[mask, d_idx] == 1).sum() == 0 \
           or (y_sel[mask, d_idx] == 0).sum() == 0:
            metrics[d_id] = {"auroc": float("nan"), "auprc": float("nan"),
                             "n": int(mask.sum())}
            continue
        y_d = y_sel[mask, d_idx].numpy()
        p_d = torch.sigmoid(all_logits[mask, d_idx]).numpy()
        metrics[d_id] = {
            "auroc": float(roc_auc_score(y_d, p_d)),
            "auprc": float(average_precision_score(y_d, p_d)),
            "n": int(mask.sum()),
        }
    aurocs = [m["auroc"] for m in metrics.values() if not np.isnan(m["auroc"])]
    metrics["_mean_auroc"] = float(np.mean(aurocs)) if aurocs else float("nan")
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=["rgcn", "hgt"], default="rgcn")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--patience", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    if args.smoke:
        args.epochs = args.epochs or 2
        args.batch_size = args.batch_size or 16
        max_train = 1000
        max_val = 200
    else:
        args.epochs = args.epochs or 100
        args.batch_size = args.batch_size or 64
        max_train = None
        max_val = None

    out_dir = Path(args.out_dir) if args.out_dir else (
        ROOT / "data" / "graph" / "phase3_runs" /
        f"{args.model}_{'smoke' if args.smoke else 'full'}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Device: {device}")
    print(f"Model:  {args.model}")
    print(f"Mode:   {'SMOKE' if args.smoke else 'FULL'}")
    print(f"Epochs: {args.epochs}, batch size: {args.batch_size}")
    print(f"Out:    {out_dir.relative_to(ROOT)}")

    print("\nLoading Phase 2 artifacts ...")
    artifacts = load_phase2()
    tr = artifacts["train"]
    ex = artifacts["external"]
    train_idx = artifacts["train_indices"]
    val_idx = artifacts["val_indices"]
    disease_order_ids = artifacts["disease_order_ids"]
    mask_plan = artifacts["mask_plan_by_d"]
    schema_tensors = artifacts["schema_tensors"]

    if max_train:
        train_idx = train_idx[:max_train]
    if max_val:
        val_idx = val_idx[:max_val]
    print(f"  train samples: {len(train_idx)}")
    print(f"  val samples:   {len(val_idx)}")
    print(f"  external:      {len(ex['X'])}")
    print(f"  diseases (label order): {disease_order_ids}")

    if args.model == "rgcn":
        from src.graph.models import OneHealthRGCN
        model = OneHealthRGCN(schema_tensors, disease_order_ids,
                              feature_dim=3, hidden=128, num_layers=3,
                              dropout=0.2)
    else:
        from src.graph.models import OneHealthHGT
        model = OneHealthHGT(schema_tensors, disease_order_ids,
                             feature_dim=3, hidden=128, num_layers=3,
                             heads=4, dropout=0.2)
    model = model.to(device)
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"  model params: {n_params:,}")

    pos_weights = compute_pos_weights(tr["y"], tr["yp"])
    print(f"  pos_weights: {[round(float(w), 2) for w in pos_weights]}")

    optimizer = torch.optim.AdamW(model.parameters(),
                                  lr=args.lr, weight_decay=args.weight_decay)
    ema = EMA(model, decay=0.995)

    best_val = -1.0
    best_epoch = -1
    patience_counter = 0
    history = []

    print("\nTraining...")
    for epoch in range(args.epochs):
        model.train()
        t0 = time.time()
        perm = np.random.permutation(train_idx)
        total_loss = 0.0
        n_seen = 0
        for i in range(0, len(perm), args.batch_size):
            batch = perm[i:i + args.batch_size]
            Xb = tr["X"][batch].to(device)
            Mb = tr["M"][batch].to(device)
            yb = tr["y"][batch].to(device)
            ypb = tr["yp"][batch].to(device)

            logits = forward_all_diseases(
                model, Xb, Mb, mask_plan, disease_order_ids,
                schema_tensors, device
            )
            loss = compute_loss(logits, yb, ypb, pos_weights)

            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            ema.update(model)

            total_loss += loss.item() * len(batch)
            n_seen += len(batch)

        train_loss = total_loss / max(n_seen, 1)
        train_time = time.time() - t0

        val_metrics_raw = evaluate(
            model, tr["X"], tr["M"], tr["y"], tr["yp"],
            val_idx, mask_plan, disease_order_ids,
            schema_tensors, device, args.batch_size
        )

        ema_backup = {n: p.detach().clone() for n, p in model.named_parameters()}
        ema.apply_to(model)
        val_metrics_ema = evaluate(
            model, tr["X"], tr["M"], tr["y"], tr["yp"],
            val_idx, mask_plan, disease_order_ids,
            schema_tensors, device, args.batch_size
        )
        with torch.no_grad():
            for n, p in model.named_parameters():
                p.data.copy_(ema_backup[n])

        raw_mean = val_metrics_raw["_mean_auroc"]
        ema_mean = val_metrics_ema["_mean_auroc"]

        if ema_mean >= raw_mean:
            val_mean = ema_mean
            best_source = "ema"
            best_metrics = val_metrics_ema
        else:
            val_mean = raw_mean
            best_source = "raw"
            best_metrics = val_metrics_raw

        improved = val_mean > best_val + 1e-4
        if improved:
            best_val = val_mean
            best_epoch = epoch
            patience_counter = 0
            torch.save({
                "model_state": model.state_dict(),
                "ema_state": ema.shadow,
                "best_source": best_source,
                "epoch": epoch,
                "val_metrics": best_metrics,
                "pos_weights": pos_weights,
                "disease_order_ids": disease_order_ids,
                "args": vars(args),
            }, out_dir / "best_model.pt")
        else:
            patience_counter += 1

        history.append({
            "epoch": epoch,
            "train_loss": round(train_loss, 4),
            "val_mean_auroc_raw": round(raw_mean, 4) if not np.isnan(raw_mean) else None,
            "val_mean_auroc_ema": round(ema_mean, 4) if not np.isnan(ema_mean) else None,
            "val_mean_auroc_best": round(val_mean, 4) if not np.isnan(val_mean) else None,
            "time_sec": round(train_time, 1),
        })
        print(f"  epoch {epoch:3d}  loss={train_loss:.4f}  "
              f"val_raw={raw_mean:.4f}  val_ema={ema_mean:.4f}  "
              f"[{train_time:.1f}s]  {'*' if improved else ''}")

        if patience_counter >= args.patience:
            print(f"  early stopping at epoch {epoch} (best = {best_epoch})")
            break

    with open(out_dir / "training_history.json", "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    print(f"\nLoading best model from epoch {best_epoch} ({best_source} weights)...")
    ckpt = torch.load(out_dir / "best_model.pt", map_location=device, weights_only=False)
    model.load_state_dict(ckpt["model_state"])
    if ckpt["best_source"] == "ema":
        with torch.no_grad():
            for n, p in model.named_parameters():
                if n in ckpt["ema_state"]:
                    p.data.copy_(ckpt["ema_state"][n])

    print("\nExternal evaluation ...")
    ext_metrics = evaluate(
        model, ex["X"], ex["M"], ex["y"], ex["yp"],
        list(range(len(ex["X"]))), mask_plan, disease_order_ids,
        schema_tensors, device, args.batch_size
    )
    print(f"  external mean AUROC: {ext_metrics['_mean_auroc']:.4f}")
    for d_id in disease_order_ids:
        m = ext_metrics[d_id]
        print(f"    {d_id:24s}  AUROC={m['auroc']:.4f}  "
              f"AUPRC={m['auprc']:.4f}  n={m['n']}")

    with open(out_dir / "final_metrics.json", "w", encoding="utf-8") as f:
        json.dump({
            "model": args.model,
            "mode": "smoke" if args.smoke else "full",
            "best_epoch": best_epoch,
            "best_val_mean_auroc": best_val,
            "best_source": best_source,
            "val_metrics": ckpt["val_metrics"],
            "external_metrics": ext_metrics,
            "pos_weights": [float(w) for w in pos_weights],
            "disease_order_ids": disease_order_ids,
            "hyperparameters": {
                "lr": args.lr, "weight_decay": args.weight_decay,
                "batch_size": args.batch_size, "epochs": args.epochs,
                "seed": args.seed, "patience": args.patience,
            },
        }, f, indent=2)

    print(f"\nArtifacts written to {out_dir.relative_to(ROOT)}")
    print(f"  best_model.pt")
    print(f"  training_history.json")
    print(f"  final_metrics.json")
    print("\nPhase 3 training complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())