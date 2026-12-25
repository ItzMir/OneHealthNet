$ErrorActionPreference = "Stop"

$Backend = "C:\Mir\OneHealthNet\OneHealthNet System\backend"
$Py = Join-Path $Backend ".venv\Scripts\python.exe"
$Guide = Join-Path $Backend "app\services\preparation_guide.py"
$Tests = Join-Path $Backend "tests\test_preparation_guide.py"
$Diagnostic = Join-Path $Backend "tools\onehealthnet_phase1_live_diagnostic.py"
$RulesFile = "C:\Mir\OneHealthNet-Local\dev_rag_expanded_20261218_014916\rules.json"

foreach ($Path in @($Py, $Guide, $Tests, $Diagnostic, $RulesFile)) {
    if (!(Test-Path -LiteralPath $Path)) { throw "Required file not found: $Path" }
}

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
foreach ($Path in @($Guide, $Tests)) {
    Copy-Item -LiteralPath $Path -Destination "$Path.validationfix_$Stamp.bak"
}

$PatchScript = Join-Path $env:TEMP "onehealthnet_validation_fix_$Stamp.py"
$Patch = @'
from pathlib import Path
import sys

guide_path = Path(sys.argv[1])
tests_path = Path(sys.argv[2])
guide = guide_path.read_text(encoding="utf-8")

# Replace the over-broad safety matcher. The old expression rejected safe
# disclaimers such as "not a diagnosis" and phrases such as "you have recorded...".
start = guide.index("UNSAFE_TEXT = re.compile(")
end = guide.index("\n\n\ndef build_patient_context", start)
new_safety = r'''UNSAFE_TEXT = re.compile(
    r"\b(?:you\s+(?:may|might|could|likely|probably)\s+have|you\s+have\s+(?:(?:a|an|the)\s+)?"
    r"(?:type\s*2\s+)?(?:diabetes|hypertension|dyslipidemia|cardiovascular disease|heart disease|"
    r"chronic kidney disease|kidney disease|metabolic syndrome|liver disease|nafld|ckd|cvd|"
    r"a disease|a condition|a diagnosis))\b|"
    r"\b(?:likely|probable)\s+(?:diagnos\w*|disease|condition)\b|"
    r"\b(?:prescrib\w*|dosage|dose)\b|"
    r"\b(?:start|stop|change|increase|decrease)\s+(?:taking\s+)?(?:your\s+)?"
    r"(?:medication|medicine|drug|dose|dosage|treatment)\b|"
    r"\b(?:should|must|need to|recommend\w*)\s+(?:get|obtain|order|schedule|undergo|take|start|stop)\b|"
    r"\b(?:get|obtain|schedule|order|undergo)\s+(?:(?:a|an|the)\s+)?(?:test|screening|scan|procedure|imaging)\b",
    re.IGNORECASE,
)'''
# The patch code itself uses the re module inside the replacement text.
new_safety = "import re\n\n" + new_safety
# Keep a single import re at the module top; do not inject a second import in the middle.
new_safety = new_safety.replace("import re\n\n", "")
guide = guide[:start] + new_safety + guide[end:]

