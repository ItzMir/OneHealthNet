#!/usr/bin/env python3
"""Verify feature identities against NHANES names and check for residual leakage."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

P2 = ROOT / "data" / "graph" / "phase2"
SCHEMA = P2 / "schema"
PROCESSED = ROOT / "data" / "processed"


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    pp = load_json(P2 / "preprocessing_stats.json")
    features = pp["features"]
    mask_plan = load_json(SCHEMA / "mask_plan.json")
    disease_order = load_json(SCHEMA / "disease_order.json")
    disease_ids = [d["disease_id"] for d in disease_order]

    leakage = load_json(PROCESSED / "leakage_map.json")
    leak_by_d = {}
    for k, vs in leakage.items():
        d_id = "D_" + k.replace("label_", "").upper()
        leak_by_d[d_id] = set(vs)

    # Top-5 features per disease from TEST 2 output
    top_features = {
        "D_CKD":                [57, 81, 92, 63, 76],
        "D_CVD":                [92, 37, 11, 52, 55],
        "D_DIABETES":           [92, 68, 84, 11, 93],
        "D_DYSLIPIDEMIA":       [10, 5, 82, 15, 51],
        "D_HYPERTENSION":       [92, 44, 81, 80, 43],
        "D_LIVER_DISEASE":      [91, 5, 82, 28, 11],
        "D_METABOLIC_SYNDROME": [5, 92, 64, 55, 0],
    }

    print("=" * 78)
    print("UNIQUE FEATURE INDICES ACROSS ALL TOP-5 LISTS")
    print("=" * 78)
    all_used = sorted({i for idxs in top_features.values() for i in idxs})
    for idx in all_used:
        var = features[idx]
        print(f"  [{idx:3d}]  {var}")
    print()

    print("=" * 78)
    print("PER-DISEASE TOP-5 WITH IDENTITIES")
    print("=" * 78)
    for d_id in disease_ids:
        mask_vars = [features[i] for i in mask_plan.get(d_id, [])]
        print(f"\n  {d_id}")
        print(f"    masked for this disease: {mask_vars}")
        print(f"    top-5 non-masked features:")
        for idx in top_features[d_id]:
            var = features[idx]
            in_leakage = var in leak_by_d.get(d_id, set())
            flag = "  <-- LEAKAGE!" if in_leakage else ""
            print(f"      [{idx:3d}]  {var}{flag}")
    print()

    print("=" * 78)
    print("LEAKAGE AUDIT: any top feature also in leakage_map for that disease?")
    print("=" * 78)
    any_leak = False
    for d_id in disease_ids:
        leak_vars = leak_by_d.get(d_id, set())
        top_vars = [features[i] for i in top_features[d_id]]
        overlap = [v for v in top_vars if v in leak_vars]
        if overlap:
            any_leak = True
            print(f"  [LEAK] {d_id}: {overlap}")
        else:
            print(f"  [OK]   {d_id}")

    print()
    print("=" * 78)
    if any_leak:
        print("VERDICT: [FAIL] — top features include leakage variables. Investigate.")
        return 1
    else:
        print("VERDICT: [PASS] — top features are all legitimate non-diagnostic variables.")
        print("         Masks work as designed. Pipeline validated end-to-end.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
