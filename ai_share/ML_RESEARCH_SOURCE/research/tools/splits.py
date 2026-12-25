"""
Forward-chaining (temporal) splits + train-only preprocessing for OneHealth-ML.

Why: the original 80/20 random split pooled all cycles and reused the same rows for
early stopping AND reporting. Here every fold tests on a cycle that is strictly
LATER than every training row, and early stopping uses a separate validation slice
drawn only from the training cycles.

cycle codes in labeled_master_all_cycles.csv: 0=2005-06 ... 6=2017-18.
Default test cycles 3..6 -> train sizes 6,792 / 9,025 / 11,293 / 13,501 rows (+15% of the
pool held out as validation); earlier test cycles leave too little training data. The 2021-23 cohort is NOT a fold: it is a
separate, disclosed-as-used evaluation (see research plan).
"""
import json
import numpy as np


def forward_chaining_folds(cycle, test_cycles=(3, 4, 5, 6), val_frac=0.15, seed=42):
    cycle = np.asarray(cycle)
    folds = []
    for t in test_cycles:
        pool = np.where(cycle < t)[0]
        test = np.where(cycle == t)[0]
        if len(pool) == 0 or len(test) == 0:
            raise ValueError(f"empty train pool or test set for test cycle {t}")
        rng = np.random.default_rng([seed, int(t)])  # fold t is independent of other folds
        perm = rng.permutation(pool)
        n_val = int(round(val_frac * len(perm)))
        folds.append({
            "test_cycle": int(t),
            "train": np.sort(perm[n_val:]),
            "val": np.sort(perm[:n_val]),
            "test": test,
        })
    assert_temporal(folds, cycle)
    return folds


def assert_temporal(folds, cycle):
    cycle = np.asarray(cycle)
    for f in folds:
        tr, va, te = f["train"], f["val"], f["test"]
        assert cycle[tr].max() < f["test_cycle"], "train contains a cycle >= test cycle"
        assert cycle[va].max() < f["test_cycle"], "val contains a cycle >= test cycle"
        assert (cycle[te] == f["test_cycle"]).all(), "test is not a single cycle"
        assert not (set(tr) & set(va)) and not (set(tr) & set(te)) and not (set(va) & set(te)), "overlap"


class Preprocessor:
    """Median-impute + standardise. Fit on TRAIN rows only. Matches build_phase2.py:
    median/mean/std are computed on the NON-missing raw values (nanmedian/nanmean/nanstd),
    then missing cells are filled with the median and everything is scaled."""

    def fit(self, X):
        X = np.asarray(X, dtype=np.float64)
        with np.errstate(all="ignore"):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                med, mean, std = np.nanmedian(X, 0), np.nanmean(X, 0), np.nanstd(X, 0)
        self.median_ = np.where(np.isnan(med), 0.0, med)
        self.mean_ = np.where(np.isnan(mean), 0.0, mean)
        self.std_ = np.where(np.isnan(std) | (std < 1e-8), 1.0, std)
        return self

    def transform(self, X):
        X = np.asarray(X, dtype=np.float64)
        missing = np.isnan(X)
        Xi = np.where(missing, self.median_, X)
        return ((Xi - self.mean_) / self.std_).astype(np.float32), missing

    def to_json(self, path, feature_order):
        json.dump({"feature_order": list(feature_order),
                   "median": self.median_.tolist(),
                   "mean": self.mean_.tolist(),
                   "std": self.std_.tolist()}, open(path, "w"))


if __name__ == "__main__":
    import sys, pandas as pd
    path = sys.argv[1] if len(sys.argv) > 1 else "data/processed/labeled_master_all_cycles.csv"
    m = pd.read_csv(path, low_memory=False, usecols=["SEQN", "cycle"])
    for f in forward_chaining_folds(m["cycle"].values):
        print(f"test cycle {f['test_cycle']}: train={len(f['train'])} val={len(f['val'])} test={len(f['test'])}")
