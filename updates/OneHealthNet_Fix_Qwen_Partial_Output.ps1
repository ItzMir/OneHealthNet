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
    Copy-Item -LiteralPath $Path -Destination "$Path.partialfix_$Stamp.bak"
}

$PatchScript = Join-Path $env:TEMP "onehealthnet_partial_output_fix_$Stamp.py"
$Patch = @'
from pathlib import Path
import sys

guide_path = Path(sys.argv[1])
tests_path = Path(sys.argv[2])
guide = guide_path.read_text(encoding="utf-8")
tests = tests_path.read_text(encoding="utf-8")

# Make screening explanations optional model output. The saved assessment is
# authoritative for the seven estimates; missing/unsafe LLM explanations are
# filled with deterministic, non-diagnostic wording.
required_old = '''    for field in (
        "preparation_tips", "questions_for_clinician",
        "overall_overview", "screening_explanations", "context_summary", "why_information_matters",
    ):'''
required_new = '''    for field in (
        "preparation_tips", "questions_for_clinician",
        "overall_overview", "context_summary", "why_information_matters",
    ):'''
if required_old in guide:
    guide = guide.replace(required_old, required_new, 1)
elif required_new not in guide:
    raise SystemExit("Could not locate required-field validation block; no source written.")

issues_old = '''    if rejected_explanation_count:
        issues.append(f"screening_explanations_rejected:{rejected_explanation_count}")
    if expected_disease_keys is not None and seen_diseases != expected_disease_keys:
        missing = sorted(expected_disease_keys - seen_diseases)
        extra = sorted(seen_diseases - expected_disease_keys)
        if missing:
            issues.append("screening_explanations_missing_keys:" + ",".join(missing))
        if extra:
            issues.append("screening_explanations_unexpected_keys:" + ",".join(extra))
'''
if issues_old in guide:
    guide = guide.replace(issues_old, '''    # Screening explanations are optional LLM enrichment. Invalid, duplicate,
    # or omitted rows are replaced from saved assessment context below; they
    # must not invalidate otherwise usable preparation content.
''', 1)
elif "Screening explanations are optional LLM enrichment" not in guide:
    raise SystemExit("Could not locate explanation all-or-nothing validation; no source written.")

helper_anchor = "\n\ndef generate_personalized_preparation_guide("
helper = '''

def _complete_screening_explanations(
    generated_rows: list[dict[str, Any]], context: dict[str, Any]
) -> list[dict[str, str]]:
    """Return one safe explanation per saved estimate, using deterministic fallbacks for gaps."""
    generated_by_key = {
        row.get("disease_key"): row
        for row in generated_rows
        if isinstance(row, dict) and row.get("disease_key") in DISEASES
    }
    fallback_rows = build_static_fallback(
        context, "fallback", "Deterministic screening explanation fallback."
    ).get("screening_explanations", [])
    fallback_by_key = {
        row.get("disease_key"): row
        for row in fallback_rows
        if isinstance(row, dict) and row.get("disease_key") in DISEASES
    }

    completed = []
    for estimate in context.get("screening_estimates", []):
        if not isinstance(estimate, dict):
            continue
        key = estimate.get("disease_key")
        if key not in DISEASES:
            continue
        row = generated_by_key.get(key) or fallback_by_key.get(key)
        if row:
            completed.append({
                "disease_key": key,
                "explanation": row.get("explanation") or fallback_by_key[key]["explanation"],
            })
    return completed
'''
if "def _complete_screening_explanations(" not in guide:
    if helper_anchor not in guide:
        raise SystemExit("Could not locate preparation function insertion point; no source written.")
    guide = guide.replace(helper_anchor, helper + helper_anchor, 1)

return_old = '''        **validated,
        "screening_estimates": context.get("screening_estimates", []),'''
return_new = '''        **validated,
        "screening_explanations": _complete_screening_explanations(
            validated.get("screening_explanations", []), context
        ),
        "screening_estimates": context.get("screening_estimates", []),'''
if return_old in guide:
    guide = guide.replace(return_old, return_new, 1)
elif '"screening_explanations": _complete_screening_explanations(' not in guide:
    raise SystemExit("Could not locate successful response assembly point; no source written.")

