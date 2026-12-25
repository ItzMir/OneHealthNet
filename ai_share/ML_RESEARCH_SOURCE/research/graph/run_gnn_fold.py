#!/usr/bin/env python3
"""
One GNN run = one (model, graph-variant, mask policy, fold, seed). Writes result.json + preds.npz.

Place the whole `research/` folder at the project root (next to src/ and data/). Examples:
  # CPU smoke test (a few minutes):
  python research/graph/run_gnn_fold.py --model rgcn --fold 6 --seed 1 --smoke --mask-plan research/policy/mask_plan_strict.json --out runs/smoke_gnn
  # real run (Kaggle GPU):
  python research/graph/run_gnn_fold.py --model rgcn --fold 4 --seed 1 --mask-plan research/policy/mask_plan_strict.json --graph real --out runs/gnn_real_strict_f4_s1
  # shuffled-knowledge control:
  ... --graph shuffled
  # final model on all cycles + external cohort (use ONCE per final configuration):
  ... --fold final --eval-external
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
from schema_guard import ordered_names, schema_hash
from graph_controls import degree_preserving_shuffle, random_graph
from src.graph.train_phase3 import load_schema_tensors, forward_all_diseases, NODE_COUNTS

P2 = ROOT / "data" / "graph" / "phase2"
P2E = ROOT / "data" / "graph" / "phase2_external"
KNOWLEDGE_RELS = {("concept", "measures", "process"), ("process", "contributes_to", "disease"),
                  ("concept", "associated_with", "disease"), ("concept", "risk_factor_for", "disease")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=["rgcn", "hgt"], required=True)
    ap.add_argument("--fold", required=True, help="3,4,5,6 (temporal CV) or 'final'")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mask-plan", required=True, help="research/policy/mask_plan_<variant>.json")
    ap.add_argument("--graph", choices=["real", "shuffled", "random"], default="real")
    ap.add_argument("--shuffle-set", choices=["knowledge", "all"], default="knowledge")
    ap.add_argument("--eval-external", action="store_true", help="only allowed with --fold final")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--patience", type=int, default=10)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--weight-decay", type=float, default=1e-4)
    ap.add_argument("--label-smoothing", type=float, default=0.02)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    fold = a.fold if a.fold == "final" else int(a.fold)
    if a.eval_external and fold != "final":
        sys.exit("--eval-external is only allowed with --fold final (the 2021-23 cohort is not for model selection)")

    torch.manual_seed(a.seed); np.random.seed(a.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    d = load_fold(str(P2), fold)
    ni = json.load(open(P2 / "schema" / "node_index.json"))
    h = schema_hash(ordered_names(ni["feature"]), ordered_names(ni["disease"]))
    plan = json.load(open(a.mask_plan))
    meta_p = Path(a.mask_plan).with_name(Path(a.mask_plan).name.replace("mask_plan_", "policy_").replace(".json", ".meta.json"))
    if meta_p.exists():
        assert json.load(open(meta_p))["schema_hash"] == h, "mask plan was built for a different node ordering"
    assert set(plan) == set(d["disease_ids"]), "mask plan diseases != schema diseases"

    schema = load_schema_tensors()                       # {(src, rel, dst): LongTensor [2, E]} on CPU
    if a.graph != "real":
        new = {}
        for k, ei in schema.items():
            if a.graph == "shuffled" and (a.shuffle_set == "all" or k in KNOWLEDGE_RELS):
                new[k] = torch.from_numpy(degree_preserving_shuffle(ei.numpy(), seed=a.seed * 1000 + len(new), allow_self_loops=True)).long()
            elif a.graph == "random" and (a.shuffle_set == "all" or k in KNOWLEDGE_RELS):
                new[k] = torch.from_numpy(random_graph(ei.numpy(), NODE_COUNTS[k[0]], NODE_COUNTS[k[2]],
                                                       seed=a.seed * 1000 + len(new))).long()
            else:
                new[k] = ei
        schema = new
    schema_dev = {k: v.to(device) for k, v in schema.items()}   # build_view_batch mixes these with device offsets

    if a.model == "rgcn":
        from src.graph.models import OneHealthRGCN
        model = OneHealthRGCN(schema, d["disease_ids"], feature_dim=3, hidden=128, num_layers=3, dropout=0.2)
    else:
        from src.graph.models import OneHealthHGT
        model = OneHealthHGT(schema, d["disease_ids"], feature_dim=3, hidden=128, num_layers=3, heads=4, dropout=0.2)
    model = model.to(device)
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)

    def forward_fn(m, Xb, Mb):
        return forward_all_diseases(m, Xb, Mb, plan, d["disease_ids"], schema_dev, device)

    tens = {"X": torch.from_numpy(d["X"]), "M": torch.from_numpy(d["M"]),
            "y": torch.from_numpy(d["y"]), "yp": torch.from_numpy(d["yp"]),
            "train_idx": d["train_idx"], "val_idx": d["val_idx"], "disease_ids": d["disease_ids"]}
    cfg = dict(epochs=a.epochs, warmup=a.warmup, patience=a.patience, batch_size=a.batch_size, lr=a.lr,
               weight_decay=a.weight_decay, label_smoothing=a.label_smoothing, ema_decay=0.995, seed=a.seed)
    if a.smoke:
        tens["train_idx"], tens["val_idx"] = d["train_idx"][:400], d["val_idx"][:100]
        cfg.update(epochs=1, warmup=1, batch_size=16)
    print(f"{a.model} graph={a.graph} fold={fold} seed={a.seed} params={n_params:,} device={device} schema={h}")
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
    json.dump({"model": a.model, "graph": a.graph if a.graph == "real" else f"{a.graph}-{a.shuffle_set}",
               "policy": Path(a.mask_plan).stem.replace("mask_plan_", ""), "fold": str(fold), "seed": a.seed,
               "eval_set": eval_set, "metrics": metrics, "n_params": n_params, "schema_hash": h,
               "unavailable_features": d["unavailable"], "config": cfg,
               "best_epoch": info["best_epoch"], "best_val_mean_auroc": info["best_val_mean_auroc"],
               "history": info["history"], "seconds": round(time.time() - t0, 1), "smoke": a.smoke},
              open(out / "result.json", "w"), indent=1)
    print("wrote", out / "result.json")


if __name__ == "__main__":
    main()