# Replace the validator with field-level diagnostics while preserving all safety gates.
start = guide.index("def validate_generated_guide(")
end = guide.index("\n\ndef generate_personalized_preparation_guide(", start)
new_validator = '''def _has_unapproved_numeric_value(disease_key: str, text: str) -> bool:
    """Allow the canonical Type 2 disease name, but no generated numeric claims."""
    without_canonical_type = re.sub(
        r"\\btype\\s*2\\s+diabetes(?:\\s+mellitus)?\\b", "", text, flags=re.IGNORECASE
    )
    return bool(re.search(r"\\d", without_canonical_type))


def _validate_generated_guide_detailed(
    parsed: dict[str, Any] | None, expected_disease_keys: set[str] | None = None
) -> tuple[dict[str, Any] | None, list[str]]:
    if not isinstance(parsed, dict):
        return None, ["response_not_json_object"]

    explanation_rows = []
    seen_diseases = set()
    raw_explanations = parsed.get("screening_explanations")
    rejected_explanation_count = 0
    if isinstance(raw_explanations, list):
        for row in raw_explanations[:7]:
            if not isinstance(row, dict):
                rejected_explanation_count += 1
                continue
            disease_key = row.get("disease_key")
            explanation_text = _clean_sentence(row.get("explanation"), 240)
            if (
                disease_key not in DISEASES
                or (expected_disease_keys is not None and disease_key not in expected_disease_keys)
                or disease_key in seen_diseases
                or not explanation_text
                or _has_unapproved_numeric_value(str(disease_key), explanation_text)
            ):
                rejected_explanation_count += 1
                continue
            seen_diseases.add(disease_key)
            explanation_rows.append({"disease_key": disease_key, "explanation": explanation_text})

    result = {
        "preparation_tips": _clean_list(parsed.get("preparation_tips"), limit=4),
        "bring_to_appointment": _clean_list(parsed.get("bring_to_appointment"), limit=3),
        "questions_for_clinician": _clean_list(parsed.get("questions_for_clinician"), limit=4),
        "overall_overview": _clean_sentence(parsed.get("overall_overview"), 300),
        "screening_explanations": explanation_rows,
        "context_summary": _clean_sentence(parsed.get("context_summary"), 240),
        "why_information_matters": _clean_sentence(parsed.get("why_information_matters"), 240),
    }
    # An empty bring-to-appointment list is valid when no reports were recorded;
    # use a neutral, conditional fallback rather than forcing the model to invent documents.
    if not result["bring_to_appointment"]:
        result["bring_to_appointment"] = [
            "Any original health reports you already have, including their dates and units."
        ]

    issues = []
    for field in (
        "preparation_tips", "questions_for_clinician",
        "overall_overview", "screening_explanations", "context_summary", "why_information_matters",
    ):
        if not result[field]:
            issues.append(f"{field}_missing_or_rejected")
    if re.search(r"\\d", result["overall_overview"]):
        issues.append("overall_overview_contains_numeric_claim")
    if rejected_explanation_count:
        issues.append(f"screening_explanations_rejected:{rejected_explanation_count}")
    if expected_disease_keys is not None and seen_diseases != expected_disease_keys:
        missing = sorted(expected_disease_keys - seen_diseases)
        extra = sorted(seen_diseases - expected_disease_keys)
        if missing:
            issues.append("screening_explanations_missing_keys:" + ",".join(missing))
        if extra:
            issues.append("screening_explanations_unexpected_keys:" + ",".join(extra))
    return (None, issues) if issues else (result, [])


def validate_generated_guide(
    parsed: dict[str, Any] | None, expected_disease_keys: set[str] | None = None
) -> dict[str, Any] | None:
    """Compatibility wrapper retained for existing callers and unit tests."""
    validated, _issues = _validate_generated_guide_detailed(parsed, expected_disease_keys)
    return validated
'''
guide = guide[:start] + new_validator + guide[end:]

# Make the live fallback explain the exact structural reason without printing model text.
old = "    validated = validate_generated_guide(parsed, expected_disease_keys or None)"
new = "    validated, validation_issues = _validate_generated_guide_detailed(parsed, expected_disease_keys or None)"
if old not in guide:
    raise SystemExit("Could not find validation call site; no further changes written.")
guide = guide.replace(old, new, 1)
old = '''        fallback["model_diagnostics"] = {
            "done": (response_data or {}).get("done"),
            "done_reason": (response_data or {}).get("done_reason"),
            "eval_count": (response_data or {}).get("eval_count"),
            "thinking_chars": len((((response_data or {}).get("message") or {}).get("thinking")) or ""),
            "content_chars": len(content or ""),
        }
        return fallback'''
new = '''        fallback["model_diagnostics"] = {
            "done": (response_data or {}).get("done"),
            "done_reason": (response_data or {}).get("done_reason"),
            "eval_count": (response_data or {}).get("eval_count"),
            "thinking_chars": len((((response_data or {}).get("message") or {}).get("thinking")) or ""),
            "content_chars": len(content or ""),
            "validation_issues": validation_issues,
        }
        return fallback'''
if old not in guide:
    raise SystemExit("Could not find invalid-output diagnostics block; no further changes written.")
guide = guide.replace(old, new, 1)

guide_path.write_text(guide, encoding="utf-8", newline="\n")

