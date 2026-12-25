"""Local, review-first extraction of numeric health values from PDFs and images.

The parser proposes assessment values only. A signed-in user must review and
explicitly apply selected values; this module never creates clinical orders.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Callable

import pdfplumber

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    Image = None
    HAS_PIL = False

try:
    import pytesseract
    HAS_OCR = HAS_PIL
except ImportError:
    pytesseract = None
    HAS_OCR = False

try:
    from pdf2image import convert_from_bytes
    HAS_PDF2IMAGE = True
except ImportError:
    convert_from_bytes = None
    HAS_PDF2IMAGE = False


@dataclass
class ExtractionResult:
    extracted: dict = field(default_factory=dict)
    matched_lines: dict = field(default_factory=dict)
    field_details: dict = field(default_factory=dict)
    date_mentions: list[str] = field(default_factory=list)
    raw_text_preview: str = ""
    used_ocr: bool = False
    warning: str | None = None


FIELD_PATTERNS: dict[str, tuple[list[str], tuple[float, float]]] = {
    "fasting_glucose": (["fasting glucose", "fasting plasma glucose", "fasting blood sugar", "fasting plasma sugar", "glucose fasting", r"\bfbs\b"], (40, 500)),
    "hba1c": (["hba1c", "hb a1c", "glycated hemoglobin", "glycohemoglobin", r"\ba1c\b"], (3, 18)),
    "total_cholesterol": (["total cholesterol", "cholesterol, total", r"\bcholesterol total\b", r"\btc\b"], (80, 500)),
    "hdl": (["hdl cholesterol", "hdl-c", r"\bhdl\b"], (10, 150)),
    "ldl": (["ldl cholesterol", "ldl-c", r"\bldl\b"], (20, 400)),
    "triglycerides": (["triglycerides", r"\btg\b"], (20, 1000)),
    "creatinine": (["serum creatinine", r"\bcreatinine\b"], (0.1, 15)),
    "blood_urea_nitrogen": (["blood urea nitrogen", r"\bbun\b", "urea nitrogen"], (2, 150)),
    "albumin": (["serum albumin", r"\balbumin\b"], (1, 6)),
    "total_bilirubin": (["total bilirubin", r"\bbilirubin\b"], (0.1, 5)),
    "alt": ([r"\balt\b", r"\bsgpt\b", "alanine aminotransferase"], (2, 300)),
    "ast": ([r"\bast\b", r"\bsgot\b", "aspartate aminotransferase"], (2, 300)),
    "ggt": ([r"\bggt\b", "gamma gt", "gamma-glutamyl"], (2, 400)),
    "alp": ([r"\balp\b", "alkaline phosphatase"], (10, 400)),
    "hs_crp": (["hs-crp", "hscrp", "c-reactive protein", r"\bcrp\b"], (0.01, 30)),
    "insulin": ([r"\binsulin\b"], (0.5, 150)),
    "urine_albumin_creatinine_ratio": (["urine acr", "albumin.creatinine ratio", r"\buacr\b", r"\bacr\b"], (0, 2000)),
    "wbc": (["white blood cell", "wbc count", r"\bwbc\b", "leukocyte"], (1, 30)),
    "hemoglobin": ([r"hemoglobin(?!\s*a1c)", r"\bhgb\b", r"\bhb\b(?!\s*a1c)"], (5, 22)),
    "platelet": (["platelet count", r"\bplatelets?\b", r"\bplt\b"], (20, 800)),
    "neutrophil_pct": (["neutrophils?", r"\bneut\b"], (10, 90)),
    "lymphocyte_pct": (["lymphocytes?", r"\blymph\b"], (5, 70)),
    "total_protein": (["total protein"], (4, 10)),
    "calcium": ([r"\bcalcium\b"], (6, 13)),
    "sodium": ([r"\bsodium\b", r"\bna\+?\b"], (120, 160)),
    "potassium": ([r"\bpotassium\b", r"\bk\+\b"], (2, 7)),
    "chloride": ([r"\bchloride\b", r"\bcl\b"], (80, 120)),
    "bicarbonate": (["bicarbonate", r"\bco2\b", "carbon dioxide"], (10, 40)),
    "phosphorus": ([r"\bphosphorus\b", r"\bphosphate\b"], (1, 8)),
    "uric_acid": (["uric acid"], (1, 15)),
    "iron": ([r"\biron\b"], (10, 300)),
    "globulin": ([r"\bglobulin\b"], (1, 6)),
    "creatine_kinase": (["creatine kinase", r"\bck\b", r"\bcpk\b"], (10, 2000)),
    "lactate_dehydrogenase": (["lactate dehydrogenase", r"\bldh\b"], (50, 800)),
    "osmolality": ([r"\bosmolality\b"], (240, 340)),
    "weight": ([r"\bweight\b", r"\bwt\.?\b"], (20, 300)),
    "height": ([r"\bheight\b", r"\bht\.?\b"], (100, 230)),
    "bmi": ([r"\bbmi\b", "body mass index"], (10, 70)),
    "waist_circumference": (["waist circumference", r"\bwaist\b"], (40, 200)),
    "pulse_rate": (["pulse rate", r"\bpulse\b", "heart rate"], (30, 200)),
}

EXPECTED_UNITS = {
    "fasting_glucose": "mg/dL", "hba1c": "%", "total_cholesterol": "mg/dL",
    "hdl": "mg/dL", "ldl": "mg/dL", "triglycerides": "mg/dL",
    "creatinine": "mg/dL", "blood_urea_nitrogen": "mg/dL", "albumin": "g/dL",
    "total_bilirubin": "mg/dL", "alt": "U/L", "ast": "U/L", "ggt": "U/L",
    "alp": "U/L", "hs_crp": "mg/L", "insulin": "µU/mL",
    "urine_albumin_creatinine_ratio": "mg/g", "wbc": "10³/µL",
    "hemoglobin": "g/dL", "platelet": "10³/µL", "neutrophil_pct": "%",
    "lymphocyte_pct": "%", "total_protein": "g/dL", "calcium": "mg/dL",
    "sodium": "mmol/L", "potassium": "mmol/L", "chloride": "mmol/L",
    "bicarbonate": "mmol/L", "phosphorus": "mg/dL", "uric_acid": "mg/dL",
    "iron": "µg/dL", "globulin": "g/dL", "creatine_kinase": "IU/L",
    "lactate_dehydrogenase": "IU/L", "osmolality": "mmol/kg", "weight": "kg",
    "height": "cm", "bmi": "kg/m²", "waist_circumference": "cm", "pulse_rate": "bpm",
}

UNIT_RE = re.compile(
    r"(?<![A-Za-z])(?:10\s*\^\s*9\s*/\s*l|10\s*\^\s*3\s*/\s*(?:u|µ|μ)l|"
    r"k\s*/\s*(?:u|µ|μ)l|mmol\s*/\s*mol|mmol\s*/\s*l|"
    r"mg\s*/\s*dl|mg\s*/\s*g|mg\s*/\s*mmol|mg\s*/\s*l|"
    r"µmol\s*/\s*l|μmol\s*/\s*l|umol\s*/\s*l|g\s*/\s*dl|g\s*/\s*l|"
    r"iu\s*/\s*l|u\s*/\s*l|iu\s*/\s*ml|µu\s*/\s*ml|μu\s*/\s*ml|u\s*/\s*ml|"
    r"ug\s*/\s*dl|µg\s*/\s*dl|μg\s*/\s*dl|kg\s*/\s*m(?:²|2)|"
    r"meq\s*/\s*l|mm\s*hg|bpm|lbs?|cm|kg|m|%|inches|inch)(?![A-Za-z])",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(r"-?\d+(?:[.,]\d+)?")
DATE_PATTERNS = [
    re.compile(r"\b\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\b"),
    re.compile(r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b"),
    re.compile(r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}\b", re.IGNORECASE),
]

DIRECT_UNITS = {
    "fasting_glucose": {"mg/dl"}, "hba1c": {"%"},
    "total_cholesterol": {"mg/dl"}, "hdl": {"mg/dl"}, "ldl": {"mg/dl"},
    "triglycerides": {"mg/dl"}, "creatinine": {"mg/dl"},
    "blood_urea_nitrogen": {"mg/dl"}, "albumin": {"g/dl"},
    "total_bilirubin": {"mg/dl"}, "alt": {"u/l"}, "ast": {"u/l"},
    "ggt": {"u/l"}, "alp": {"u/l"}, "hs_crp": {"mg/l"},
    "insulin": {"u/ml"}, "urine_albumin_creatinine_ratio": {"mg/g"},
    "wbc": {"10^3/ul"}, "hemoglobin": {"g/dl"}, "platelet": {"10^3/ul"},
    "neutrophil_pct": {"%"}, "lymphocyte_pct": {"%"}, "total_protein": {"g/dl"},
    "calcium": {"mg/dl"}, "sodium": {"mmol/l"}, "potassium": {"mmol/l"},
    "chloride": {"mmol/l"}, "bicarbonate": {"mmol/l"}, "phosphorus": {"mg/dl"},
    "uric_acid": {"mg/dl"}, "iron": {"ug/dl"}, "globulin": {"g/dl"},
    "creatine_kinase": {"u/l"}, "lactate_dehydrogenase": {"u/l"},
    "osmolality": {"mmol/kg"}, "weight": {"kg"}, "height": {"cm"},
    "bmi": {"kg/m2"}, "waist_circumference": {"cm"}, "pulse_rate": {"bpm"},
}

CONVERSIONS: dict[str, dict[str, Callable[[float], float]]] = {
    "fasting_glucose": {"mmol/l": lambda value: value * 18.0182},
    "hba1c": {"mmol/mol": lambda value: value * 0.09148 + 2.152},
    "total_cholesterol": {"mmol/l": lambda value: value * 38.67},
    "hdl": {"mmol/l": lambda value: value * 38.67},
    "ldl": {"mmol/l": lambda value: value * 38.67},
    "triglycerides": {"mmol/l": lambda value: value * 88.57},
    "creatinine": {"umol/l": lambda value: value / 88.4},
    "albumin": {"g/l": lambda value: value / 10},
    "total_bilirubin": {"umol/l": lambda value: value / 17.1},
    "urine_albumin_creatinine_ratio": {"mg/mmol": lambda value: value * 8.84},
    "hemoglobin": {"g/l": lambda value: value / 10},
    "weight": {"lb": lambda value: value * 0.45359237},
    "height": {"m": lambda value: value * 100},
    "waist_circumference": {"in": lambda value: value * 2.54},
    "wbc": {"10^9/l": lambda value: value, "k/ul": lambda value: value},
    "platelet": {"10^9/l": lambda value: value, "k/ul": lambda value: value},
    "calcium": {"mmol/l": lambda value: value * 4.008},
    "sodium": {"meq/l": lambda value: value},
    "potassium": {"meq/l": lambda value: value},
    "chloride": {"meq/l": lambda value: value},
    "bicarbonate": {"meq/l": lambda value: value},
    "alt": {"iu/l": lambda value: value}, "ast": {"iu/l": lambda value: value},
    "ggt": {"iu/l": lambda value: value}, "alp": {"iu/l": lambda value: value},
    "creatine_kinase": {"iu/l": lambda value: value},
    "lactate_dehydrogenase": {"iu/l": lambda value: value},
}


def _canonical_unit(value: str | None) -> str | None:
    if not value:
        return None
    token = value.strip().casefold().replace("μ", "u").replace("µ", "u")
    token = token.replace("³", "3").replace("²", "2")
    token = re.sub(r"\s+", "", token)
    token = token.replace("iu/l", "u/l").replace("iu/ml", "u/ml")
    if token == "lbs":
        token = "lb"
    if token in {"percent"}:
        return "%"
    if token in {"inch", "inches"}:
        return "in"
    return token


def _reported_unit(line: str, position: int) -> str | None:
    tail = line[position:position + 48]
    match = UNIT_RE.search(tail) or UNIT_RE.search(line)
    return match.group(0) if match else None


def _convert_value(field_name: str, value: float, reported_unit: str | None):
    if not reported_unit:
        return value, "not_detected"
    unit = _canonical_unit(reported_unit)
    if unit in DIRECT_UNITS.get(field_name, set()):
        return value, "matched"
    conversion = CONVERSIONS.get(field_name, {}).get(unit)
    if conversion:
        return conversion(value), "converted"
    return None, "unsupported"


def _looks_scanned(text: str) -> bool:
    stripped = text.strip()
    return len(stripped) < 40 or sum(character.isalnum() for character in stripped) < 25


def extract_text(file_bytes: bytes, filename: str) -> tuple[str, bool]:
    """Return text and whether local OCR was used."""
    lower = (filename or "").lower()
    if lower.endswith(".pdf"):
        if b"%PDF-" not in file_bytes[:1024]:
            raise ValueError("The uploaded file does not have a valid PDF header.")
        parts = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            if len(pdf.pages) > 80:
                raise ValueError("This PDF contains more than 80 pages. Split it into smaller reports and try again.")
            for page_number, page in enumerate(pdf.pages, start=1):
                page_text = page.extract_text(layout=True) or page.extract_text() or ""
                if page_text.strip():
                    parts.append(f"[Document page {page_number}]\n{page_text}")
        text = "\n".join(parts)
        if not _looks_scanned(text):
            return text, False
        if HAS_OCR and HAS_PDF2IMAGE:
            try:
                images = convert_from_bytes(file_bytes)
                ocr_text = "\n".join(
                    f"[OCR page {page_number}]\n{pytesseract.image_to_string(image)}"
                    for page_number, image in enumerate(images, start=1)
                )
                if ocr_text.strip():
                    return ocr_text, True
            except Exception as exc:
                raise RuntimeError("Scanned PDF rendering failed. Check the local Tesseract and Poppler installations.") from exc
        return text, False

    if lower.endswith((".png", ".jpg", ".jpeg", ".webp")):
        if not HAS_PIL:
            raise RuntimeError("Image validation is unavailable because Pillow is not installed.")
        try:
            image = Image.open(io.BytesIO(file_bytes))
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > 25_000_000:
                raise ValueError("The image dimensions exceed the supported 25-megapixel limit.")
            image.verify()
            image = Image.open(io.BytesIO(file_bytes))
        except Exception as exc:
            raise ValueError("The uploaded image could not be decoded.") from exc
        if not HAS_OCR:
            return "", False
        return pytesseract.image_to_string(image), True

    raise ValueError("Unsupported file extension.")


def _candidate_number(line: str, label_end: int):
    tail = line[label_end:]
    marker = re.search(r"\b(?:result|value|observed|measured|reading)\b\s*[:=]?\s*", tail, re.IGNORECASE)
    search_tail = tail[marker.end():] if marker else tail
    match = NUMBER_RE.search(search_tail)
    if not match:
        return None, None
    prefix = search_tail[:match.start()]
    if not marker and re.search(r"\b(?:reference|ref\.?|normal|range)\b", prefix, re.IGNORECASE):
        return None, None
    try:
        value = float(match.group(0).replace(",", "."))
    except ValueError:
        return None, None
    return value, label_end + (marker.end() if marker else 0) + match.end()


def _blood_pressure_candidates(text: str) -> list[dict]:
    """Collect explicitly labelled or mmHg-qualified BP pairs line by line."""
    candidates = []
    for line_index, line in enumerate((text or "").splitlines()):
        match = re.search(
            r"\b(?:bp|blood pressure)\b\s*[:=]?\s*(\d{2,3})\s*/\s*(\d{2,3})",
            line, re.IGNORECASE,
        )
        if not match:
            match = re.search(
                r"(\d{2,3})\s*/\s*(\d{2,3})\s*mm\s*hg\b",
                line, re.IGNORECASE,
            )
        if not match:
            continue
        systolic, diastolic = int(match.group(1)), int(match.group(2))
        if 70 <= systolic <= 250 and 40 <= diastolic <= 150 and systolic > diastolic:
            candidates.append({
                "systolic_bp": float(systolic),
                "diastolic_bp": float(diastolic),
                "source_line": line.strip()[:500],
                "line_index": line_index,
            })
    return candidates


def parse_blood_pressure(text: str) -> dict:
    """Return a BP pair only when distinct candidate readings are unambiguous."""
    candidates = _blood_pressure_candidates(text)
    distinct = {(row["systolic_bp"], row["diastolic_bp"]) for row in candidates}
    if len(distinct) != 1:
        return {}
    systolic, diastolic = next(iter(distinct))
    return {"systolic_bp": systolic, "diastolic_bp": diastolic}


def parse_medical_values_detailed(text: str) -> tuple[dict, dict, dict]:
    extracted, matched_lines, details = {}, {}, {}
    lines = text.splitlines()
    page_by_line = {}
    current_page = None
    for line_index, line in enumerate(lines):
        page_marker = re.match(r"\s*\[(Document|OCR) page (\d+)\]\s*$", line, re.IGNORECASE)
        if page_marker:
            kind = "PDF" if page_marker.group(1).lower() == "document" else "OCR"
            current_page = f"{kind} page {page_marker.group(2)}"
        else:
            page_by_line[line_index] = current_page

    for field_name, (patterns, (minimum, maximum)) in FIELD_PATTERNS.items():
        candidates = []
        seen_lines = set()
        for pattern in patterns:
            label_re = re.compile(pattern, re.IGNORECASE)
            for line_index, line in enumerate(lines):
                if line_index in seen_lines:
                    continue
                label = label_re.search(line)
                if not label:
                    continue
                value, number_end = _candidate_number(line, label.end())
                if value is None:
                    continue
                seen_lines.add(line_index)
                unit = _reported_unit(line, number_end)
                converted, unit_status = _convert_value(field_name, value, unit)
                if converted is not None and not (minimum <= converted <= maximum):
                    continue
                candidates.append({
                    "raw_value": value,
                    "value": round(float(converted), 4) if converted is not None else None,
                    "reported_unit": unit,
                    "unit_status": unit_status,
                    "source_line": line.strip()[:500],
                    "page_reference": page_by_line.get(line_index),
                })
        if not candidates:
            continue

        usable = [item for item in candidates if item["value"] is not None]
        distinct_values = {item["value"] for item in usable}
        candidate_lines = [item["source_line"] for item in candidates[:5]]
        if len(distinct_values) > 1:
            details[field_name] = {
                "reported_unit": None,
                "expected_unit": EXPECTED_UNITS.get(field_name, ""),
                "unit_status": "ambiguous",
                "candidate_count": len(candidates),
                "candidate_values": [
                    {"value": item["value"], "reported_unit": item["reported_unit"],
                     "page_reference": item["page_reference"], "source_line": item["source_line"]}
                    for item in candidates[:5]
                ],
                "source_line": "Multiple different candidate values were found; enter the correct current result manually.",
                "page_reference": None,
                "review_required": True,
            }
            continue

        selected = usable[0] if usable else candidates[0]
        details[field_name] = {
            "reported_unit": selected["reported_unit"],
            "expected_unit": EXPECTED_UNITS.get(field_name, ""),
            "unit_status": selected["unit_status"],
            "candidate_count": len(candidates),
            "candidate_values": [
                {"value": item["value"], "reported_unit": item["reported_unit"],
                 "page_reference": item["page_reference"], "source_line": item["source_line"]}
                for item in candidates[:5]
            ] if len(candidates) > 1 else [],
            "source_line": selected["source_line"],
            "page_reference": selected["page_reference"],
            "review_required": selected["unit_status"] in {"not_detected", "unsupported"} or len(candidates) > 1,
        }
        if selected["value"] is not None:
            extracted[field_name] = selected["value"]
            matched_lines[field_name] = selected["source_line"]

    bp_candidates = _blood_pressure_candidates(text)
    bp_distinct = {(row["systolic_bp"], row["diastolic_bp"]) for row in bp_candidates}
    if len(bp_distinct) > 1:
        for key, column in (("systolic_bp", 0), ("diastolic_bp", 1)):
            details[key] = {
                "reported_unit": "mmHg", "expected_unit": "mmHg", "unit_status": "ambiguous",
                "candidate_count": len(bp_candidates),
                "candidate_values": [
                    {"value": row[key], "reported_unit": "mmHg",
                     "page_reference": page_by_line.get(row["line_index"]),
                     "source_line": row["source_line"]}
                    for row in bp_candidates[:5]
                ],
                "source_line": "Multiple different blood-pressure readings were found; confirm the current reading manually.",
                "page_reference": None, "review_required": True,
            }
    elif len(bp_distinct) == 1:
        selected_bp = bp_candidates[0]
        for key in ("systolic_bp", "diastolic_bp"):
            value = selected_bp[key]
            extracted[key] = value
            matched_lines[key] = selected_bp["source_line"]
            details[key] = {
                "reported_unit": "mmHg", "expected_unit": "mmHg", "unit_status": "matched",
                "candidate_count": len(bp_candidates),
                "candidate_values": [], "source_line": matched_lines[key],
                "page_reference": page_by_line.get(selected_bp["line_index"]),
                "review_required": False,
            }
    return extracted, matched_lines, details


def parse_medical_values(text: str) -> tuple[dict, dict]:
    """Compatibility wrapper preserving the previous two-value return shape."""
    extracted, matched_lines, _details = parse_medical_values_detailed(text)
    return extracted, matched_lines


def extract_date_mentions(text: str) -> list[str]:
    found, seen = [], set()
    for pattern in DATE_PATTERNS:
        for match in pattern.finditer(text or ""):
            value = match.group(0).strip()
            if value.casefold() not in seen:
                seen.add(value.casefold())
                found.append(value)
    return found[:10]


def extract_from_upload(file_bytes: bytes, filename: str) -> ExtractionResult:
    allowed = (".pdf", ".png", ".jpg", ".jpeg", ".webp")
    lower = (filename or "").lower()
    if not lower.endswith(allowed):
        return ExtractionResult(warning=f"Unsupported file type. Please upload one of: {', '.join(allowed)}")
    if not file_bytes:
        return ExtractionResult(warning="The uploaded file is empty.")
    try:
        text, used_ocr = extract_text(file_bytes, filename)
    except (ValueError, RuntimeError) as exc:
        return ExtractionResult(warning=str(exc))
    except Exception:
        return ExtractionResult(warning="The document could not be read. Try another copy or enter values manually.")
    if not text.strip():
        message = "No readable text was found in this document."
        if lower.endswith(".pdf") and not (HAS_OCR and HAS_PDF2IMAGE):
            message += " For a scanned PDF, install Tesseract OCR and Poppler on the local server."
        elif not HAS_OCR:
            message += " Local OCR is not installed for image-only files."
        return ExtractionResult(warning=message, used_ocr=used_ocr)
    extracted, matched_lines, field_details = parse_medical_values_detailed(text)
    warning = None
    if not extracted:
        warning = "No supported numeric values could be matched. Nothing was applied to the assessment."
    elif any(item.get("review_required") for item in field_details.values()):
        warning = "Some values have missing units or multiple possible results. Verify the original report before selecting them."
    return ExtractionResult(
        extracted=extracted,
        matched_lines=matched_lines,
        field_details=field_details,
        date_mentions=extract_date_mentions(text),
        raw_text_preview=text.strip()[:600],
        used_ocr=used_ocr,
        warning=warning,
    )
