"""
Generic training loop for BOTH the GNN and the tabular model (PyTorch), so that the two are trained by
literally the same code: same optimiser, warm-up+cosine schedule, EMA, per-disease masked BCE, early stopping
on validation mean AUROC (best of raw/EMA weights each epoch).

forward_fn(model, Xb, Mb) must return logits of shape [B, 7] (B rows, device tensors).
data: torch tensors X, M, y (NaN where unlabelled), yp (bool) for ALL rows + numpy train_idx, val_idx, disease_ids.
"""
import contextlib
import copy
import math
import time

import numpy as np
import torch
import torch.nn.functional as F

from train_utils import lr_factor, pos_weights, metrics_from_probs


class EMA:
    def __init__(self, model, decay):
        self.decay = decay
        self.shadow = {n: p.detach().clone() for n, p in model.named_parameters()}

    @torch.no_grad()
    def update(self, model):
        for n, p in model.named_parameters():
            self.shadow[n].mul_(self.decay).add_(p.detach(), alpha=1 - self.decay)

    @contextlib.contextmanager
    def applied(self, model):
        backup = {n: p.detach().clone() for n, p in model.named_parameters()}
        with torch.no_grad():
            for n, p in model.named_parameters():
                p.copy_(self.shadow[n])
        try:
            yield
        finally:
            with torch.no_grad():
                for n, p in model.named_parameters():
                    p.copy_(backup[n])


def masked_bce(logits, y, yp, pos_w, eps):
    """Per-disease mean BCE over LABELLED rows (pos_weight, label smoothing eps), averaged over diseases."""
    tgt = y * (1 - eps) + 0.5 * eps
    l = F.binary_cross_entropy_with_logits(logits, tgt, pos_weight=pos_w, reduction="none")
    ypf = yp.float()
    per = (l * ypf).sum(0) / ypf.sum(0).clamp(min=1)
    has = (ypf.sum(0) > 0).float()
    return (per * has).sum() / has.sum().clamp(min=1)


@torch.no_grad()
def predict(model, forward_fn, X, M, idx, batch_size, device):
    model.eval()
    out = []
    for i in range(0, len(idx), batch_size):
        b = torch.as_tensor(np.asarray(idx[i:i + batch_size]), dtype=torch.long)
        out.append(torch.sigmoid(forward_fn(model, X[b].to(device), M[b].to(device))).cpu())
    return torch.cat(out).numpy()


def fit(model, forward_fn, data, cfg, device, log=print):
    X, M, yp = data["X"], data["M"], data["yp"]
    y_np, yp_np = data["y"].numpy(), yp.numpy()
    y = torch.nan_to_num(data["y"], nan=0.0)
    tr, va = np.asarray(data["train_idx"]), np.asarray(data["val_idx"])
    pw = torch.as_tensor(pos_weights(y_np[tr], yp_np[tr])).to(device)
    log(f"  pos_weights: {[round(float(w), 2) for w in pw.cpu()]}")

    bs = cfg["batch_size"]
    opt = torch.optim.AdamW(model.parameters(), lr=cfg["lr"], weight_decay=cfg["weight_decay"])
    spe = math.ceil(len(tr) / bs)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: lr_factor(s, spe, cfg["warmup"], cfg["epochs"]))
    ema = EMA(model, cfg["ema_decay"])
    rng = np.random.default_rng(cfg["seed"])
    best, best_epoch, best_state, bad, hist = -1.0, -1, None, 0, []

    for epoch in range(cfg["epochs"]):
        model.train()
        t0, tot, n = time.time(), 0.0, 0
        perm = rng.permutation(tr)
        for i in range(0, len(perm), bs):
            b = torch.as_tensor(perm[i:i + bs], dtype=torch.long)
            logits = forward_fn(model, X[b].to(device), M[b].to(device))
            loss = masked_bce(logits, y[b].to(device), yp[b].to(device), pw, cfg["label_smoothing"])
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            ema.update(model)
            tot += loss.item() * len(b)
            n += len(b)

        raw = metrics_from_probs(y_np[va], yp_np[va], predict(model, forward_fn, X, M, va, bs, device),
                                 data["disease_ids"])["_mean_auroc"]
        with ema.applied(model):
            emam = metrics_from_probs(y_np[va], yp_np[va], predict(model, forward_fn, X, M, va, bs, device),
                                      data["disease_ids"])["_mean_auroc"]
        use_ema = emam >= raw
        cur = emam if use_ema else raw
        improved = cur > best + 1e-4
        if improved:
            best, best_epoch, bad = cur, epoch, 0
            if use_ema:
                with ema.applied(model):
                    best_state = copy.deepcopy(model.state_dict())
            else:
                best_state = copy.deepcopy(model.state_dict())
        else:
            bad += 1
        hist.append({"epoch": epoch, "loss": round(tot / max(n, 1), 4), "val_raw": round(raw, 4),
                     "val_ema": round(emam, 4), "sec": round(time.time() - t0, 1)})
        log(f"  epoch {epoch:3d} loss={tot / max(n, 1):.4f} val_raw={raw:.4f} val_ema={emam:.4f} "
            f"[{time.time() - t0:.1f}s] {'*' if improved else ''}")
        if bad >= cfg["patience"]:
            log(f"  early stop at epoch {epoch} (best {best_epoch})")
            break

    if best_state is None:                       # only if every validation score was NaN (tiny smoke runs)
        best_state = copy.deepcopy(model.state_dict())
    model.load_state_dict(best_state)
    return {"best_epoch": best_epoch, "best_val_mean_auroc": best, "history": hist}