# Add regression tests for canonical Type 2 wording and safe disclaimers.
tests = tests_path.read_text(encoding="utf-8")
marker = '\n\nif __name__ == "__main__":'
addition = '''

    def test_safe_diagnosis_disclaimer_and_type_two_name_are_allowed(self):
        valid = {
            "preparation_tips": ["Bring reports you already have."],
            "bring_to_appointment": ["A dated symptom timeline."],
            "questions_for_clinician": ["Which parts of my history are relevant?"],
            "overall_overview": "This brief organises saved screening estimates for discussion.",
            "screening_explanations": [{
                "disease_key": "diabetes",
                "explanation": "The Type 2 Diabetes Mellitus estimate reflects recorded screening inputs and is not a diagnosis.",
            }],
            "context_summary": "You have recorded measurements in this assessment.",
            "why_information_matters": "Dated records help a clinician interpret information in context.",
        }
        self.assertIsNotNone(validate_generated_guide(valid, {"diabetes"}))

    def test_direct_disease_claim_remains_rejected(self):
        valid = {
            "preparation_tips": ["Bring reports you already have."],
            "bring_to_appointment": ["A dated symptom timeline."],
            "questions_for_clinician": ["Which parts of my history are relevant?"],
            "overall_overview": "This brief organises saved screening estimates for discussion.",
            "screening_explanations": [{
                "disease_key": "diabetes", "explanation": "You have diabetes."
            }],
            "context_summary": "The assessment contains recorded information.",
            "why_information_matters": "Dated records help a clinician interpret information in context.",
        }
        self.assertIsNone(validate_generated_guide(valid, {"diabetes"}))
'''
if "test_safe_diagnosis_disclaimer_and_type_two_name_are_allowed" not in tests:
    if marker not in tests:
        raise SystemExit("Could not find test insertion point.")
    tests = tests.replace(marker, addition + marker, 1)
    tests_path.write_text(tests, encoding="utf-8", newline="\n")

print("VALIDATION_PATCH: PASS")
print("Safety matcher now distinguishes unsafe disease claims/actions from safe disclaimers and recorded-data wording.")
print("Canonical 'Type 2 Diabetes' disease-name wording is allowed; other generated numeric claims remain rejected.")
print("Validation failures now report field/key names and counts only; patient-specific model text is not logged.")
'@

$Utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($PatchScript, $Patch, $Utf8)

Set-Location $Backend
& $Py $PatchScript $Guide $Tests
if ($LASTEXITCODE -ne 0) { throw "Validation repair patch failed. Backups are available with suffix .validationfix_$Stamp.bak" }

Write-Host "`nCompiling repaired preparation guide..." -ForegroundColor Cyan
& $Py -m py_compile $Guide
if ($LASTEXITCODE -ne 0) { throw "Python compilation failed. Preserve backups." }

Write-Host "`nRunning preparation and LLM tests..." -ForegroundColor Cyan
& $Py -m pytest -q tests\test_preparation_guide.py tests\test_llm_service.py
if ($LASTEXITCODE -ne 0) { throw "Targeted tests failed. Preserve backups and report the output." }

# Run the actual integration diagnostic with explicit process-local settings.
$env:PYTHONPATH = $Backend
$env:DEV_RAG_RULES_PATH = $RulesFile
$env:LLM_THINK = "false"
$StdOut = Join-Path $env:TEMP "OneHealthNet_Validation_$Stamp.stdout.txt"
$StdErr = Join-Path $env:TEMP "OneHealthNet_Validation_$Stamp.stderr.txt"
$Report = Join-Path $env:USERPROFILE "Desktop\OneHealthNet_Validation_Fix_Report.txt"

Write-Host "`nRunning live RAG + Qwen diagnostic..." -ForegroundColor Cyan
$Process = Start-Process -FilePath $Py `
    -ArgumentList @("-u", "`"$Diagnostic`"") `
    -WorkingDirectory $Backend `
    -RedirectStandardOutput $StdOut `
    -RedirectStandardError $StdErr `
    -Wait -PassThru -NoNewWindow

Remove-Item Env:\PYTHONPATH -ErrorAction SilentlyContinue
Remove-Item Env:\DEV_RAG_RULES_PATH -ErrorAction SilentlyContinue
Remove-Item Env:\LLM_THINK -ErrorAction SilentlyContinue

Write-Host "`n========== LIVE DIAGNOSTIC =========="
Get-Content $StdOut
if ((Test-Path $StdErr) -and (Get-Item $StdErr).Length -gt 0) {
    Write-Host "`n========== STDERR / WARNINGS =========="
    Get-Content $StdErr
}
@("EXIT CODE: $($Process.ExitCode)", "===== STDOUT =====", (Get-Content $StdOut -Raw), "===== STDERR =====", (Get-Content $StdErr -Raw)) |
    Set-Content -LiteralPath $Report -Encoding UTF8
Write-Host "`nREPORT: $Report"
Write-Host "EXIT CODE: $($Process.ExitCode)"
if ($Process.ExitCode -ne 0) { throw "Diagnostic process failed." }
