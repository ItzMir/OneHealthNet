"""CIDE Stage 2: discover and generate draft clinical investigation rules.

This module mines the local OneHealthNet research corpus. It produces:
  * evidence_discoveries.json: all disease/test mentions with provenance;
  * generated_rule_candidates.json: candidate rules, including unresolved ones;
  * generated_executable_rules.json: schema-valid draft rules with exact linked evidence;
  * rule_discovery_report.json: extraction and validation counts.

Optional local Ollama extraction can translate source statements into condition
ASTs. Model output is never trusted blindly: quoted evidence must be an exact
substring of a source passage, the AST must use the application's allow-list,
and every rule must link to an exact corpus excerpt ID.

The output is local-development research data, not approved medical guidance,
not a test order, and never written to the production database.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from app.dev_rag_stage1_evaluator import (
        ALLOWED_CONTEXT_FIELDS,
        DevRagError,
        DevRagIndex,
        validate_condition_ast,
        validate_rule,
        load_rules,
    )
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "Run this module from the OneHealthNet backend directory after installing "
        "app.dev_rag_stage1_evaluator.py."
    ) from exc

try:
    from app.dev_rag_discovery_builder import INVESTIGATION_LEXICON
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "CIDE Stage 1 is required: app.dev_rag_discovery_builder.py was not found."
    ) from exc

DISEASE_TERMS: dict[str, tuple[str, ...]] = {
    "diabetes": (
        "diabetes", "diabetic", "type 2 diabetes", "type 1 diabetes",
        "hyperglycemia", "hyperglycaemia", "prediabetes", "pre-diabetes",
        "glucose intolerance", "gestational diabetes",
    ),
    "hypertension": (
        "hypertension", "high blood pressure", "elevated blood pressure",
        "hypertensive", "blood pressure control",
    ),
    "ckd": (
        "chronic kidney disease", "ckd", "kidney disease", "renal disease",
        "renal impairment", "albuminuria", "proteinuria", "kidney function",
    ),
    "dyslipidemia": (
        "dyslipidemia", "dyslipidaemia", "lipid disorder", "hyperlipidemia",
        "hyperlipidaemia", "cholesterol management", "lipid lowering",
    ),
    "cvd": (
        "cardiovascular disease", "cvd", "ascvd", "atherosclerotic cardiovascular",
        "coronary artery disease", "coronary heart disease", "heart failure",
        "stroke prevention", "cardiovascular risk",
    ),
    "metabolic_syndrome": (
        "metabolic syndrome", "metabolic risk", "insulin resistance",
        "central obesity", "abdominal obesity",
    ),
    "liver_disease": (
        "masld", "mash", "nafld", "fatty liver", "steatotic liver disease",
        "liver fibrosis", "hepatic steatosis", "chronic liver disease",
    ),
}

# Map Stage-1 concept codes to feature-simulator candidate identifiers where
# the simulator already knows how to check completed investigations.
SIMULATOR_CODES = {
    "LAB_FASTING_PLASMA_GLUCOSE": "fasting_plasma_glucose",
    "LAB_RANDOM_PLASMA_GLUCOSE": "random_plasma_glucose",
    "LAB_HBA1C": "hba1c",
    "LAB_OGTT": "ogtt_2_sample",
    "LAB_SERUM_CREATININE": "serum_creatinine_egfr",
    "CALC_EGFR": "serum_creatinine_egfr",
    "LAB_UACR": "urine_acr",
    "LAB_URINE_ALBUMIN": "urine_albumin",
    "LAB_URINALYSIS": "urinalysis",
    "LAB_SERUM_ELECTROLYTES": "serum_electrolytes",
    "LAB_POTASSIUM": "serum_potassium",
    "LAB_SODIUM": "serum_sodium",
    "LAB_BICARBONATE": "serum_bicarbonate",
    "LAB_CALCIUM": "serum_calcium",
    "LAB_PHOSPHORUS": "serum_phosphorus",
    "LAB_BUN": "blood_urea_nitrogen",
    "LAB_LIPID_PROFILE": "lipid_profile",
    "LAB_TOTAL_CHOLESTEROL": "total_cholesterol",
    "LAB_LDL": "ldl",
    "LAB_HDL": "hdl",
    "LAB_TRIGLYCERIDES": "triglycerides",
    "LAB_LPA": "lipoprotein_a",
    "LAB_APOB": "apob",
    "LAB_ALT": "alt",
    "LAB_AST": "ast",
    "LAB_GGT": "ggt",
    "LAB_BILIRUBIN": "bilirubin",
    "LAB_PLATELET": "platelet",
    "LAB_CBC": "cbc",
    "LAB_URIC_ACID": "uric_acid",
    "LAB_TSH": "tsh",
    "LAB_HSCRP": "hs_crp",
    "LAB_TROPONIN": "troponin",
    "LAB_BNP": "bnp_ntprobnp",
    "PROC_ECG": "ecg_12_lead",
    "PROC_ECHOCARDIOGRAM": "echocardiogram",
    "PROC_LIVER_ULTRASOUND": "liver_ultrasound",
    "PROC_VCTE": "vcte",
    "CALC_FIB4": "fib4",
    "LAB_SERUM_ALBUMIN": "serum_albumin",
    "LAB_CYSTATIN_C": "cystatin_c",
    "LAB_URINE_PCR": "urine_protein_creatinine_ratio",
    "LAB_URINE_PROTEIN": "urine_protein",
    "LAB_MAGNESIUM": "magnesium",
    "LAB_CHLORIDE": "chloride",
    "LAB_PHOSPHATE": "phosphate",
    "LAB_IRON_STUDIES": "iron_studies",
    "LAB_INR": "inr",
    "LAB_PROTHROMBIN_TIME": "prothrombin_time",
    "LAB_APTT": "aptt",
    "LAB_CPEPTIDE": "c_peptide",
    "LAB_INSULIN": "insulin",
    "LAB_ELF": "elf_test",
    "PROC_MRE": "mre",
    "PROC_LIVER_BIOPSY": "liver_biopsy",
    "PROC_FUNDOSCOPY": "retinal_exam",
    "PROC_MONOFILAMENT": "foot_monofilament_exam",
    "PROC_ABI": "ankle_brachial_index",
    "LAB_LIVER_FUNCTION_PANEL": "liver_function_panel",
    "LAB_RENAL_FUNCTION_PANEL": "renal_function_panel",
}


# Additional open-vocabulary candidates found in the project's diabetes, CKD,
# hypertension, cardiovascular and MASLD source families. Kept separate from
# Stage 1 so the original catalogue/index need not be rebuilt.
EXTRA_INVESTIGATION_LEXICON: list[dict[str, Any]] = [
    {"code": "LAB_SERUM_ALBUMIN", "name": "Serum albumin", "kind": "laboratory_test", "aliases": ["serum albumin", "plasma albumin"]},
    {"code": "LAB_CYSTATIN_C", "name": "Cystatin C", "kind": "laboratory_test", "aliases": ["cystatin C", "cystatin-C"]},
    {"code": "LAB_URINE_PCR", "name": "Urine protein-to-creatinine ratio", "kind": "laboratory_test", "aliases": ["urine protein-to-creatinine ratio", "urine protein creatinine ratio", "protein-to-creatinine ratio", "protein creatinine ratio", "UPCR"]},
    {"code": "LAB_URINE_PROTEIN", "name": "Urine protein", "kind": "laboratory_test", "aliases": ["24 hour urine protein", "24-hour urine protein", "urine protein excretion", "urinary protein"]},
    {"code": "LAB_MAGNESIUM", "name": "Serum magnesium", "kind": "laboratory_test", "aliases": ["serum magnesium", "plasma magnesium", "magnesium level"]},
    {"code": "LAB_CHLORIDE", "name": "Serum chloride", "kind": "laboratory_test", "aliases": ["serum chloride", "plasma chloride", "chloride level"]},
    {"code": "LAB_PHOSPHATE", "name": "Serum phosphate", "kind": "laboratory_test", "aliases": ["serum phosphate", "serum phosphorus", "phosphate level"]},
    {"code": "LAB_IRON_STUDIES", "name": "Iron studies", "kind": "laboratory_panel", "aliases": ["iron studies", "iron profile", "transferrin saturation"]},
    {"code": "LAB_INR", "name": "International normalized ratio", "kind": "laboratory_test", "aliases": ["international normalized ratio", "INR"]},
    {"code": "LAB_PROTHROMBIN_TIME", "name": "Prothrombin time", "kind": "laboratory_test", "aliases": ["prothrombin time"]},
    {"code": "LAB_APTT", "name": "Activated partial thromboplastin time", "kind": "laboratory_test", "aliases": ["activated partial thromboplastin time", "aPTT"]},
    {"code": "LAB_CPEPTIDE", "name": "C-peptide", "kind": "laboratory_test", "aliases": ["C-peptide", "C peptide"]},
    {"code": "LAB_INSULIN", "name": "Insulin", "kind": "laboratory_test", "aliases": ["fasting insulin", "serum insulin", "plasma insulin"]},
    {"code": "LAB_ELF", "name": "Enhanced liver fibrosis test", "kind": "specialized_biomarker", "aliases": ["enhanced liver fibrosis test", "ELF test", "ELF score"]},
    {"code": "PROC_MRE", "name": "Magnetic resonance elastography", "kind": "imaging_or_elastography", "aliases": ["magnetic resonance elastography", "MRE"]},
    {"code": "PROC_LIVER_BIOPSY", "name": "Liver biopsy", "kind": "procedure_or_invasive_investigation", "aliases": ["liver biopsy", "hepatic biopsy"]},
    {"code": "PROC_FUNDOSCOPY", "name": "Retinal examination", "kind": "procedure_or_clinical_examination", "aliases": ["fundoscopy", "fundus photography", "retinal examination", "retinal exam"]},
    {"code": "PROC_MONOFILAMENT", "name": "Diabetic foot / monofilament examination", "kind": "procedure_or_clinical_examination", "aliases": ["monofilament test", "monofilament examination", "diabetic foot examination", "foot examination"]},
    {"code": "PROC_ABI", "name": "Ankle-brachial index", "kind": "procedure_or_instrumental_investigation", "aliases": ["ankle brachial index", "ankle-brachial index", "ABI"]},
    {"code": "LAB_LIVER_FUNCTION_PANEL", "name": "Liver function tests", "kind": "laboratory_panel", "aliases": ["liver function tests", "liver function test", "LFT panel", "hepatic function panel"]},
    {"code": "LAB_RENAL_FUNCTION_PANEL", "name": "Renal function tests", "kind": "laboratory_panel", "aliases": ["renal function tests", "renal function test", "kidney function tests", "kidney function test"]},
]

DISEASE_CONTEXT_FIELD = {
    "diabetes": "known_diabetes",
    "hypertension": "known_hypertension",
    "ckd": "known_ckd",
    "dyslipidemia": "known_dyslipidemia",
    "cvd": "known_cvd",
    "metabolic_syndrome": "known_metabolic_syndrome",
    "liver_disease": "known_liver_disease",
}

ACTION_CUES = re.compile(
    r"\b(screen(?:ing|ed)?|test(?:ing|ed)?|assess(?:ment|ed)?|evaluat(?:e|ion|ed)|"
    r"measur(?:e|ement|ed)|monitor(?:ing|ed)?|repeat(?:ed|ing)?|consider(?:ed)?|"
    r"recommend(?:ed|ation|s)?|should|must|perform(?:ed|ing)?|obtain(?:ed)?|"
    r"investigat(?:e|ion|ed)|check(?:ed|ing)?|follow[- ]?up|annual|yearly|"
    r"every\s+\d+|at\s+least|indicated|indication|offer(?:ed)?|refer(?:red)?|"
    r"order(?:ed)?|use(?:d)?\s+to\s+(?:screen|assess|evaluate))\b",
    re.IGNORECASE,
)


def _stable_id(*parts: str, prefix: str = "") -> str:
    payload = "|".join(str(x) for x in parts)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}{digest}"


def _normalise(value: str) -> str:
    return " ".join((value or "").casefold().replace("\u00a0", " ").split())


def _compile_terms() -> tuple[re.Pattern[str], dict[str, str], re.Pattern[str], dict[str, dict[str, Any]]]:
    """Compile one combined regex per vocabulary for a single linear pass."""
    disease_items = []
    disease_map: dict[str, str] = {}
    for idx, (disease, terms) in enumerate(DISEASE_TERMS.items()):
        group = f"D{idx}"
        alternatives = sorted({re.escape(x) for x in terms}, key=len, reverse=True)
        disease_items.append(f"(?P<{group}>" + "|".join(alternatives) + ")")
        disease_map[group] = disease

    investigation_items = []
    investigation_map: dict[str, dict[str, Any]] = {}
    combined_investigations = list(INVESTIGATION_LEXICON) + list(EXTRA_INVESTIGATION_LEXICON)
    for idx, item in enumerate(combined_investigations):
        group = f"I{idx}"
        alternatives = sorted({re.escape(x) for x in item.get("aliases", [])}, key=len, reverse=True)
        investigation_items.append(f"(?P<{group}>" + "|".join(alternatives) + ")")
        investigation_map[group] = item

    disease_regex = re.compile(r"(?<![a-z0-9])(?:" + "|".join(disease_items) + r")(?![a-z0-9])", re.IGNORECASE)
    investigation_regex = re.compile(r"(?<![a-z0-9])(?:" + "|".join(investigation_items) + r")(?![a-z0-9])", re.IGNORECASE)
    return disease_regex, disease_map, investigation_regex, investigation_map


_DISEASE_REGEX, _DISEASE_GROUP_MAP, _INVESTIGATION_REGEX, _INVESTIGATION_GROUP_MAP = _compile_terms()


def _split_statements(text: str) -> list[str]:
    """Split OCR/PDF text into manageable clauses without losing the source quote."""
    raw_parts = re.split(r"\n+|(?<=[.!?;])\s+(?=[A-Z0-9•\-])", text or "")
    output: list[str] = []
    for part in raw_parts:
        part = re.sub(r"\s+", " ", part).strip(" \t\r\n•●▪◦-\u00b7")
        if 25 <= len(part) <= 1600:
            output.append(part)
        elif len(part) > 1600:
            # Keep windows overlapping slightly so long PDF paragraphs remain searchable.
            start = 0
            while start < len(part):
                end = min(len(part), start + 1200)
                cut = part.rfind(" ", start, end)
                if cut <= start + 500:
                    cut = end
                chunk = part[start:cut].strip()
                if len(chunk) >= 25:
                    output.append(chunk)
                start = max(cut, start + 1)
    return output


def _find_mentions(text: str) -> list[tuple[dict[str, Any], int, int, str]]:
    hits = []
    for match in _INVESTIGATION_REGEX.finditer(text or ""):
        item = _INVESTIGATION_GROUP_MAP.get(match.lastgroup or "")
        if item is not None:
            hits.append((item, match.start(), match.end(), match.group(0)))
    return hits


def _find_diseases(text: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = defaultdict(list)
    for match in _DISEASE_REGEX.finditer(text or ""):
        disease = _DISEASE_GROUP_MAP.get(match.lastgroup or "")
        if disease:
            found[disease].append(match.group(0))
    return {k: list(dict.fromkeys(v)) for k, v in found.items()}


def _statement_window(text: str, start: int, end: int, limit: int = 1500) -> str:
    """Return the nearest sentence/clause around an investigation mention."""
    left = max(text.rfind(mark, 0, start) for mark in (".", "!", "?", ";", "\n")) + 1
    boundaries = [p for mark in (".", "!", "?", ";", "\n") if (p := text.find(mark, end)) >= 0]
    right = min(boundaries) if boundaries else len(text)
    window = re.sub(r"\s+", " ", text[left:right]).strip()
    if len(window) < 25:
        lo = max(0, start - 500)
        hi = min(len(text), end + 500)
        window = re.sub(r"\s+", " ", text[lo:hi]).strip()
    return window[:limit]


def _focused_statement_window(text: str, start: int, end: int, max_chars: int = 640) -> str:
    """Keep a compact quote around a test mention when PDF/OCR merges sections.

    Short sentence/clause windows are preserved in full. Long windows are clipped
    around the investigation alias so distant diseases, table rows and trial
    outcomes are less likely to be misattributed to the test.
    """
    left = max(text.rfind(mark, 0, start) for mark in (".", "!", "?", ";", "\n")) + 1
    boundaries = [p for mark in (".", "!", "?", ";", "\n") if (p := text.find(mark, end)) >= 0]
    right = min(boundaries) if boundaries else len(text)
    if right <= left:
        left, right = max(0, start - max_chars // 2), min(len(text), end + max_chars // 2)
    if right - left <= max_chars:
        return re.sub(r"\s+", " ", text[left:right]).strip()

    lo = max(left, start - (max_chars // 2))
    hi = min(right, lo + max_chars)
    if hi - lo < max_chars:
        lo = max(left, hi - max_chars)
    # Avoid starting/ending in the middle of a word.
    if lo > left:
        next_space = text.find(" ", lo, min(hi, lo + 40))
        if next_space >= 0:
            lo = next_space + 1
    if hi < right:
        prev_space = text.rfind(" ", max(lo, hi - 40), hi)
        if prev_space > lo:
            hi = prev_space
    return re.sub(r"\s+", " ", text[lo:hi]).strip()


def _context_warning_flags(text: str) -> list[str]:
    """Flag common PDF/table contexts that can mention tests without indicating them."""
    t = _normalise(text)
    flags: list[str] = []
    patterns = {
        "trial_or_intervention_context": r"\b(randomi[sz]ed|placebo|trial arm|treatment arm|intervention arm|clinical trial)\b",
        "outcome_or_endpoint_context": r"\b(primary outcome|secondary outcome|composite outcome|endpoint|hazard ratio|confidence interval|\bci\b|p value|p-value|mortality|hospitali[sz]ation|event rate|e\w*fr slope)\b",
        "figure_or_table_context": r"\b(figure\s*\d+|table\s*\d+|favors? placebo|favors? treatment|baseline characteristics)\b",
    }
    for label, pattern in patterns.items():
        if re.search(pattern, t, flags=re.IGNORECASE):
            flags.append(label)
    return flags


def _has_action_near_mention(statement: str, alias: str, max_distance: int = 240) -> bool:
    """Require an action/indication cue close to the investigation mention."""
    alias_match = re.search(re.escape(alias), statement, flags=re.IGNORECASE)
    if not alias_match:
        return False
    for cue in ACTION_CUES.finditer(statement):
        if min(abs(cue.start() - alias_match.end()), abs(alias_match.start() - cue.end())) <= max_distance:
            return True
    return False


def _leaf(field: str, op: str, value: Any = None) -> dict[str, Any] | None:
    if field not in ALLOWED_CONTEXT_FIELDS:
        return None
    if op in {"present", "missing"}:
        return {"field": field, "op": op}
    return {"field": field, "op": op, "value": value}


def _parse_numeric_thresholds(text: str) -> list[dict[str, Any]]:
    """Parse only explicit, recognizable thresholds into current app fields."""
    t = text.replace("≥", ">=").replace("≤", "<=").replace("–", "-").replace("−", "-")
    rules: list[dict[str, Any]] = []
    specs = [
        (r"(?:age(?:d)?\s*(?:is\s*)?|aged\s*)(?:>=|>|at least|over|above)\s*(\d{1,3})\s*(?:years?|yrs?)?", "age", "gte"),
        (r"(?:adults?\s+)?aged\s+(\d{1,3})\s*(?:years?|yrs?)?\s*(?:and\s+)?(?:above|over|older|or\s+older|and\s+above)", "age", "gte"),
        (r"(?:adults?\s+)?aged\s+(\d{1,3})\s*(?:-|to)\s*\d{1,3}\s*(?:years?|yrs?)?", "age", "gte"),
        (r"(?:bmi|body mass index)\s*(?:of\s*)?(?:>=|>|at least|above)\s*(\d{1,2}(?:\.\d+)?)", "bmi", "gte"),
        (r"(?:bmi|body mass index)\s*(?:of\s*)?(?:<=|<|below|under)\s*(\d{1,2}(?:\.\d+)?)", "bmi", "lt"),
        (r"(?:systolic(?: blood pressure)?|sbp)\s*(?:>=|>)\s*(\d{2,3})", "systolic_bp", "gte"),
        (r"(?:diastolic(?: blood pressure)?|dbp)\s*(?:>=|>)\s*(\d{2,3})", "diastolic_bp", "gte"),
        (r"(?:fasting plasma glucose|fasting glucose|fpg)\s*(?:>=|>)\s*(\d{2,3}(?:\.\d+)?)", "fasting_glucose", "gte"),
        (r"(?:hba1c|ha1c|glycated haemoglobin|glycated hemoglobin)\s*(?:>=|>)\s*(\d(?:\.\d+)?)\s*%?", "hba1c", "gte"),
        (r"(?:serum )?creatinine\s*(?:>=|>)\s*(\d+(?:\.\d+)?)", "creatinine", "gte"),
        (r"(?:egfr|estimated glomerular filtration rate)\s*(?:<=|<)\s*(\d+(?:\.\d+)?)", "creatinine", "present"),
        (r"(?:triglycerides?|tg)\s*(?:>=|>)\s*(\d+(?:\.\d+)?)", "triglycerides", "gte"),
        (r"(?:hdl(?:-c)?|hdl cholesterol)\s*(?:<=|<)\s*(\d+(?:\.\d+)?)", "hdl", "lt"),
        (r"(?:ldl(?:-c)?|ldl cholesterol)\s*(?:>=|>)\s*(\d+(?:\.\d+)?)", "ldl", "gte"),
        (r"(?:alt|alanine aminotransferase)\s*(?:>=|>)\s*(\d+(?:\.\d+)?)", "alt", "gte"),
        (r"(?:ast|aspartate aminotransferase)\s*(?:>=|>)\s*(\d+(?:\.\d+)?)", "ast", "gte"),
        (r"(?:waist circumference)\s*(?:>=|>)\s*(\d+(?:\.\d+)?)", "waist_circumference", "gte"),
    ]
    seen = set()
    for pattern, field, op in specs:
        m = re.search(pattern, t, flags=re.IGNORECASE)
        if not m:
            continue
        if op == "present":
            # An eGFR threshold is not mapped to creatinine: no eGFR input is
            # guaranteed in the app's current feature contract. Keep it unresolved.
            continue
        value = float(m.group(1))
        if value.is_integer():
            value = int(value)
        leaf = _leaf(field, op, value)
        key = (field, op, value)
        if leaf and key not in seen:
            seen.add(key)
            rules.append(leaf)
    return rules


def extract_conditions(text: str, disease_key: str) -> dict[str, Any] | None:
    """Conservative deterministic condition extraction from a source statement."""
    t = _normalise(text)
    leaves: list[dict[str, Any]] = []

    # Explicit known-condition populations.
    disease_patterns = {
        "diabetes": (r"\b(?:patients?|people|adults|individuals)\s+with\s+(?:type\s+[12]\s+)?diabetes\b", r"\bwithout diabetes\b", r"\bno known diabetes\b"),
        "hypertension": (r"\b(?:patients?|people|adults|individuals)\s+with\s+hypertension\b", r"\bwithout hypertension\b", r"\bno known hypertension\b"),
        "ckd": (r"\b(?:patients?|people|adults|individuals)\s+with\s+(?:chronic kidney disease|ckd)\b", r"\bwithout (?:chronic kidney disease|ckd)\b", r"\bno known (?:chronic kidney disease|ckd)\b"),
        "dyslipidemia": (r"\b(?:patients?|people|adults|individuals)\s+with\s+(?:dyslipid\w*|hyperlipid\w*)\b", r"\bwithout (?:dyslipid\w*|hyperlipid\w*)\b", r"\bno known (?:dyslipid\w*|hyperlipid\w*)\b"),
        "cvd": (r"\b(?:patients?|people|adults|individuals)\s+with\s+(?:cvd|ascvd|cardiovascular disease|coronary artery disease|heart failure)\b", r"\bwithout (?:cvd|ascvd|cardiovascular disease)\b", r"\bno known (?:cvd|ascvd|cardiovascular disease)\b"),
        "metabolic_syndrome": (r"\b(?:patients?|people|adults|individuals)\s+with\s+metabolic syndrome\b", r"\bwithout metabolic syndrome\b", r"\bno known metabolic syndrome\b"),
        "liver_disease": (r"\b(?:patients?|people|adults|individuals)\s+with\s+(?:masld|mash|nafld|fatty liver|steatotic liver disease)\b", r"\bwithout (?:masld|mash|nafld|fatty liver)\b", r"\bno known (?:masld|mash|nafld|fatty liver)\b"),
    }
    for d, (yes_pat, no_pat, no_known_pat) in disease_patterns.items():
        field = DISEASE_CONTEXT_FIELD[d]
        if re.search(yes_pat, t) and not re.search(no_pat, t):
            leaf = _leaf(field, "eq", True)
            if leaf:
                leaves.append(leaf)
        elif re.search(no_pat, t) or re.search(no_known_pat, t):
            leaf = _leaf(field, "eq", False)
            if leaf:
                leaves.append(leaf)

    # Symptom clauses. Avoid turning absence of a symptom into a requirement.
    symptom_patterns = {
        "polyuria": r"\b(polyuria|frequent urination|increased urination)\b",
        "polydipsia": r"\b(polydipsia|excessive thirst|increased thirst)\b",
        "unintentional_weight_loss": r"\b(unintentional weight loss|unexplained weight loss)\b",
        "fatigue": r"\b(fatigue|unusual tiredness)\b",
        "blurred_vision": r"\b(blurred vision)\b",
        "chest_pain": r"\b(chest pain|angina)\b",
        "shortness_of_breath": r"\b(shortness of breath|dyspnoea|dyspnea)\b",
        "leg_swelling": r"\b(leg swelling|peripheral oedema|peripheral edema)\b",
        "reduced_urine_output": r"\b(reduced urine output|oliguria)\b",
    }
    for symptom, pattern in symptom_patterns.items():
        if re.search(pattern, t):
            leaf = _leaf(f"symptom_{symptom}", "eq", True)
            if leaf:
                leaves.append(leaf)

    # Numeric thresholds are retained only when the app has the corresponding
    # input field. An unsupported test threshold does not become a fake proxy.
    leaves.extend(_parse_numeric_thresholds(text))

    # Explicit sex-specific or pregnancy context.
    if re.search(r"\b(women|females)\b", t) and not re.search(r"\b(men and women|both sexes)\b", t):
        leaf = _leaf("sex", "in", ["female", "2"])
        if leaf:
            leaves.append(leaf)
    if re.search(r"\b(men|males)\b", t) and not re.search(r"\b(men and women|both sexes)\b", t):
        leaf = _leaf("sex", "in", ["male", "1"])
        if leaf:
            leaves.append(leaf)

    # Preserve only unique leaves; a statement with no safely mappable
    # condition remains an evidence-only discovery instead of a fake rule.
    unique: list[dict[str, Any]] = []
    seen = set()
    for leaf in leaves:
        key = json.dumps(leaf, sort_keys=True, ensure_ascii=False)
        if key not in seen:
            seen.add(key)
            unique.append(leaf)
    if not unique:
        return None
    if len(unique) == 1:
        return unique[0]
    return {"all": unique[:20]}


def _condition_signature(ast: dict[str, Any] | None) -> str:
    return json.dumps(ast, sort_keys=True, separators=(",", ":")) if ast else "unresolved"


def _rule_candidate(
    disease: str, investigation: dict[str, Any], quote: str, row: dict[str, Any],
    condition_ast: dict[str, Any] | None, method: str, confidence: str,
) -> dict[str, Any]:
    source_ref = {
        "excerpt_id": row.get("excerpt_id"),
        "source_id": row.get("source_id"),
        "source_code": row.get("source_code"),
        "source_title": row.get("source_title"),
        "issuing_organization": row.get("issuing_organization"),
        "version": row.get("version"),
        "jurisdiction": row.get("jurisdiction") or "UNKNOWN",
        "source_url": row.get("source_url"),
        "page_reference": row.get("page_reference"),
        "section_title": row.get("section_title"),
        "review_status": row.get("review_status"),
        "source_review_status": row.get("source_review_status"),
        "rights_review_status": row.get("rights_review_status"),
        "metadata_status": row.get("metadata_status"),
        "origin_type": row.get("origin_type"),
        "origin_file": row.get("origin_file"),
    }
    # A deterministic AST may be used for local synthetic testing only if every
    # condition is supported by this exact evidence quote and the app allow-list
    # validator accepts the complete AST. Existing rule/evidence/self-check gates
    # still run before it enters generated_executable_rules.json.
    deterministic_ast_supported = bool(
        condition_ast
        and validate_condition_ast(condition_ast, set(ALLOWED_CONTEXT_FIELDS))
        and _condition_fields_supported_by_quote(condition_ast, quote)
    )
    sim_code = SIMULATOR_CODES.get(investigation["code"], investigation["code"].casefold())
    rule_code = "CIDE_" + disease.upper() + "_" + investigation["code"] + "_" + _stable_id(disease, investigation["code"], _condition_signature(condition_ast), quote)
    candidate = {
        "rule_id": _stable_id(rule_code, prefix="cide-rule-"),
        "code": rule_code,
        "category": "lab_test_discussion" if investigation.get("kind", "").startswith("laboratory") or investigation.get("kind") in {"specialized_biomarker"} else "clinician_discussion",
        "title_en": f"Research candidate: discuss {investigation['name']} in {disease.replace('_', ' ')} context",
        "title_bn": "",
        "explanation_en": "Extracted from a local clinical-source passage. This is a research candidate, not an individualized clinical indication.",
        "explanation_bn": "",
        "safety_notes": "DEVELOPMENT DRAFT ONLY. The source passage, rule interpretation, applicability and patient eligibility require expert review. Not a diagnosis, medical recommendation or test order.",
        "approval_status": "draft",
        "content_version": "cide-auto-draft-1",
        "evidence_excerpt_ids": [row.get("excerpt_id")],
        # Only a condition AST confirmed by the optional local structured
        # extractor is made executable. Regex-parsed conditions are retained
        # as hypotheses in metadata, never promoted to runnable rules.
        "rule_conditions": {
            "disease_keys": [disease],
            "patient_conditions": condition_ast,
        } if (
            condition_ast and (
                method == "ollama_structured_extraction"
                or (method == "deterministic_regex" and deterministic_ast_supported)
            )
        ) else None,
        "candidate_investigations": [{
            "code": sim_code,
            "canonical_code": investigation["code"],
            "name": investigation["name"],
            "kind": investigation["kind"],
            "selection_note": "Source statement: " + quote[:700],
        }],
        "source_code": row.get("source_code"),
        "source_title": row.get("source_title"),
        "guideline_source_id": row.get("source_id"),
        "discovery_metadata": {
            "generator": "CIDE Stage 2",
            "generation_method": method,
            "condition_parse_status": (
                "llm_structured_candidate" if condition_ast and method == "ollama_structured_extraction"
                else "quote_validated_deterministic_candidate" if deterministic_ast_supported
                else "heuristic_hypothesis" if condition_ast
                else "evidence_discovery_only"
            ),
            "heuristic_condition_ast": condition_ast if method != "ollama_structured_extraction" else None,
            "condition_extraction_confidence": (
                "candidate_requires_review" if deterministic_ast_supported else confidence
            ),
            "draft_execution_scope": (
                "synthetic_development_only" if deterministic_ast_supported else "evidence_review_only"
            ),
            "disease_key": disease,
            "investigation_code": investigation["code"],
            "investigation_name": investigation["name"],
            "evidence_quote": quote,
            "source_reference": source_ref,
            "development_only": True,
            "synthetic_only": True,
            "patient_visible": False,
            "not_a_test_order": True,
        },
    }
    return candidate


def _ollama_extract_batch(
    *, base_url: str, model: str, candidates: list[dict[str, Any]],
    allowed_fields: set[str], timeout: int, num_predict: int = 512,
    diagnostics: dict[str, Any] | None = None,
) -> dict[int, dict[str, Any]]:
    """Extract conditions and retain explicit telemetry for every failure path."""
    diag = diagnostics if diagnostics is not None else {}
    call_started = time.monotonic()
    diag.setdefault("status", "started")
    diag["candidate_count"] = len(candidates)
    diag["candidate_codes"] = [str(c.get("code", "<unknown>")) for c in candidates]
    diag["timeout_seconds"] = timeout
    diag["num_predict"] = num_predict
    diag["candidate_outcomes"] = []

    schema = {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "candidate_index": {"type": "integer"},
                        "relevant": {"type": "boolean"},
                        "evidence_quote": {"type": "string"},
                        "patient_conditions": {"type": ["object", "null"]},
                        "interpretation": {"type": "string"},
                    },
                    "required": ["candidate_index", "relevant", "evidence_quote", "patient_conditions", "interpretation"],
                },
            }
        },
        "required": ["items"],
    }
    system = (
        "You extract research-only clinical investigation rules from supplied source passages. "
        "Do not add medical knowledge. Do not infer an age cutoff, threshold, sex, disease status, "
        "symptom, timing, or exclusion unless explicitly stated in the exact quoted passage. "
        "A test name or biomarker mention is NOT an indication by itself. Distinguish a test "
        "recommended/performed for a stated patient group from a biomarker used as a trial "
        "endpoint, an outcome variable, a figure/table label, a treatment-response measure, or "
        "background discussion. For those non-indication mentions set relevant=false. "
        "Return one item for each candidate_index. If the passage does not explicitly state "
        "who/when/why the investigation is indicated, set relevant=false or patient_conditions=null. "
        "patient_conditions must be a boolean AST using all/any or leaves with field, op, value. "
        "Allowed operators: eq, ne, in, gte, gt, lte, lt, present, missing. "
        "Use only these patient fields: " + ", ".join(sorted(allowed_fields)) + ". "
        "Every condition and every numeric threshold must be directly supported by evidence_quote. "
        "evidence_quote must be copied verbatim from that candidate's passage. Never make a test order."
    )
    payload_candidates = []
    for i, candidate in enumerate(candidates):
        meta = candidate["discovery_metadata"]
        payload_candidates.append({
            "candidate_index": i,
            "disease_key": meta["disease_key"],
            "investigation_code": meta["investigation_code"],
            "investigation_name": meta["investigation_name"],
            "source_passage": meta["evidence_quote"],
            "context_warning_flags": meta.get("context_warning_flags", []),
            "disease_scope": meta.get("disease_scope", "unknown"),
        })
    body = json.dumps({
        "model": model,
        "stream": False,
        "keep_alive": "10m",
        "format": schema,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps({"candidates": payload_candidates}, ensure_ascii=False)},
        ],
        "options": {"temperature": 0, "num_predict": num_predict},
    }).encode("utf-8")
    diag["request_bytes"] = len(body)
    req = urllib.request.Request(
        base_url.rstrip("/") + "/api/chat", data=body,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            response_body = response.read()
            diag["http_status"] = getattr(response, "status", 200)
        result = json.loads(response_body.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        error_body = ""
        try:
            error_body = exc.read(2000).decode("utf-8", errors="replace")
        except Exception:
            pass
        diag.update({
            "status": "http_error", "http_status": getattr(exc, "code", None),
            "error_type": type(exc).__name__, "error_message": str(exc)[:1200],
            "error_body": error_body[:2000],
            "elapsed_seconds": round(time.monotonic() - call_started, 3),
        })
        return {}
    except (OSError, TimeoutError, urllib.error.URLError) as exc:
        diag.update({
            "status": "request_error", "error_type": type(exc).__name__,
            "error_message": str(exc)[:1200],
            "elapsed_seconds": round(time.monotonic() - call_started, 3),
        })
        return {}
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as exc:
        diag.update({
            "status": "response_envelope_error", "error_type": type(exc).__name__,
            "error_message": str(exc)[:1200],
            "elapsed_seconds": round(time.monotonic() - call_started, 3),
        })
        return {}

    message = result.get("message") if isinstance(result, dict) else None
    content = message.get("content", "") if isinstance(message, dict) else ""
    diag["ollama_metrics"] = {
        key: result.get(key) for key in (
            "total_duration", "load_duration", "prompt_eval_count",
            "prompt_eval_duration", "eval_count", "eval_duration", "done_reason",
        ) if isinstance(result, dict) and key in result
    }
    diag["response_content_chars"] = len(content) if isinstance(content, str) else 0
    if not isinstance(content, str) or not content.strip():
        diag.update({
            "status": "empty_model_content", "thinking_chars": len(message.get("thinking", "")) if isinstance(message, dict) and isinstance(message.get("thinking"), str) else 0,
            "elapsed_seconds": round(time.monotonic() - call_started, 3),
        })
        return {}
    try:
        parsed = json.loads(content)
    except (json.JSONDecodeError, TypeError) as exc:
        diag.update({
            "status": "model_json_parse_error", "error_type": type(exc).__name__,
            "error_message": str(exc)[:1200], "response_preview": content[:3000],
            "elapsed_seconds": round(time.monotonic() - call_started, 3),
        })
        return {}

    accepted: dict[int, dict[str, Any]] = {}
    items = parsed.get("items", []) if isinstance(parsed, dict) else None
    if not isinstance(items, list):
        diag.update({
            "status": "structured_schema_mismatch", "parsed_top_level_type": type(parsed).__name__,
            "parsed_keys": list(parsed.keys())[:30] if isinstance(parsed, dict) else [],
            "elapsed_seconds": round(time.monotonic() - call_started, 3),
        })
        return accepted

    seen_indices: set[int] = set()
    outcomes: list[dict[str, Any]] = []
    for item in items:
        outcome: dict[str, Any] = {}
        if not isinstance(item, dict):
            outcome["status"] = "item_not_object"
            outcomes.append(outcome)
            continue
        idx = item.get("candidate_index")
        outcome["candidate_index"] = idx
        if isinstance(idx, bool) or not isinstance(idx, int) or idx < 0 or idx >= len(candidates):
            outcome["status"] = "invalid_candidate_index"
            outcomes.append(outcome)
            continue
        seen_indices.add(idx)
        outcome["candidate_code"] = candidates[idx].get("code", "<unknown>")
        if item.get("relevant") is not True:
            outcome["status"] = "model_marked_not_relevant"
            outcome["interpretation"] = str(item.get("interpretation") or "")[:500]
            outcomes.append(outcome)
            continue
        quote_out = item.get("evidence_quote")
        original_quote = candidates[idx]["discovery_metadata"]["evidence_quote"]
        if not isinstance(quote_out, str) or len(quote_out.strip()) < 20 or quote_out not in original_quote:
            outcome["status"] = "quote_missing_or_not_exact_substring"
            outcomes.append(outcome)
            continue
        ast = item.get("patient_conditions")
        if ast is None:
            outcome["status"] = "conditions_null"
            outcomes.append(outcome)
            continue
        if not validate_condition_ast(ast, allowed_fields):
            outcome["status"] = "condition_ast_schema_invalid"
            outcomes.append(outcome)
            continue
        if not _condition_fields_supported_by_quote(ast, quote_out):
            outcome["status"] = "condition_not_supported_by_exact_quote"
            outcomes.append(outcome)
            continue
        accepted[idx] = {
            "condition_ast": ast,
            "evidence_quote": quote_out,
            "interpretation": str(item.get("interpretation") or "")[:1000],
        }
        outcome["status"] = "accepted"
        outcomes.append(outcome)

    for idx, candidate in enumerate(candidates):
        if idx not in seen_indices:
            outcomes.append({
                "candidate_index": idx,
                "candidate_code": candidate.get("code", "<unknown>"),
                "status": "model_omitted_candidate",
            })
    status_counts = Counter(str(x.get("status")) for x in outcomes)
    diag.update({
        "status": "completed_with_accepts" if accepted else "completed_zero_accepts",
        "item_count": len(items), "accepted_count": len(accepted),
        "outcome_counts": dict(sorted(status_counts.items())),
        "candidate_outcomes": outcomes,
        "elapsed_seconds": round(time.monotonic() - call_started, 3),
    })
    return accepted


def _condition_fields_supported_by_quote(ast: Any, quote: str) -> bool:
    t = _normalise(quote)
    field_tokens = {
        "age": ("age", "adult", "years"),
        "sex": ("women", "men", "female", "male"),
        "bmi": ("bmi", "body mass index"),
        "systolic_bp": ("systolic", "sbp", "blood pressure"),
        "diastolic_bp": ("diastolic", "dbp", "blood pressure"),
        "fasting_glucose": ("glucose", "fpg", "fasting"),
        "hba1c": ("hba1c", "ha1c", "glycated haemoglobin", "glycated hemoglobin"),
        "creatinine": ("creatinine",),
        "triglycerides": ("triglyceride", "tg"),
        "hdl": ("hdl", "high density lipoprotein"),
        "ldl": ("ldl", "low density lipoprotein"),
        "alt": ("alt", "alanine aminotransferase"),
        "ast": ("ast", "aspartate aminotransferase"),
        "waist_circumference": ("waist",),
        "known_diabetes": ("diabetes",),
        "known_hypertension": ("hypertension", "blood pressure"),
        "known_ckd": ("kidney disease", "ckd", "renal"),
        "known_dyslipidemia": ("dyslip", "lipid", "cholesterol"),
        "known_cvd": ("cardiovascular", "cvd", "ascvd", "coronary"),
        "known_metabolic_syndrome": ("metabolic syndrome",),
        "known_liver_disease": ("masld", "mash", "nafld", "liver"),
        "smoking_status": ("smoking", "smoker", "tobacco"),
        "alcohol_use": ("alcohol", "drinking"),
        "physical_activity": ("physical activity", "exercise", "sedentary"),
        "waist_circumference": ("waist",),
        "weight": ("weight",),
        "height": ("height",),
    }
    def walk(node: Any) -> bool:
        if not isinstance(node, dict):
            return False
        if "all" in node or "any" in node:
            key = "all" if "all" in node else "any"
            return isinstance(node[key], list) and all(walk(x) for x in node[key])
        field = node.get("field")
        if not isinstance(field, str):
            return False
        tokens = field_tokens.get(field)
        if tokens is None:
            if field.startswith("symptom_"):
                symptom_aliases = {
                    "symptom_polyuria": ("polyuria", "frequent urination", "increased urination"),
                    "symptom_polydipsia": ("polydipsia", "excessive thirst", "increased thirst"),
                    "symptom_unintentional_weight_loss": ("unintentional weight loss", "unexplained weight loss"),
                    "symptom_fatigue": ("fatigue", "unusual tiredness"),
                    "symptom_blurred_vision": ("blurred vision",),
                    "symptom_headache": ("headache",),
                    "symptom_chest_pain": ("chest pain", "angina"),
                    "symptom_shortness_of_breath": ("shortness of breath", "dyspnoea", "dyspnea"),
                    "symptom_leg_swelling": ("leg swelling", "peripheral oedema", "peripheral edema"),
                    "symptom_reduced_urine_output": ("reduced urine output", "oliguria"),
                }
                aliases = symptom_aliases.get(field, ())
                return any(x in t for x in aliases)
            if field.startswith("has_verified_") or field.startswith("has_dated_verified_"):
                test_name = field.removeprefix("has_dated_verified_").removeprefix("has_verified_").replace("_", " ")
                has_test = test_name in t or any(x in t for x in ("hba1c", "creatinine", "urine albumin", "lipid profile", "potassium"))
                has_history_cue = any(x in t for x in ("previous test", "prior test", "previously tested", "previous result", "prior result", "last result", "latest result", "already tested", "test was performed"))
                return has_test and has_history_cue
            return False
        if not any(token in t for token in tokens):
            return False
        # Numeric thresholds must be present in the quoted source text. Do not
        # accept model-invented cut-offs merely because the field is mentioned.
        if node.get("op") in {"gte", "gt", "lte", "lt"}:
            numeric_value = float(node.get("value"))
            value_text = str(int(numeric_value)) if numeric_value.is_integer() else format(numeric_value, "g")
            if not re.search(r"(?<!\d)" + re.escape(value_text) + r"(?!\d)", t):
                return False
            if node.get("op") in {"gte", "gt"} and not re.search(
                r">=|≥|at least|or more|and above|above|greater than|exceeds?|over", t
            ):
                return False
            if node.get("op") in {"lte", "lt"} and not re.search(
                r"<=|≤|less than|below|under|lower than", t
            ):
                return False
        if field.startswith("known_") and node.get("op") == "eq" and isinstance(node.get("value"), bool):
            polarity = {
                "known_diabetes": (r"with (?:type [12] )?diabetes|diabetic patients", r"without diabetes|no known diabetes|non[- ]diabetic"),
                "known_hypertension": (r"with hypertension|hypertensive patients", r"without hypertension|no known hypertension"),
                "known_ckd": (r"with (?:chronic kidney disease|ckd)|people with kidney disease", r"without (?:chronic kidney disease|ckd)|no known ckd"),
                "known_dyslipidemia": (r"with dyslip\w*|with hyperlipid\w*", r"without dyslip\w*|no known dyslip\w*"),
                "known_cvd": (r"with (?:cvd|ascvd|cardiovascular disease|coronary artery disease)", r"without (?:cvd|ascvd|cardiovascular disease)|no known cvd"),
                "known_metabolic_syndrome": (r"with metabolic syndrome", r"without metabolic syndrome|no known metabolic syndrome"),
                "known_liver_disease": (r"with (?:masld|mash|nafld|fatty liver|liver disease)", r"without (?:masld|mash|nafld|fatty liver)|no known liver disease"),
            }
            yes_no = polarity.get(field)
            if yes_no:
                positive = bool(re.search(yes_no[0], t))
                negative = bool(re.search(yes_no[1], t))
                if node["value"] is True and (not positive or negative):
                    return False
                if node["value"] is False and (not negative or positive):
                    return False
        if node.get("op") == "in":
            values = node.get("value")
            if field == "sex" and isinstance(values, list):
                expected_words = {str(x).casefold() for x in values}
                if not (expected_words & {"male", "female", "women", "men"}) and not any(x in t for x in ("women", "men", "female", "male")):
                    return False
        return True
    return walk(ast)


def _merge_rule_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Merge exact duplicate statements only; keep distinct evidence snippets distinct.
    merged: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for item in candidates:
        meta = item["discovery_metadata"]
        patient_ast = (
            item.get("rule_conditions", {}).get("patient_conditions")
            if item.get("rule_conditions")
            else meta.get("heuristic_condition_ast")
        )
        statement_hash = str(meta.get("source_statement_sha256") or "")
        if not statement_hash:
            statement = str(meta.get("evidence_quote") or "")
            statement_hash = hashlib.sha256(statement.encode("utf-8")).hexdigest()
        key = (
            str(meta["disease_key"]),
            str(meta["investigation_code"]),
            _condition_signature(patient_ast),
            statement_hash,
        )
        if key not in merged:
            merged[key] = item
            continue

        target = merged[key]
        target["evidence_excerpt_ids"] = list(dict.fromkeys(
            target.get("evidence_excerpt_ids", []) + item.get("evidence_excerpt_ids", [])
        ))[:100]
        refs = target["discovery_metadata"].setdefault("additional_source_references", [])
        new_ref = meta.get("source_reference")
        if new_ref:
            signature = (
                new_ref.get("excerpt_id"), new_ref.get("source_code"),
                new_ref.get("page_reference"),
            )
            existing = {
                (x.get("excerpt_id"), x.get("source_code"), x.get("page_reference"))
                for x in refs if isinstance(x, dict)
            }
            primary = target["discovery_metadata"].get("source_reference") or {}
            primary_signature = (
                primary.get("excerpt_id"), primary.get("source_code"),
                primary.get("page_reference"),
            )
            if signature not in existing and signature != primary_signature:
                refs.append(new_ref)
        if len(refs) > 100:
            del refs[100:]
    return list(merged.values())


def _make_satisfying_context(ast: dict[str, Any]) -> dict[str, Any]:
    """Construct one deterministic synthetic context satisfying an AST."""
    ctx: dict[str, Any] = {}
    def walk(node: dict[str, Any]) -> None:
        if "all" in node:
            for child in node["all"]:
                walk(child)
        elif "any" in node:
            # Use the first branch; all generated rules are checked against at least one path.
            walk(node["any"][0])
        else:
            field, op = node["field"], node["op"]
            value = node.get("value")
            if op == "missing":
                ctx.pop(field, None)
            elif op == "present":
                ctx[field] = 1
            elif op == "eq":
                ctx[field] = value
            elif op == "ne":
                ctx[field] = False if value is not False else True
            elif op == "in":
                ctx[field] = value[0]
            elif op in {"gte", "gt", "lte", "lt"}:
                n = float(value)
                if op == "gte": n = n
                elif op == "gt": n += max(1.0, abs(n) * 0.01)
                elif op == "lte": n = n
                elif op == "lt": n -= max(1.0, abs(n) * 0.01)
                ctx[field] = n
    walk(ast)
    return ctx


def discover_rules(
    index: DevRagIndex,
    *,
    use_llm: bool = False,
    ollama_url: str = "http://127.0.0.1:11434",
    ollama_model: str = "qwen3.5:9b",
    ollama_timeout: int = 60,
    max_llm_calls: int = 100,
    min_statement_chars: int = 25,
    llm_batch_size: int = 1,
    llm_num_predict: int = 512,
) -> dict[str, Any]:
    started = time.time()
    evidence_discoveries: list[dict[str, Any]] = []
    generated: list[dict[str, Any]] = []
    stats = Counter()
    llm_calls = 0
    llm_candidates_accepted = 0
    llm_batches_with_zero_valid_items = 0
    llm_batch_diagnostics: list[dict[str, Any]] = []
    candidates_with_context_warnings = 0

    # One pass through all source passages. Combined regexes prevent the previous
    # O(sentences × tests × aliases) scan and make the 27k corpus practical.
    for record in index.records:
        text = str(record.get("text") or "")
        if len(text.strip()) < min_statement_chars:
            continue
        passage_diseases = _find_diseases(text)
        if not passage_diseases:
            continue
        mention_hits = _find_mentions(text)
        if not mention_hits:
            continue

        for investigation, start, end, alias in mention_hits:
            broad_statement = _statement_window(text, start, end, limit=5000)
            evidence_quote = _focused_statement_window(text, start, end, max_chars=640)
            if len(evidence_quote) < min_statement_chars:
                continue
            local_diseases = _find_diseases(evidence_quote)
            disease_scope = "local_context" if local_diseases else "passage_context"
            diseases = local_diseases or passage_diseases
            cue_present = _has_action_near_mention(evidence_quote, alias, max_distance=180)
            context_warning_flags = _context_warning_flags(evidence_quote)
            for disease, disease_terms in diseases.items():
                stats["mention_links"] += 1
                # A compact local window is required for a disease-specific candidate.
                # Multi-disease local windows remain discoveries, not executable candidates.
                local_disease_count = len(local_diseases)
                disease_unambiguous = disease_scope == "local_context" and local_disease_count == 1
                ast = extract_conditions(evidence_quote, disease) if cue_present and disease_unambiguous else None
                method = "deterministic_regex"
                confidence = "medium" if ast else "low"

                candidate = _rule_candidate(
                    disease, investigation, evidence_quote, record, ast, method, confidence
                )
                candidate["discovery_metadata"]["disease_terms_seen"] = disease_terms
                candidate["discovery_metadata"]["matched_investigation_alias"] = alias
                candidate["discovery_metadata"]["action_cue_detected"] = cue_present
                candidate["discovery_metadata"]["disease_scope"] = disease_scope
                candidate["discovery_metadata"]["disease_count_in_local_window"] = local_disease_count
                candidate["discovery_metadata"]["context_warning_flags"] = context_warning_flags
                candidate["discovery_metadata"]["broader_source_context"] = broad_statement[:1600]
                candidate["discovery_metadata"]["source_statement_sha256"] = hashlib.sha256(
                    evidence_quote.encode("utf-8")
                ).hexdigest()
                if context_warning_flags:
                    candidates_with_context_warnings += 1
                evidence_discoveries.append({
                    "disease_key": disease,
                    "investigation_code": investigation["code"],
                    "investigation_name": investigation["name"],
                    "investigation_kind": investigation["kind"],
                    "matched_alias": alias,
                    "excerpt_id": record.get("excerpt_id"),
                    "source_code": record.get("source_code"),
                    "source_title": record.get("source_title"),
                    "page_reference": record.get("page_reference"),
                    "source_review_status": record.get("source_review_status"),
                    "review_status": record.get("review_status"),
                    "rights_review_status": record.get("rights_review_status"),
                    "metadata_status": record.get("metadata_status"),
                    "statement": evidence_quote,
                    "broader_source_context": broad_statement[:1600],
                    "disease_scope": disease_scope,
                    "disease_count_in_local_window": local_disease_count,
                    "context_warning_flags": context_warning_flags,
                    "action_cue_detected": cue_present,
                    "condition_ast": ast,
                    "candidate_status": (
                        "action_statement_unparsed" if cue_present and disease_unambiguous and not ast
                        else "ambiguous_multi_disease_context" if cue_present and local_disease_count > 1
                        else "passage_context_discovery" if cue_present and not disease_unambiguous
                        else "mention_only"
                    ),
                })
                if cue_present and disease_unambiguous:
                    generated.append(candidate)
                    if ast:
                        stats["heuristic_condition_hypotheses"] += 1
                    else:
                        stats["action_statements_unparsed"] += 1
                elif cue_present:
                    stats["passage_context_action_mentions"] += 1
                    if local_disease_count > 1:
                        stats["ambiguous_multi_disease_context"] += 1
                else:
                    stats["mention_only"] += 1

    # Merge repeated statements only when the disease, investigation and exact
    # parsed condition AST agree. Provenance is retained across merged records.
    generated = _merge_rule_candidates(generated)

    # Optional local Qwen pass over unique, direct disease/test/action candidates.
    # Batch extraction cuts hundreds of per-passage calls down to a manageable
    # number and keeps the exact-source-quote check on each returned item.
    if use_llm and generated:
        if llm_batch_size < 1 or llm_batch_size > 6:
            raise ValueError("llm_batch_size must be between 1 and 6")
        if llm_num_predict < 64 or llm_num_predict > 4096:
            raise ValueError("llm_num_predict must be between 64 and 4096")
        for start_idx in range(0, len(generated), llm_batch_size):
            if llm_calls >= max_llm_calls:
                break
            batch = generated[start_idx:start_idx + llm_batch_size]
            batch_diag: dict[str, Any] = {"call_index": llm_calls + 1, "start_candidate_index": start_idx}
            extracted = _ollama_extract_batch(
                base_url=ollama_url,
                model=ollama_model,
                candidates=batch,
                allowed_fields=set(ALLOWED_CONTEXT_FIELDS),
                timeout=ollama_timeout,
                num_predict=llm_num_predict,
                diagnostics=batch_diag,
            )
            llm_calls += 1
            if "status" not in batch_diag:
                batch_diag["status"] = "extractor_returned_without_diagnostics"
            if "elapsed_seconds" not in batch_diag:
                batch_diag["elapsed_seconds"] = 0.0
            llm_batch_diagnostics.append(batch_diag)
            print(
                f"[CIDE-RULES] Ollama call {llm_calls}: {batch_diag.get('status')} "
                f"({batch_diag.get('elapsed_seconds', 0)}s; accepted={len(extracted)}/{len(batch)})",
                flush=True,
            )
            if not extracted:
                llm_batches_with_zero_valid_items += 1
            llm_candidates_accepted += len(extracted)
            for local_idx, result in extracted.items():
                rule = batch[local_idx]
                disease = rule["discovery_metadata"]["disease_key"]
                rule["rule_conditions"] = {
                    "disease_keys": [disease],
                    "patient_conditions": result["condition_ast"],
                }
                rule["discovery_metadata"]["generation_method"] = "ollama_structured_extraction"
                rule["discovery_metadata"]["condition_parse_status"] = "llm_structured_candidate"
                rule["discovery_metadata"]["condition_extraction_confidence"] = "candidate_requires_review"
                rule["discovery_metadata"]["draft_execution_scope"] = "synthetic_development_only"
                rule["discovery_metadata"]["heuristic_condition_ast"] = rule["discovery_metadata"].get("heuristic_condition_ast")
                rule["discovery_metadata"]["evidence_quote"] = result["evidence_quote"]
                rule["discovery_metadata"]["llm_interpretation"] = result["interpretation"]

    # Validate the final rule schema and exact evidence retrieval. Any failed rule
    # stays in candidates but is not written to the executable-rule file.
    executable: list[dict[str, Any]] = []
    invalid: list[dict[str, str]] = []
    for rule in generated:
        if not isinstance(rule.get("rule_conditions"), dict):
            continue
        valid, reason = validate_rule(rule)
        if not valid:
            invalid.append({"code": rule.get("code", "<unknown>"), "reason": reason})
            continue
        # Verify the rule has at least one exact, retrievable evidence passage.
        evidence, method, missing, ambiguous = index.retrieve_linked_evidence(
            rule, top_k=3, retrieval="tfidf"
        )
        if not evidence or missing or ambiguous:
            invalid.append({
                "code": rule["code"],
                "reason": "evidence_link_failed",
                "missing_excerpt_ids": missing,
                "ambiguous_excerpt_ids": ambiguous,
            })
            continue
        # Confirm a generated synthetic context can actually satisfy its AST.
        from app.dev_rag_stage1_evaluator import evaluate_condition_ast
        context = _make_satisfying_context(rule["rule_conditions"]["patient_conditions"])
        if not evaluate_condition_ast(rule["rule_conditions"]["patient_conditions"], context):
            invalid.append({"code": rule["code"], "reason": "synthetic_condition_self_check_failed"})
            continue
        rule["discovery_metadata"]["evidence_retrieval_method"] = method
        rule["discovery_metadata"]["synthetic_condition_self_check"] = "passed"
        rule["discovery_metadata"]["approval_status"] = "draft"
        executable.append(rule)

    disease_counts = Counter(x["disease_key"] for x in evidence_discoveries)
    executable_counts = Counter(x["discovery_metadata"]["disease_key"] for x in executable)
    elapsed = round(time.time() - started, 3)
    report = {
        "report_type": "onehealthnet_cide_rule_discovery",
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "development_only": True,
        "synthetic_only": True,
        "patient_visible": False,
        "not_a_clinical_recommendation": True,
        "not_a_test_order": True,
        "approval_status_changed": False,
        "database_written": False,
        "production_api_used": False,
        "index_document_count": len(index.records),
        "investigation_vocabulary_size": len(INVESTIGATION_LEXICON) + len(EXTRA_INVESTIGATION_LEXICON),
        "evidence_discovery_count": len(evidence_discoveries),
        "generated_rule_candidate_count": len(generated),
        "unresolved_rule_candidate_count": sum(1 for x in generated if not x.get("rule_conditions")),
        "heuristic_condition_hypothesis_count": stats["heuristic_condition_hypotheses"],
        "executable_draft_rule_count": len(executable),
        "synthetic_testable_draft_rule_count": len(executable),
        "draft_rule_execution_scope": "synthetic_local_development_only",
        "invalid_or_unlinked_rule_count": len(invalid),
        "llm_enabled": use_llm,
        "llm_model": ollama_model if use_llm else None,
        "llm_calls_attempted": llm_calls,
        "llm_candidates_accepted": llm_candidates_accepted,
        "llm_candidates_offered": min(len(generated), max_llm_calls * llm_batch_size) if use_llm else 0,
        "llm_batch_size": llm_batch_size if use_llm else None,
        "llm_num_predict": llm_num_predict if use_llm else None,
        "llm_batches_with_zero_valid_items": llm_batches_with_zero_valid_items,
        "llm_error_batch_count": sum(1 for x in llm_batch_diagnostics if str(x.get("status", "")).endswith("error") or x.get("status") in {"empty_model_content", "structured_schema_mismatch"}),
        "llm_batch_diagnostics": llm_batch_diagnostics,
        "disease_evidence_counts": dict(sorted(disease_counts.items())),
        "disease_executable_rule_counts": dict(sorted(executable_counts.items())),
        "mention_only_count": stats["mention_only"],
        "action_statements_unparsed_count": stats["action_statements_unparsed"],
        "passage_context_action_mentions_count": stats["passage_context_action_mentions"],
        "ambiguous_multi_disease_context_count": stats["ambiguous_multi_disease_context"],
        "evidence_associations_with_context_warning_flags_count": candidates_with_context_warnings,
        "invalid_rules": invalid[:500],
        "elapsed_seconds": elapsed,
        "limitations": [
            "This is automated research extraction, not clinical validation.",
            "A passage mentioning an investigation does not establish patient-specific eligibility.",
            "Only LLM ASTs or deterministic ASTs that pass exact-quote field-support and allow-list validation, rule-schema validation, exact linked-evidence retrieval and a synthetic self-check enter generated_executable_rules.json.",
            "Deterministic pattern-derived rules remain draft and synthetic-development-only; they are not clinical approvals, patient-specific indications or test orders.",
            "Rules remain draft and must never be promoted to production by this tool.",
            "Unknown patient context is not converted into a negative finding.",
            "LLM output is accepted only when its exact evidence quote is present in the supplied passage and its AST passes validation.",
            "Disease-specific candidates use a compact local quote around the investigation mention; broader source context is retained separately for review.",
            "Local windows containing multiple diseases are retained as ambiguous discoveries and are not submitted as disease-specific rule candidates.",
            "Trial, endpoint, outcome, and figure/table context flags are warnings for expert review, not evidence of an indication.",
            "Per-call LLM telemetry distinguishes request failures, malformed output, model rejections, quote failures, AST failures, and accepted candidates.",
            "Disease/test co-mentions outside a compact local window are retained as lower-confidence passage-context discoveries, not executable rules.",
        ],
        "outputs": [
            "evidence_discoveries.json",
            "generated_rule_candidates.json",
            "generated_executable_rules.json",
            "rules_combined.json",
            "rule_discovery_report.json",
        ],
    }
    return {
        "evidence_discoveries": evidence_discoveries,
        "generated_rule_candidates": generated,
        "generated_executable_rules": executable,
        "report": report,
    }


def _combine_rule_sets(base_rules: list[dict[str, Any]], generated_rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the original five rules and append generated rules by unique code."""
    combined: list[dict[str, Any]] = []
    seen: set[str] = set()
    for rule in [*base_rules, *generated_rules]:
        if not isinstance(rule, dict):
            continue
        code = rule.get("code")
        if not isinstance(code, str) or not code.strip() or code in seen:
            continue
        seen.add(code)
        combined.append(rule)
    return combined


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def build(index_dir: str | Path, output_dir: str | Path, *, use_llm: bool,
          ollama_url: str, ollama_model: str, ollama_timeout: int,
          max_llm_calls: int, llm_batch_size: int = 1,
          llm_num_predict: int = 512) -> dict[str, Any]:
    index_path = Path(index_dir).expanduser().resolve()
    out = Path(output_dir).expanduser().resolve()
    print("[CIDE-RULES] Loading and validating the full local index...", flush=True)
    index = DevRagIndex.load(index_path)
    print(f"[CIDE-RULES] Loaded {len(index.records):,} passages.", flush=True)
    print("[CIDE-RULES] Mining disease/investigation statements...", flush=True)
    result = discover_rules(
        index, use_llm=use_llm, ollama_url=ollama_url,
        ollama_model=ollama_model, ollama_timeout=ollama_timeout,
        max_llm_calls=max_llm_calls, llm_batch_size=llm_batch_size,
        llm_num_predict=llm_num_predict,
    )
    _write_json(out / "evidence_discoveries.json", result["evidence_discoveries"])
    _write_json(out / "generated_rule_candidates.json", result["generated_rule_candidates"])
    _write_json(out / "generated_executable_rules.json", result["generated_executable_rules"])
    base_rules_path = index_path / "rules.json"
    base_rules = load_rules(base_rules_path) if base_rules_path.is_file() else []
    combined_rules = _combine_rule_sets(base_rules, result["generated_executable_rules"])
    result["report"]["base_rule_count"] = len(base_rules)
    result["report"]["combined_rule_count"] = len(combined_rules)
    _write_json(out / "rules_combined.json", combined_rules)
    _write_json(out / "rule_discovery_report.json", result["report"])
    print(json.dumps(result["report"], ensure_ascii=False, indent=2), flush=True)
    return result["report"]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mine local OneHealthNet evidence into draft investigation rules.")
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("build", help="Build an evidence and rule discovery package.")
    cmd.add_argument("--index-dir", required=True)
    cmd.add_argument("--output-dir", required=True)
    cmd.add_argument("--llm", action="store_true", help="Use local Ollama for structured condition extraction.")
    cmd.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    cmd.add_argument("--ollama-model", default="qwen3.5:9b")
    cmd.add_argument("--ollama-timeout", type=int, default=60)
    cmd.add_argument("--max-llm-calls", type=int, default=100, help="Maximum local Ollama calls.")
    cmd.add_argument("--llm-batch-size", type=int, default=1, help="Candidates per Ollama call (1 is safest for a local 9B model; max 6).")
    cmd.add_argument("--llm-num-predict", type=int, default=512, help="Maximum generated tokens per Ollama call (64-4096).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        report = build(
            args.index_dir, args.output_dir, use_llm=args.llm,
            ollama_url=args.ollama_url, ollama_model=args.ollama_model,
            ollama_timeout=args.ollama_timeout, max_llm_calls=args.max_llm_calls,
            llm_batch_size=args.llm_batch_size, llm_num_predict=args.llm_num_predict,
        )
        return 0 if report["index_document_count"] > 0 else 1
    except (DevRagError, OSError, ValueError, RuntimeError) as exc:
        print(f"[CIDE-RULES] ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
