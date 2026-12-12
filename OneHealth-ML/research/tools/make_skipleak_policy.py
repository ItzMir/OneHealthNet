import sys, json
from pathlib import Path

sys.path.insert(0, str(Path("research/tools").resolve()))
from schema_guard import ordered_names, schema_hash

base = Path("research/policy")
node = json.loads(Path("data/graph/phase2/schema/node_index.json").read_text(encoding="utf-8"))
strict = json.loads((base / "policy_strict.json").read_text(encoding="utf-8"))

features = ordered_names(node["feature"])
diseases = ordered_names(node["disease"])

skip_features = {"DID040", "DIQ080", "DIQ160"}

assert set(strict) == set(diseases), "Strict policy disease schema mismatch"
assert skip_features.issubset(set(strict["D_DIABETES"])), "Expected skip-pattern features are not all masked"

policy = {d: list(strict[d]) for d in diseases}
policy["D_DIABETES"] = [
    f for f in policy["D_DIABETES"] if f not in skip_features
]

feature_index = {name: i for i, name in enumerate(features)}
mask_plan = {
    d: sorted(feature_index[f] for f in policy[d])
    for d in diseases
}

h = schema_hash(features, diseases)

(base / "policy_skipleak.json").write_text(
    json.dumps(policy, indent=1) + "\n", encoding="utf-8"
)
(base / "mask_plan_skipleak.json").write_text(
    json.dumps(mask_plan, indent=1) + "\n", encoding="utf-8"
)
(base / "policy_skipleak.meta.json").write_text(
    json.dumps({
        "variant": "skipleak",
        "schema_hash": h,
        "purpose": "Positive control: expose diabetes skip-pattern questionnaire variables",
        "unmasked_for_diabetes": sorted(skip_features),
        "counts": {d: len(policy[d]) for d in diseases},
        "all_other_masks_identical_to_strict": all(
            policy[d] == strict[d] for d in diseases if d != "D_DIABETES"
        )
    }, indent=2) + "\n", encoding="utf-8"
)

print("Created:")
print("  research/policy/policy_skipleak.json")
print("  research/policy/mask_plan_skipleak.json")
print("  research/policy/policy_skipleak.meta.json")
print("\nDiabetes strict mask:", len(strict["D_DIABETES"]))
print("Diabetes skipleak mask:", len(policy["D_DIABETES"]))
print("Unmasked:", sorted(skip_features))
print("Other disease masks unchanged: YES")
print("Schema hash:", h)
