"""
OneHealth-Net inference service for the older web application's API contract.

The UI remains unchanged at the route/component level. This service replaces
its old seven separate sklearn classifiers with the current research
project's final deployment choice:

    OneHealth-Net v3 multi-seed ensemble
    seeds: 42, 123, 456, 789
    preprocessing: seed-specific median imputer + StandardScaler
    output: mean of the four disease-probability vectors

This is the exact deployment path documented by the current project's
Kaggle_notebook.ipynb.
"""

import json
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import torch

from .diseases_meta import DISEASES, DISEASE_ORDER, risk_level
from .nhanes_crosswalk import PRETTY_NAMES, resolve_raw_code
from .onehealthnet import OneHealthNetV3

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts" / "onehealthnet"
MODEL_DIR = ARTIFACTS_DIR / "models"
SCALER_DIR = ARTIFACTS_DIR / "scalers"

SEEDS = (42, 123, 456, 789)
MODEL_FILES = {
    42: "onehealth_net_v3_leakfix.pt",
    123: "onehealth_v3_seed123.pt",
    456: "onehealth_v3_seed456.pt",
    789: "onehealth_v3_seed789.pt",
}

class MLService:
    def __init__(self, artifacts_dir: Path = ARTIFACTS_DIR):
        self.artifacts_dir = Path(artifacts_dir)
        self.model_dir = self.artifacts_dir / "models"
        self.scaler_dir = self.artifacts_dir / "scalers"
        self.device = torch.device("cpu")

        self.all_features: list[str] = self._load_json("models/kg_feature_order.json", required=True)
        self.leakage_map: dict[str, list[str]] = self._load_json("leakage_map.json", required=True)
        self.feature_medians: dict[str, float] = self._load_json("scalers/feature_medians.json", default={})
        self.model_metrics = self._build_metrics()

        self.models: dict[int, OneHealthNetV3] = {}
        self.imputers: dict[int, Any] = {}
        self.scalers: dict[int, Any] = {}
        self.errors: dict[int, str] = {}

        leak_mask = self._build_leak_mask()
        for seed in SEEDS:
            try:
                model = OneHealthNetV3(len(self.all_features), len(DISEASE_ORDER), leak_mask).to(self.device)
                state = torch.load(self.model_dir / MODEL_FILES[seed], map_location=self.device)
                model.load_state_dict(state, strict=True)
                model.eval()

                saved_mask = model.leak_mask.detach().cpu().numpy().astype(bool)
                if not np.array_equal(saved_mask, leak_mask):
                    raise ValueError("saved model leakage mask does not match leakage_map.json")

                imp = joblib.load(self.scaler_dir / f"seed{seed}_imputer.pkl")
                sc = joblib.load(self.scaler_dir / f"seed{seed}_scaler.pkl")
                self._validate_preprocessors(imp, sc, seed)

                self.models[seed] = model
                self.imputers[seed] = imp
                self.scalers[seed] = sc
            except Exception as exc:  # noqa: BLE001
                self.errors[seed] = f"Seed {seed} unavailable: {exc}"

        if len(self.models) != len(SEEDS):
            raise RuntimeError("OneHealth-Net deployment is incomplete: " + "; ".join(self.errors.values()))

    def _load_json(self, relative: str, required: bool = False, default=None):
        path = self.artifacts_dir / relative
        if not path.exists():
            if required:
                raise FileNotFoundError(f"Required artifact '{path}' not found.")
            return default if default is not None else {}
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def _build_leak_mask(self) -> np.ndarray:
        mask = np.zeros((len(DISEASE_ORDER), len(self.all_features)), dtype=bool)
        for i, disease in enumerate(DISEASE_ORDER):
            leaked = set(self.leakage_map.get(f"label_{disease}", self.leakage_map.get(disease, [])))
            for j, feature in enumerate(self.all_features):
                if feature in leaked:
                    mask[i, j] = True
        return mask

    def _validate_preprocessors(self, imputer, scaler, seed: int):
        n = len(self.all_features)
        if getattr(imputer, "n_features_in_", n) != n:
            raise ValueError(f"seed {seed} imputer expects {getattr(imputer, 'n_features_in_', None)} features, expected {n}")
        if getattr(scaler, "n_features_in_", n) != n:
            raise ValueError(f"seed {seed} scaler expects {getattr(scaler, 'n_features_in_', None)} features, expected {n}")

    def _build_raw_vector(self, payload: dict) -> tuple[np.ndarray, list[str]]:
        values = []
        imputed_codes = []
        for code in self.all_features:
            value, _source = resolve_raw_code(code, payload)
            if value is None or not np.isfinite(value):
                values.append(np.nan)
                imputed_codes.append(code)
            else:
                values.append(float(value))
        return np.asarray(values, dtype=np.float32).reshape(1, -1), imputed_codes

    def _predict_seed(self, seed: int, x_raw: np.ndarray) -> np.ndarray:
        # This is intentionally the same order as training:
        # imputer -> StandardScaler -> tensor -> model -> sigmoid.
        x = self.imputers[seed].transform(x_raw)
        x = self.scalers[seed].transform(x).astype(np.float32)
        with torch.inference_mode():
            logits, _aux = self.models[seed](torch.from_numpy(x))
            return torch.sigmoid(logits).cpu().numpy()[0]

    def _build_metrics(self) -> dict[str, dict]:
        # Exact final ensemble metrics from v3_multiseed_preds.npz on the
        # current project's external 2021-2023 cohort.
        npz = self.model_dir.parent / "v3_multiseed_preds.npz"
        # The production package intentionally does not need this large-ish
        # predictions file, so metrics are stored as a tiny local table below.
        rows = {
            "diabetes": (0.8690735774, 0.6361288030, 3397, 666),
            "hypertension": (0.7986004890, 0.8201946112, 3425, 1935),
            "ckd": (0.8831676114, 0.5879916687, 3425, 307),
            "dyslipidemia": (0.7113001283, 0.7669397197, 3101, 1836),
            "cvd": (0.8473384824, 0.4468625931, 3425, 434),
            "metabolic_syndrome": (0.8507248373, 0.7005700272, 2892, 957),
            "liver_disease": (0.8251561805, 0.4491724047, 3069, 425),
        }
        return {
            f"label_{d}": {
                "disease": d,
                "best_model": "OneHealth-Net v3 (4-seed ensemble)",
                "test_auroc": auroc,
                "test_auprc": auprc,
                "n_samples": n,
                "prevalence": positives / n,
                "validation": "NHANES 2021-2023 external validation",
            }
            for d, (auroc, auprc, n, positives) in rows.items()
        }

    def _top_factors(self, seed: int, disease_index: int, x_scaled: np.ndarray, raw_imputed_codes: set[str], n: int = 3) -> list[str]:
        """Use gradient × standardized-input magnitude as a lightweight
        per-assessment sensitivity signal for the current neural model.

        This is deliberately presented as a model-sensitivity signal rather
        than a causal explanation or SHAP value.
        """
        model = self.models[seed]
        x = torch.from_numpy(x_scaled.copy()).requires_grad_(True)
        model.zero_grad(set_to_none=True)
        logits, _ = model(x)
        grad = torch.autograd.grad(logits[0, disease_index], x, retain_graph=False)[0][0].detach().numpy()
        contribution = np.abs(grad * x.detach().numpy()[0])

        candidates = []
        for idx, score in enumerate(contribution):
            code = self.all_features[idx]
            if code in raw_imputed_codes:
                continue
            if model.leak_mask[disease_index, idx].item():
                continue
            candidates.append((float(score), code))
        candidates.sort(reverse=True)
        return [PRETTY_NAMES.get(code, code) for _, code in candidates[:n]]

    def predict_all(self, payload: dict) -> tuple[list[dict], list[str], dict]:
        total_start = time.perf_counter()

        # Stage 1 — convert the friendly web form into the exact 104-feature
        # vector expected by OneHealth-Net.
        stage_start = time.perf_counter()
        x_raw, imputed_codes = self._build_raw_vector(payload)
        input_sources = {}
        supplied_features = []
        derived_features = []
        for code in self.all_features:
            _value, source = resolve_raw_code(code, payload)
            input_sources[code] = source
            if source == "user":
                supplied_features.append(code)
            elif source == "derived":
                derived_features.append(code)
        input_ms = (time.perf_counter() - stage_start) * 1000
        imputed_set = set(imputed_codes)

        # Stage 2 — disease-specific leakage controls are part of the actual
        # model architecture, so report the real mask counts used by the loaded
        # checkpoints rather than describing a generic example.
        leakage_counts = {
            disease: int(self.models[42].leak_mask[i].sum().item())
            for i, disease in enumerate(DISEASE_ORDER)
        }

        # Stages 3–4 — reproduce the training-time transformation exactly.
        prep_start = time.perf_counter()
        seed_probs = []
        seed_logits = {}
        seed_scaled = {}
        seed_prep = {}
        for seed in SEEDS:
            x_imp = self.imputers[seed].transform(x_raw)
            x_scaled = self.scalers[seed].transform(x_imp).astype(np.float32)
            seed_scaled[seed] = x_scaled

            sample_rows = []
            feature_indices = list(range(min(6, len(self.all_features))))
            for idx in feature_indices:
                code = self.all_features[idx]
                raw_value = float(x_raw[0, idx]) if np.isfinite(x_raw[0, idx]) else None
                imp_value = float(x_imp[0, idx])
                scaled_value = float(x_scaled[0, idx])
                median = getattr(self.imputers[seed], "statistics_", np.array([np.nan] * len(self.all_features)))[idx]
                mean = getattr(self.scalers[seed], "mean_", np.array([np.nan] * len(self.all_features)))[idx]
                scale = getattr(self.scalers[seed], "scale_", np.array([np.nan] * len(self.all_features)))[idx]
                sample_rows.append({
                    "code": code,
                    "name": PRETTY_NAMES.get(code, code),
                    "raw": raw_value,
                    "imputed": raw_value is None,
                    "median": float(median),
                    "post_impute": imp_value,
                    "mean": float(mean),
                    "scale": float(scale),
                    "scaled": scaled_value,
                })

            with torch.inference_mode():
                logits, _aux = self.models[seed](torch.from_numpy(x_scaled))
                probs_for_seed = torch.sigmoid(logits).cpu().numpy()[0]
                logits_for_seed = logits.cpu().numpy()[0]
            seed_probs.append(probs_for_seed)
            seed_logits[seed] = logits_for_seed
            seed_prep[seed] = {
                "missing_before_imputation": int(np.isnan(x_raw).sum()),
                "scaled_mean": float(np.mean(x_scaled)),
                "scaled_std": float(np.std(x_scaled)),
                "examples": sample_rows,
            }
        prep_ms = (time.perf_counter() - prep_start) * 1000
        model_ms = prep_ms  # includes the actual preprocessing + model passes in this loop

        # Stage 5/6 — EXACT final ensemble behavior: mean of the four
        # probability vectors, one value per disease.
        ensemble_start = time.perf_counter()
        probs = np.mean(seed_probs, axis=0)

        # Stage 7 — map probabilities to user-facing risk levels and compute
        # the same lightweight sensitivity signal used by the results page.
        explanation_seed = 42
        results = []
        for i, disease_id in enumerate(DISEASE_ORDER):
            meta = DISEASES[disease_id]
            proba = float(np.clip(probs[i], 0.0, 1.0))
            try:
                top = self._top_factors(explanation_seed, i, seed_scaled[explanation_seed], imputed_set)
            except Exception:
                top = []
            results.append({
                "disease": disease_id,
                "name": meta["name"],
                "guideline": meta["guideline"],
                "risk": round(proba, 4),
                "level": risk_level(proba),
                "top_factors": top,
                "recommendations": [r["text"] for r in meta["recommendations"][:3]],
            })
        ensemble_ms = (time.perf_counter() - ensemble_start) * 1000

        imputed_labels = sorted({PRETTY_NAMES.get(c, c) for c in imputed_codes})
        total_ms = (time.perf_counter() - total_start) * 1000

        # Values here are produced from this exact request. They are meant to
        # make the popup auditable/educational without dumping a full 104x104x6
        # transformer computation to the browser.
        disease_rows = []
        for i, disease_id in enumerate(DISEASE_ORDER):
            row = {
                "disease": disease_id,
                "name": DISEASES[disease_id]["name"],
                "seeds": {str(seed): {
                    "logit": round(float(seed_logits[seed][i]), 6),
                    "probability": round(float(seed_probs[j][i]), 6),
                } for j, seed in enumerate(SEEDS)},
                "ensemble_probability": round(float(probs[i]), 6),
                "risk_level": risk_level(float(probs[i])),
            }
            disease_rows.append(row)

        workflow = {
            "model_name": "OneHealthNet v3",
            "model_family": "Multi-task transformer",
            "ensemble_seeds": list(SEEDS),
            "n_features": len(self.all_features),
            "n_diseases": len(DISEASE_ORDER),
            "architecture": {
                "d_model": 96,
                "attention_heads": 6,
                "encoder_layers": 2,
                "feed_forward": 384,
                "dropout": 0.15,
                "token_shape": [1, len(DISEASE_ORDER), len(self.all_features), 96],
                "encoder_shape": [len(DISEASE_ORDER), len(self.all_features), 96],
                "pooled_shape": [1, len(DISEASE_ORDER), 96],
                "logits_shape": [1, len(DISEASE_ORDER)],
            },
            "timings_ms": {
                "input_vector": round(input_ms, 3),
                "preprocess_and_model": round(model_ms, 3),
                "ensemble_and_output": round(ensemble_ms, 3),
                "total": round(total_ms, 3),
            },
            "stages": {
                "input": {
                    "total_features": len(self.all_features),
                    "supplied_raw_features": len(supplied_features),
                    "derived_features": len(derived_features),
                    "missing_before_imputation": len(imputed_codes),
                    "supplied_examples": [
                        {"code": c, "name": PRETTY_NAMES.get(c, c), "value": float(x_raw[0, self.all_features.index(c)])}
                        for c in supplied_features[:8]
                    ],
                },
                "leakage": {
                    "counts_by_disease": leakage_counts,
                    "formula": "token[disease, feature] = mask_embed when leakage_mask[disease, feature] = 1; otherwise use the numeric feature token.",
                },
                "preprocessing": {
                    "formula_impute": "x_imp[f] = x[f] if present else median_train[f]",
                    "formula_scale": "z[f] = (x_imp[f] - mean_train[f]) / scale_train[f]",
                    "per_seed": {str(seed): seed_prep[seed] for seed in SEEDS},
                },
                "transformer": {
                    "formula_token": "token_f = x_f * W_f + b_f; tokens are expanded for each disease head.",
                    "formula_attention": "Attention(Q,K,V) = softmax(QK^T / sqrt(d_head)) V",
                    "formula_pool": "pooled_d = MultiHeadAttention(q_d, H, H)",
                    "encoder_layers": 2,
                    "attention_heads": 6,
                    "d_model": 96,
                    "ffn_width": 384,
                    "actual_seed_outputs": disease_rows,
                },
                "ensemble": {
                    "formula": "p_ensemble[d] = (p_42[d] + p_123[d] + p_456[d] + p_789[d]) / 4",
                    "diseases": disease_rows,
                },
                "risk_output": {
                    "formula_sigmoid": "p = 1 / (1 + exp(-logit))",
                    "thresholds": {"Low": "p < 0.20", "Moderate": "0.20 <= p < 0.50", "High": "0.50 <= p < 0.75", "Very High": "p >= 0.75"},
                    "results": [{"disease": r["disease"], "name": r["name"], "probability": r["risk"], "level": r["level"]} for r in results],
                },
            },
        }

        return results, imputed_labels, workflow


ml_service: MLService | None = None


def get_ml_service() -> MLService:
    global ml_service
    if ml_service is None:
        ml_service = MLService()
    return ml_service
