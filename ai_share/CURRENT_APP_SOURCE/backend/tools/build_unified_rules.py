#!/usr/bin/env python3
"""Create OneHealthNet's local-only unified v2 rules.json.

Run from backend with its project venv. Default is a dry run; pass --apply to
write the bundle and stage the CIDE catalogue/report in the index directory.
"""
from __future__ import annotations
import argparse, json, shutil, sys
from datetime import datetime
from pathlib import Path

# Make the backend package importable when this script
# is launched from the backend/tools directory.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
from typing import Any
from collections import Counter


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)

def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    temp.replace(path)

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index-dir", required=True, type=Path)
    parser.add_argument("--checkpoint-dir", required=True, type=Path, help="CIDE checkpoint containing rules_combined.json and generated_rule_candidates.json")
    parser.add_argument("--apply", action="store_true", help="Write after all checks pass; otherwise report only")
    args = parser.parse_args()
    index_dir = args.index_dir.resolve()
    checkpoint = args.checkpoint_dir.resolve()
    base_path = index_dir / "rules.json"
    feature_path = index_dir / "feature_investigation_rules.json"
    combined_path = checkpoint / "rules_combined.json"
    candidate_path = checkpoint / "generated_rule_candidates.json"
    report_path = checkpoint / "rule_discovery_report.json"
    exec_path = checkpoint / "generated_executable_rules.json"
    evidence_path = checkpoint / "evidence_discoveries.json"
    metadata_path = index_dir / "index_metadata.json"

    required = [index_dir / "corpus.jsonl", index_dir / "embeddings.npy", metadata_path, base_path, feature_path, combined_path, candidate_path, report_path, exec_path]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        print("ERROR: required inputs missing:")
        print("\n".join(missing))
        return 2

    index_metadata = read_json(metadata_path)
    if index_metadata.get("development_only") is not True or index_metadata.get("patient_visible") is not False:
        print("ERROR: selected index is not explicitly fenced as development_only=true and patient_visible=false.")
        return 2
    base_rules = read_json(base_path)
    executable_rules = read_json(combined_path)
    generated_executable_rules = read_json(exec_path)
    feature_doc = read_json(feature_path)
    candidates = read_json(candidate_path)
    report = read_json(report_path)
    if not isinstance(base_rules, list) or not isinstance(executable_rules, list):
        print("ERROR: base rules and combined rules must be JSON arrays.")
        return 2
    feature_rules = feature_doc.get("rules") if isinstance(feature_doc, dict) else None
    if not isinstance(feature_rules, list) or not isinstance(candidates, list) or not isinstance(generated_executable_rules, list):
        print("ERROR: feature rule document, generated executable rules, or candidate catalogue has an unexpected structure.")
        return 2

    codes = [row.get("code") for row in executable_rules if isinstance(row, dict)]
    if len(codes) != len(executable_rules) or len(set(codes)) != len(codes):
        print("ERROR: executable rules contain non-object rows or duplicate codes.")
        return 2
    if len(base_rules) != 5 or len(executable_rules) != 62 or len(feature_rules) != 13 or len(candidates) != 505:
        print(f"ERROR: expected 5 base / 62 combined / 13 feature / 505 candidates; got {len(base_rules)} / {len(executable_rules)} / {len(feature_rules)} / {len(candidates)}.")
        return 2
    base_by_code = {row.get("code"): row for row in base_rules if isinstance(row, dict)}
    base_codes = set(base_by_code)
    combined_by_code = {row.get("code"): row for row in executable_rules}
    if not base_codes.issubset(set(codes)):
        print("ERROR: combined rules do not contain all five base rule codes.")
        return 2
    changed_base = [code for code, row in base_by_code.items() if combined_by_code.get(code) != row]
    if changed_base:
        print("ERROR: one or more original base rules changed in the combined collection: " + ", ".join(changed_base))
        return 2
    generated_file_codes = {row.get("code") for row in generated_executable_rules if isinstance(row, dict)}
    if len(generated_executable_rules) != 57 or generated_file_codes != (set(codes) - base_codes):
        print("ERROR: generated_executable_rules.json does not exactly match the 57 non-base rules in rules_combined.json.")
        return 2
    if int(report.get("combined_rule_count", -1)) != 62 or int(report.get("executable_draft_rule_count", -1)) != 57:
        print("ERROR: CIDE report counts do not agree with the expected 62 total / 57 generated.")
        return 2
    generated = [row for row in executable_rules if row.get("code") not in base_codes]
    if len(generated) != 57:
        print(f"ERROR: expected 57 generated executable rules after base-code comparison; found {len(generated)}.")
        return 2
    allowed_diseases = {"diabetes", "hypertension", "ckd", "dyslipidemia", "cvd", "metabolic_syndrome", "liver_disease"}
    bad_feature_rules = []
    for row in feature_rules:
        if (
            not isinstance(row, dict)
            or row.get("disease_key") not in allowed_diseases
            or not isinstance(row.get("trigger"), dict)
        ):
            bad_feature_rules.append(
                row.get("id", "<unknown>") if isinstance(row, dict) else "<non-object>"
            )
    if bad_feature_rules:
        print("ERROR: malformed feature-investigation rules: " + ", ".join(map(str, bad_feature_rules)))
        return 2

    # Validate every executable rule with the exact application validator.
    try:
        from app.dev_rag_stage1_evaluator import validate_rule
    except Exception as exc:
        print(f"ERROR: run this script from backend with project dependencies installed ({type(exc).__name__}: {exc}).")
        return 3
    invalid = []
    for row in executable_rules:
        valid, reason = validate_rule(row)
        if not valid:
            invalid.append({"code": row.get("code"), "reason": reason})
    if invalid:
        print("ERROR: application rule validation failed:")
        print(json.dumps(invalid, ensure_ascii=False, indent=2))
        return 4

    # Check exact referenced excerpts against the active corpus without loading embeddings.
    excerpt_counts = Counter()
    with (index_dir / "corpus.jsonl").open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                print(f"ERROR: invalid corpus JSON at line {line_number}: {exc}")
                return 5
            if isinstance(item, dict) and isinstance(item.get("excerpt_id"), str):
                excerpt_counts[item["excerpt_id"]] += 1
    missing_links = {}
    for row in executable_rules:
        absent = [eid for eid in row.get("evidence_excerpt_ids", []) if excerpt_counts.get(eid, 0) != 1]
        if absent:
            missing_links[row["code"]] = absent
    if missing_links:
        print("ERROR: one or more executable rules reference missing or ambiguous excerpt IDs in the selected index. Refusing to write.")
        print(json.dumps(missing_links, ensure_ascii=False, indent=2))
        return 6

    unresolved_count = int(report.get("unresolved_rule_candidate_count", 448))
    bundle = {
        "schema_version": 2,
        "bundle_name": "OneHealthNet unified development rules",
        "metadata": {
            "development_only": True,
            "synthetic_only": True,
            "patient_visible": False,
            "not_a_clinical_recommendation": True,
            "not_a_test_order": True,
            "approval_status_preserved": True,
            "base_rule_count": len(base_rules),
            "generated_executable_rule_count": len(generated),
            "executable_rule_count": len(executable_rules),
            "feature_investigation_rule_count": len(feature_rules),
            "candidate_catalogue_count": len(candidates),
            "unresolved_candidate_count": unresolved_count,
            "evidence_discovery_count": int(report.get("evidence_discovery_count", 0)),
            "generated_at_local": datetime.now().astimezone().isoformat(),
            "origin_checkpoint": str(checkpoint),
        },
        "executable_rules": executable_rules,
        "feature_investigation_rules": feature_rules,
    }

    print("UNIFIED RULE BUNDLE CHECK")
    print(f"Base rules: {len(base_rules)}")
    print(f"Generated executable rules: {len(generated)}")
    print(f"Total executable rules: {len(executable_rules)}")
    print(f"Feature investigation rules: {len(feature_rules)}")
    print(f"Candidate catalogue records: {len(candidates)} (unresolved: {unresolved_count})")
    print(f"Application rule validation: {len(executable_rules)}/{len(executable_rules)} passed")
    print(f"Linked excerpt check: all {sum(len(r.get('evidence_excerpt_ids', [])) for r in executable_rules)} references occur exactly once in corpus")
    print("No approval status will be changed. Unresolved candidates will not be executable.")
    if not args.apply:
        print("DRY RUN ONLY. Re-run with --apply to back up and write the bundle.")
        return 0

    target = index_dir / "rules.json"
    checkpoint_target = index_dir / "cide_checkpoint"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = index_dir / f"phase1_rules_backup_{timestamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    for existing in [target, feature_path]:
        if existing.exists(): shutil.copy2(existing, backup_dir / existing.name)
    write_json(target, bundle)
    checkpoint_target.mkdir(parents=True, exist_ok=True)
    for src in [candidate_path, report_path, exec_path, evidence_path]:
        if src.is_file(): shutil.copy2(src, checkpoint_target / src.name)
    print(f"APPLIED: {target}")
    print(f"CIDE runtime catalogue copied to: {checkpoint_target}")
    print(f"Backup: {backup_dir}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
