#!/usr/bin/env python3
"""
One tabular OneHealth-Net run (same folds, preprocessing, mask policy and training loop as run_gnn_fold.py).
Matched recipe vs the deployed v3: no auxiliary MetS-count head (the GNN has none), per-disease-mean BCE.
Examples:
  python research/tabular/run_tabular_fold.py --fold 6 --seed 1 --policy research/policy/policy_strict.json --smoke --out runs/smoke_tab
  python research/tabular/run_tabular_fold.py --fold 4 --seed 1 --policy research/policy/policy_strict.json --out runs/tab_strict_f4_s1
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "research" / "tools", ROOT / "research" / "common"):
    sys.path.insert(0, str(p))

import numpy as np
import torch

from fold_data import load_fold, load_external
from fit import fit, predict
from train_utils import metrics_from_probs
from src.models.deep_learning.onehealth_net import OneHealthNet

P2 = ROOT / "data" / "graph" / "phase2"
P2E = ROOT / "data" / "graph" / "phase2_external"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fold", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--policy", required=True, help="research/policy/policy_<variant>.json (feature NAMES per disease)")
    ap.add_argument("--no-mask", action="store_true", help="ablation: disable the leakage mask entirely")
    ap.add_argument("--eval-external", action="store_true")
    ap.add_argument("--epochs", type=int, default=200)
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--patience", type=int, default=40)
    ap.add_argument("--batch-size", type=int, default=256)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--weight-decay", type=float, default=1e-4)
    ap.add_argument("--label-smoothing", type=float, default=0.02)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    fold = a.fold if a.fold == "final" else int(a.fold)
    if a.eval_external and fold != "final":
        sys.exit("--eval-external is only allowed with --fold final")

    torch.manual_seed(a.seed); np.random.seed(a.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    d = load_fold(str(P2), fold)
    pol = json.load(open(a.policy))
    assert set(pol) == set(d["disease_ids"])
    fidx = {f: i for i, f in enumerate(d["feature_names"])}
    leak = np.zeros((len(d["disease_ids"]), len(d["feature_names"])), dtype=bool)
    if not a.no_mask:
        for di, dz in enumerate(d["disease_ids"]):
            for f in pol[dz]:
                leak[di, fidx[f]] = True
    print("masked per disease:", dict(zip(d["disease_ids"], leak.sum(1).tolist())))

    model = OneHealthNet(len(d["feature_names"]), len(d["disease_ids"]), leak).to(device)
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)

    def forward_fn(m, Xb, Mb):          # tabular model ignores the missing-flag matrix (median-imputed input)
        return m(Xb)[0]

    tens = {"X": torch.from_numpy(d["X"]), "M": torch.from_numpy(d["M"]), "y": torch.from_numpy(d["y"]),
            "yp": torch.from_numpy(d["yp"]), "train_idx": d["train_idx"], "val_idx": d["val_idx"],
            "disease_ids": d["disease_ids"]}
    cfg = dict(epochs=a.epochs, warmup=a.warmup, patience=a.patience, batch_size=a.batch_size, lr=a.lr,
               weight_decay=a.weight_decay, label_smoothing=a.label_smoothing, ema_decay=0.995, seed=a.seed)
    if a.smoke:
        tens["train_idx"], tens["val_idx"] = d["train_idx"][:400], d["val_idx"][:100]
        cfg.update(epochs=1, warmup=1, batch_size=32)
    print(f"tabular fold={fold} seed={a.seed} params={n_params:,} device={device}")
    print(f"train={len(tens['train_idx'])} val={len(tens['val_idx'])} test={len(d['test_idx'])} unavailable={d['unavailable']}")

    t0 = time.time()
    info = fit(model, forward_fn, tens, cfg, device)

    if fold == "final":
        if not a.eval_external:
            sys.exit("fold=final trains on all cycles; pass --eval-external to evaluate on 2021-23 (use once).")
        ex = load_external(str(P2E), str(P2), d["prep"])
        idx = np.arange(len(ex["X"]))
        probs = predict(model, forward_fn, torch.from_numpy(ex["X"]), torch.from_numpy(ex["M"]), idx, a.batch_size, device)
        y_eval, yp_eval, eval_set = ex["y"], ex["yp"], "external_2021_2023"
    else:
        idx = d["test_idx"][:200] if a.smoke else d["test_idx"]
        probs = predict(model, forward_fn, tens["X"], tens["M"], idx, a.batch_size, device)
        y_eval, yp_eval, eval_set = d["y"][idx], d["yp"][idx], f"test_cycle_{fold}"
    metrics = metrics_from_probs(y_eval, yp_eval, probs, d["disease_ids"])
    print(f"{eval_set}: mean AUROC {metrics['_mean_auroc']:.4f}  mean AUPRC {metrics['_mean_auprc']:.4f}")
    for k in d["disease_ids"]:
        print(f"   {k:24s} AUROC={metrics[k]['auroc']:.4f} n={metrics[k]['n']}")

    np.savez_compressed(out / "preds.npz", idx=idx, probs=probs, y=y_eval, yp=yp_eval)
    json.dump({"model": "tabular", "graph": "na", "policy": ("nomask" if a.no_mask else Path(a.policy).stem.replace("policy_", "")),
               "fold": str(fold), "seed": a.seed, "eval_set": eval_set, "metrics": metrics, "n_params": n_params,
               "unavailable_features": d["unavailable"], "config": cfg, "best_epoch": info["best_epoch"],
               "best_val_mean_auroc": info["best_val_mean_auroc"], "history": info["history"],
               "seconds": round(time.time() - t0, 1), "smoke": a.smoke}, open(out / "result.json", "w"), indent=1)
    print("wrote", out / "result.json")


if __name__ == "__main__":
    main()
