"""Numpy-only helpers shared by the GNN and tabular runners (so they can be unit-tested without PyTorch)."""
import math
import numpy as np
from sklearn.metrics import roc_auc_score, average_precision_score


def lr_factor(step, steps_per_epoch, warmup_epochs, total_epochs):
    """Linear warm-up then cosine decay, as a multiplier on the base LR (step = optimiser step)."""
    ep = step / steps_per_epoch
    if ep < warmup_epochs:
        return ep / max(warmup_epochs, 1e-9)
    prog = (ep - warmup_epochs) / max(total_epochs - warmup_epochs, 1)
    return 0.5 * (1 + math.cos(math.pi * min(prog, 1.0)))


def pos_weights(y, yp):
    """Per-disease negatives/positives on labelled TRAIN rows."""
    w = []
    for d in range(y.shape[1]):
        m = yp[:, d]
        pos = float((y[m, d] == 1).sum()); neg = float((y[m, d] == 0).sum())
        w.append(neg / max(pos, 1.0))
    return np.array(w, dtype=np.float32)


def metrics_from_probs(y, yp, probs, disease_ids):
    out, aucs, aps = {}, [], []
    for d, name in enumerate(disease_ids):
        m = yp[:, d]
        yy = y[m, d]
        if m.sum() < 2 or len(np.unique(yy)) < 2:
            out[name] = {"auroc": float("nan"), "auprc": float("nan"), "n": int(m.sum()), "prevalence": float("nan")}
            continue
        auc = float(roc_auc_score(yy, probs[m, d])); ap = float(average_precision_score(yy, probs[m, d]))
        out[name] = {"auroc": auc, "auprc": ap, "n": int(m.sum()), "prevalence": float(yy.mean())}
        aucs.append(auc); aps.append(ap)
    out["_mean_auroc"] = float(np.mean(aucs)) if aucs else float("nan")
    out["_mean_auprc"] = float(np.mean(aps)) if aps else float("nan")
    return out
