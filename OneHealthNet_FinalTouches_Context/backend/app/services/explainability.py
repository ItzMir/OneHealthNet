"""Model explanations for OneHealth-Net v3.

Integrated Gradients is the default. SHAP GradientExplainer (expected
Gradients) is an optional method and requires a de-identified, authorized,
representative training-split background prepared by prepare_shap_background.
If SHAP/background is absent or fails, the service falls back to IG and
returns a visible warning. Attributions are sensitivity summaries, not causal
claims and never independently imply a test/referral/treatment.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any
import json

import numpy as np
import torch

from ..core.config import get_settings
from ..nhanes_crosswalk import PRETTY_NAMES, resolve_raw_code
from ..diseases_meta import DISEASE_ORDER
from ..ml_service import SEEDS


def _input_vectors(service: Any, payload: dict):
    x_raw, _ = service._build_raw_vector(payload)
    sources, raw_values = {}, {}
    for code in service.all_features:
        value, source = resolve_raw_code(code, payload)
        sources[code] = source
        raw_values[code] = None if value is None or not np.isfinite(value) else float(value)
    seed_scaled = {}
    for seed in SEEDS:
        x_imp = service.imputers[seed].transform(x_raw)
        seed_scaled[seed] = service.scalers[seed].transform(x_imp).astype(np.float32)
    return sources, raw_values, seed_scaled


def explain_ensemble_ig(service: Any, payload: dict, *, n_steps: int = 32, top_k: int = 8) -> dict[str, dict]:
    if n_steps < 8:
        raise ValueError("Integrated Gradients requires at least 8 steps.")
    sources, raw_values, seed_scaled = _input_vectors(service, payload)
    n_diseases = len(DISEASE_ORDER)
    summed, baseline_probs, input_probs = None, [], []
    alphas = torch.linspace(0.0, 1.0, n_steps, dtype=torch.float32, device=service.device)
    weights = torch.ones(n_steps, dtype=torch.float32, device=service.device)
    weights[0] = weights[-1] = 0.5
    weights = weights / (n_steps - 1)

    for seed in SEEDS:
        x = torch.as_tensor(seed_scaled[seed], dtype=torch.float32, device=service.device)
        baseline = torch.zeros_like(x)
        path = baseline + alphas[:, None] * (x - baseline)
        path.requires_grad_(True)
        model = service.models[seed]
        model.eval()
        with torch.enable_grad():
            logits, _ = model(path)
            probs = torch.sigmoid(logits)
            seed_attrs = []
            for disease_index in range(n_diseases):
                grads = torch.autograd.grad(probs[:, disease_index].sum(), path,
                    retain_graph=disease_index < n_diseases - 1, create_graph=False)[0]
                avg_grad = torch.sum(grads * weights[:, None], dim=0, keepdim=True)
                seed_attrs.append(((x - baseline) * avg_grad).detach().cpu().numpy()[0])
        attrs = np.stack(seed_attrs, axis=0)
        summed = attrs if summed is None else summed + attrs
        with torch.no_grad():
            baseline_probs.append(torch.sigmoid(model(baseline)[0]).cpu().numpy()[0])
            input_probs.append(probs[-1].detach().cpu().numpy())
    return _format_attributions(service, sources, raw_values, summed / len(SEEDS),
        np.mean(np.stack(baseline_probs), axis=0), np.mean(np.stack(input_probs), axis=0),
        method="Integrated Gradients", top_k=top_k,
        baseline="Zero in each seed's standardized feature space (training mean after imputation)")


class _DiseaseProbability(torch.nn.Module):
    def __init__(self, model, disease_index: int):
        super().__init__()
        self.model = model
        self.disease_index = disease_index
    def forward(self, x):
        logits, _ = self.model(x)
        return torch.sigmoid(logits[:, self.disease_index:self.disease_index + 1])


def explain_ensemble_shap(service: Any, payload: dict, *, top_k: int = 8, nsamples: int | None = None) -> dict[str, dict]:
    try:
        import shap
    except ImportError as exc:
        raise RuntimeError("Optional SHAP package is not installed. Install requirements-rag-shap.txt.") from exc
    settings = get_settings()
    background_dir = Path(settings.SHAP_BACKGROUND_DIR)
    if not background_dir.is_absolute():
        background_dir = (Path(__file__).resolve().parents[2] / background_dir).resolve()
    sources, raw_values, seed_scaled = _input_vectors(service, payload)
    n_diseases, n_features = len(DISEASE_ORDER), len(service.all_features)
    total_attrs = np.zeros((n_diseases, n_features), dtype=np.float64)
    expected = np.zeros(n_diseases, dtype=np.float64)
    predicted = np.zeros(n_diseases, dtype=np.float64)
    used_backgrounds = {}

    for seed in SEEDS:
        path = background_dir / f"shap_background_seed{seed}.npz"
        if not path.exists():
            raise RuntimeError(f"SHAP background missing for seed {seed}: {path}")
        with np.load(path, allow_pickle=False) as data:
            bg = np.asarray(data["background_scaled"], dtype=np.float32)
            feature_order = data["feature_order"].astype(str).tolist()
        if feature_order != list(service.all_features):
            raise RuntimeError(f"SHAP background feature order mismatch for seed {seed}.")
        if bg.ndim != 2 or bg.shape[1] != n_features or bg.shape[0] < 32 or not np.isfinite(bg).all():
            raise RuntimeError(f"Invalid SHAP background array for seed {seed}; expected >=32 finite rows x {n_features} features.")
        used_backgrounds[str(seed)] = int(bg.shape[0])
        x = torch.as_tensor(seed_scaled[seed], dtype=torch.float32, device=service.device)
        background = torch.as_tensor(bg, dtype=torch.float32, device=service.device)
        for disease_index in range(n_diseases):
            wrapped = _DiseaseProbability(service.models[seed], disease_index).eval()
            explainer = shap.GradientExplainer(wrapped, background)
            raw_sv = explainer.shap_values(x, nsamples=nsamples or settings.SHAP_NSAMPLES, rseed=2026)
            # GradientExplainer returns list for older SHAP builds, array for newer ones.
            if isinstance(raw_sv, list):
                raw_sv = raw_sv[0]
            sv = np.asarray(raw_sv, dtype=np.float64)
            while sv.ndim > 2 and sv.shape[-1] == 1:
                sv = np.squeeze(sv, axis=-1)
            if sv.ndim == 3 and sv.shape[0] == 1:
                sv = sv[0]
            if sv.ndim != 2 or sv.shape[-1] != n_features:
                raise RuntimeError(f"Unexpected SHAP array shape {sv.shape} for seed {seed}, disease index {disease_index}.")
            total_attrs[disease_index] += sv[0] / len(SEEDS)
            with torch.no_grad():
                expected[disease_index] += float(wrapped(background).mean().cpu().item()) / len(SEEDS)
                predicted[disease_index] += float(wrapped(x).cpu().item()) / len(SEEDS)

    output = _format_attributions(service, sources, raw_values, total_attrs, expected, predicted,
        method="SHAP GradientExplainer (expected gradients)", top_k=top_k,
        baseline=f"Expected output over authorized training-split backgrounds; rows by seed: {used_backgrounds}")
    for disease_key, item in output.items():
        disease_index = DISEASE_ORDER.index(disease_key)
        sum_value = float(np.sum(total_attrs[disease_index]))
        item["additivity_check"] = {
            "expected_value": round(float(expected[disease_index]), 6),
            "predicted_probability": round(float(predicted[disease_index]), 6),
            "expected_plus_attributions": round(float(expected[disease_index] + sum_value), 6),
            "absolute_residual": round(abs(float(predicted[disease_index] - (expected[disease_index] + sum_value))), 6),
            "note": "Gradient SHAP is approximate; a residual is reported and is not interpreted as model correctness.",
        }
        item["background_rows_by_seed"] = used_backgrounds
    return output


def _format_attributions(service, sources, raw_values, attrs, baseline_probs, input_probs, *, method, top_k, baseline):
    output = {}
    model = service.models[SEEDS[0]]
    for disease_index, disease_key in enumerate(DISEASE_ORDER):
        rows = []
        for feature_index, code in enumerate(service.all_features):
            if sources.get(code) not in {"user", "derived"}:
                continue
            if bool(model.leak_mask[disease_index, feature_index].item()):
                continue
            value = float(attrs[disease_index, feature_index])
            if not np.isfinite(value) or abs(value) < 1e-7:
                continue
            rows.append({"feature_code": code, "feature_name": PRETTY_NAMES.get(code, code),
                "input_value": raw_values.get(code), "input_source": sources[code],
                "attribution": round(value, 7), "percentage_points": round(value * 100.0, 4),
                "direction": "increases" if value > 0 else "decreases"})
        positive = sorted((r for r in rows if r["attribution"] > 0), key=lambda r: r["attribution"], reverse=True)[:top_k]
        negative = sorted((r for r in rows if r["attribution"] < 0), key=lambda r: r["attribution"])[:top_k]
        selected = sorted(positive + negative, key=lambda r: abs(r["attribution"]), reverse=True)
        output[disease_key] = {"method": method, "model_scope": "Attributions averaged across four seed models",
            "baseline": baseline, "baseline_probability": round(float(baseline_probs[disease_index]), 6),
            "model_probability": round(float(input_probs[disease_index]), 6), "attributions": selected,
            "top_positive": positive, "top_negative": negative,
            "limitations": [
                "Attributions describe model sensitivity relative to the stated reference; they are not causal effects.",
                "Correlated inputs can share or redistribute attribution.",
                "Unmapped and median-imputed inputs are not shown as observed patient factors.",
                "An attribution does not establish that a laboratory test, referral, diagnosis or treatment is indicated.",
            ]}
    return output


def explain_for_request(service: Any, payload: dict, *, top_k: int = 8) -> tuple[dict[str, dict], str | None]:
    settings = get_settings()
    if settings.EXPLAINABILITY_METHOD == "shap":
        try:
            return explain_ensemble_shap(service, payload, top_k=top_k), None
        except Exception as exc:
            # A model risk estimate remains available; evidence rules fail closed if IG also fails.
            try:
                fallback = explain_ensemble_ig(service, payload, n_steps=32, top_k=top_k)
                warning = f"SHAP unavailable ({type(exc).__name__}); Integrated Gradients fallback was used. Configure approved training-split background data and SHAP dependencies to enable SHAP."
                for item in fallback.values():
                    item["warning"] = warning
                return fallback, warning
            except Exception as ig_exc:
                return {}, f"SHAP and Integrated Gradients unavailable ({type(ig_exc).__name__}). No attribution-driven guidance was generated."
    try:
        return explain_ensemble_ig(service, payload, n_steps=32, top_k=top_k), None
    except Exception as exc:
        return {}, f"Integrated Gradients unavailable ({type(exc).__name__}). No attribution-driven guidance was generated."

# Backwards-compatible function name for any older internal imports.
def explain_ensemble(service: Any, payload: dict, *, n_steps: int = 32, top_k: int = 8) -> dict[str, dict]:
    return explain_ensemble_ig(service, payload, n_steps=n_steps, top_k=top_k)
