"""
Extracts recognizable health values (labs, vitals, body measurements) from an
uploaded prescription or lab-report file (PDF or photo) and maps them onto
the same field names used by HealthInput / feature_names.json.

Pipeline:
  1. Get raw text out of the file.
     - PDF: try pdfplumber's text layer first (works for anything exported
       digitally from an EMR/lab system). If that yields almost nothing
       (a scanned PDF with no text layer), rasterize each page and OCR it.
     - Image (png/jpg/jpeg/webp): OCR directly.
  2. Run a library of (field -> [label patterns]) regexes over the text and
     pull out the first plausible numeric value near each recognized label.
  3. Return matches only for values that fall within a sane physiological
     range for that field, so OCR noise doesn't silently inject garbage
     into the assessment form — everything is also shown to the user for
     confirmation/edit before it's applied, never auto-submitted blind.

OCR is optional: if pytesseract/pdf2image or the Tesseract binary aren't
installed, PDF text-layer extraction still works fine on its own (most lab
PDFs have a real text layer); only scanned-image OCR is unavailable.
"""

import io
import re
from dataclasses import dataclass, field

import pdfplumber

try:
    import pytesseract
    from PIL import Image

    HAS_OCR = True
except ImportError:
    HAS_OCR = False

try:
    from pdf2image import convert_from_bytes

    HAS_PDF2IMAGE = True
except ImportError:
    HAS_PDF2IMAGE = False


@dataclass
class ExtractionResult:
    extracted: dict = field(default_factory=dict)
    matched_lines: dict = field(default_factory=dict)  # field -> the raw text line it came from
    raw_text_preview: str = ""
    used_ocr: bool = False
    warning: str | None = None


# field -> (list of label patterns to search for, plausible (min, max) range)
FIELD_PATTERNS: dict[str, tuple[list[str], tuple[float, float]]] = {
    "fasting_glucose": (["fasting glucose", r"\bfbs\b", "fasting blood sugar", "glucose fasting", r"\bglucose\b"], (40, 500)),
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
    "hemoglobin": (["hemoglobin(?!\\s*a1c)", r"\bhgb\b", r"\bhb\b(?!\s*a1c)"], (5, 22)),
    "platelet": (["platelet count", r"\bplatelets?\b", r"\bplt\b"], (20, 800)),
    "neutrophil_pct": (["neutrophils?", r"\bneut\b"], (10, 90)),
    "lymphocyte_pct": (["lymphocytes?", r"\blymph\b"], (5, 70)),
    "total_protein": (["total protein"], (4, 10)),
    "calcium": ([r"\bcalcium\b", r"\bca\b"], (6, 13)),
    "sodium": ([r"\bsodium\b", r"\bna\+?\b"], (120, 160)),
    "potassium": ([r"\bpotassium\b", r"\bk\+\b"], (2, 7)),
    "chloride": ([r"\bchloride\b", r"\bcl\b"], (80, 120)),
    "bicarbonate": (["bicarbonate", r"\bco2\b", "carbon dioxide"], (10, 40)),
    "phosphorus": ([r"\bphosphorus\b", r"\bphosphate\b"], (1, 8)),
    "uric_acid": (["uric acid"], (1, 15)),
    "iron": ([r"\biron\b", r"\bfe\b"], (10, 300)),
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

NUMBER_RE = r"(-?\d+\.?\d*)"


def _looks_scanned(text: str) -> bool:
    """Heuristic: a real text layer usually has plenty of alphanumeric content."""
    stripped = text.strip()
    return len(stripped) < 40


def extract_text(file_bytes: bytes, filename: str) -> tuple[str, bool]:
    """Returns (text, used_ocr)."""
    lower = filename.lower()

    if lower.endswith(".pdf"):
        text_parts = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                text_parts.append(page_text)
        text = "\n".join(text_parts)

        if not _looks_scanned(text):
            return text, False

        if HAS_OCR and HAS_PDF2IMAGE:
            images = convert_from_bytes(file_bytes)
            ocr_text = "\n".join(pytesseract.image_to_string(img) for img in images)
            return ocr_text, True

        return text, False  # best effort — no OCR available

    # Treat anything else as an image
    if HAS_OCR:
        image = Image.open(io.BytesIO(file_bytes))
        return pytesseract.image_to_string(image), True

    return "", False


def parse_blood_pressure(text: str) -> dict:
    """Matches patterns like '128/82 mmHg' or 'BP: 130/85'."""
    match = re.search(r"(?:bp|blood pressure)?\D{0,15}?(\d{2,3})\s*/\s*(\d{2,3})", text, re.IGNORECASE)
    result = {}
    if match:
        sbp, dbp = int(match.group(1)), int(match.group(2))
        if 70 <= sbp <= 250 and 40 <= dbp <= 150 and sbp > dbp:
            result["systolic_bp"] = float(sbp)
            result["diastolic_bp"] = float(dbp)
    return result


def parse_medical_values(text: str) -> tuple[dict, dict]:
    """Returns (extracted values, matched source line per field)."""
    extracted: dict = {}
    matched_lines: dict = {}
    lines = text.splitlines()

    for field_name, (patterns, (lo, hi)) in FIELD_PATTERNS.items():
        for pattern in patterns:
            label_re = re.compile(pattern, re.IGNORECASE)
            found = False
            for line in lines:
                label_match = label_re.search(line)
                if not label_match:
                    continue
                # look for a number reasonably close to the label on the same line
                num_match = re.search(NUMBER_RE, line[label_match.end():])
                if not num_match:
                    num_match = re.search(NUMBER_RE, line)
                if not num_match:
                    continue
                try:
                    value = float(num_match.group(1))
                except ValueError:
                    continue
                if lo <= value <= hi:
                    extracted[field_name] = value
                    matched_lines[field_name] = line.strip()
                    found = True
                    break
            if found:
                break

    extracted.update(parse_blood_pressure(text))
    return extracted, matched_lines


def extract_from_upload(file_bytes: bytes, filename: str) -> ExtractionResult:
    allowed_ext = (".pdf", ".png", ".jpg", ".jpeg", ".webp")
    if not filename.lower().endswith(allowed_ext):
        return ExtractionResult(warning=f"Unsupported file type. Please upload one of: {', '.join(allowed_ext)}")

    try:
        text, used_ocr = extract_text(file_bytes, filename)
    except Exception as exc:  # noqa: BLE001 — surface a friendly message either way
        return ExtractionResult(warning=f"Couldn't read this file: {exc}")

    if not text.strip():
        msg = "No readable text found in this file."
        if filename.lower().endswith(".pdf") and not (HAS_OCR and HAS_PDF2IMAGE):
            msg += " It looks like a scanned PDF, and OCR isn't installed on this server."
        return ExtractionResult(warning=msg)

    extracted, matched_lines = parse_medical_values(text)
    warning = None
    if not extracted:
        warning = "We couldn't confidently match any known lab values in this document. You can still enter them manually."

    return ExtractionResult(
        extracted=extracted,
        matched_lines=matched_lines,
        raw_text_preview=text.strip()[:600],
        used_ocr=used_ocr,
        warning=warning,
    )