# Update expectations: incomplete/unsafe explanation rows are dropped and
# deterministically filled, while unsafe generated instructions remain rejected.
replacements = [
    (
        'self.assertIsNone(validate_generated_guide(valid, {"diabetes", "hypertension"}))',
        'self.assertIsNotNone(validate_generated_guide(valid, {"diabetes", "hypertension"}))',
    ),
    (
        '        self.assertIsNone(validate_generated_guide(numeric))',
        '        numeric_result = validate_generated_guide(numeric)\n        self.assertIsNotNone(numeric_result)\n        self.assertEqual(numeric_result["screening_explanations"], [])',
    ),
    (
        '        self.assertIsNone(validate_generated_guide(valid, {"diabetes"}))\n',
        '        direct_claim_result = validate_generated_guide(valid, {"diabetes"})\n        self.assertIsNotNone(direct_claim_result)\n        self.assertEqual(direct_claim_result["screening_explanations"], [])\n',
    ),
    (
        '        self.assertIsNone(validate_generated_guide(invalid))',
        '        invalid_result = validate_generated_guide(invalid)\n        self.assertIsNotNone(invalid_result)\n        self.assertEqual(invalid_result["screening_explanations"], [])',
    ),
]
for old, new in replacements:
    if old in tests:
        tests = tests.replace(old, new, 1)

# Import helper and add a regression test proving omitted explanations are filled.
if "_complete_screening_explanations" not in tests.split("class PreparationGuideTests", 1)[0]:
    import_old = '''    validate_generated_guide,
)'''
    import_new = '''    validate_generated_guide, _complete_screening_explanations,
)'''
    if import_old not in tests:
        raise SystemExit("Could not update test imports; no source written.")
    tests = tests.replace(import_old, import_new, 1)

if "test_partial_screening_explanations_get_deterministic_completion" not in tests:
    test_anchor = "\n\nif __name__ == \"__main__\":"
    test = '''

    def test_partial_screening_explanations_get_deterministic_completion(self):
        context = {
            "screening_estimates": [
                {"disease_key": "diabetes"},
                {"disease_key": "hypertension"},
            ]
        }
        generated = [{
            "disease_key": "diabetes",
            "explanation": "This screening estimate reflects information recorded in the assessment.",
        }]
        completed = _complete_screening_explanations(generated, context)
        self.assertEqual(
            [row["disease_key"] for row in completed],
            ["diabetes", "hypertension"],
        )
        self.assertTrue(all(row.get("explanation") for row in completed))
'''
    if test_anchor not in tests:
        raise SystemExit("Could not locate test insertion point; no source written.")
    tests = tests.replace(test_anchor, test + test_anchor, 1)

guide_path.write_text(guide, encoding="utf-8", newline="\n")
tests_path.write_text(tests, encoding="utf-8", newline="\n")
print("PARTIAL_OUTPUT_PATCH: PASS")
print("Missing/unsafe optional LLM disease explanations no longer reject the complete guide.")
print("Every saved screening estimate receives a generated or deterministic explanation.")
print("Unsafe medical directives in the other generated sections remain rejected.")
'@

$Utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($PatchScript, $Patch, $Utf8)

Set-Location $Backend
& $Py $PatchScript $Guide $Tests
if ($LASTEXITCODE -ne 0) { throw "Partial-output repair failed. Backups are available with suffix .partialfix_$Stamp.bak" }

Write-Host "`nCompiling repaired preparation guide..." -ForegroundColor Cyan
& $Py -m py_compile $Guide
if ($LASTEXITCODE -ne 0) { throw "Python compilation failed. Preserve backups." }

Write-Host "`nRunning preparation and LLM regression tests..." -ForegroundColor Cyan
& $Py -m pytest -q tests\test_preparation_guide.py tests\test_llm_service.py
if ($LASTEXITCODE -ne 0) { throw "Targeted tests failed. Preserve backups and report the output." }

$env:PYTHONPATH = $Backend
$env:DEV_RAG_RULES_PATH = $RulesFile
$env:LLM_THINK = "false"
$StdOut = Join-Path $env:TEMP "OneHealthNet_Partial_$Stamp.stdout.txt"
$StdErr = Join-Path $env:TEMP "OneHealthNet_Partial_$Stamp.stderr.txt"
$Report = Join-Path $env:USERPROFILE "Desktop\OneHealthNet_Partial_Output_Fix_Report.txt"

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

Write-Host "`nPATCH, TESTS, AND LIVE DIAGNOSTIC COMPLETED." -ForegroundColor Green
