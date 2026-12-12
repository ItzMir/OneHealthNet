#!/usr/bin/env python3
"""Patch build_phase2.py: order feature columns by schema, not alphabetically."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "src" / "graph" / "build_phase2.py"

if not TARGET.exists():
    print(f"FATAL: {TARGET} not found.")
    sys.exit(1)

with open(TARGET, "r", encoding="utf-8", newline="") as f:
    raw = f.read()

crlf = "\r\n" in raw
c = raw.replace("\r\n", "\n")

old_block = """    union = set()
    for feats in feature_names.values():
        union.update(feats)
    features = sorted(union)
    print(f"  canonical feature union: {len(features)}")
"""

new_block = """    union = set()
    for feats in feature_names.values():
        union.update(feats)

    # CRITICAL: feature column order MUST match node_index["feature"], which
    # is built in kg_nodes file order. Sorting here would misalign X[:, i]
    # with graph feature node i, silently feeding every feature's values to
    # the wrong variable in the graph.
    schema_feature_nodes = [
        r["node_id"] for _, r in kg_nodes.iterrows()
        if r["node_type"] == "feature"
    ]
    schema_feature_set = set(schema_feature_nodes)
    missing_from_schema = union - schema_feature_set
    extra_in_schema = schema_feature_set - union
    if missing_from_schema or extra_in_schema:
        print(f"  FATAL: feature union / schema mismatch")
        print(f"    missing_from_schema: {sorted(missing_from_schema)}")
        print(f"    extra_in_schema:     {sorted(extra_in_schema)}")
        return 1
    features = schema_feature_nodes
    print(f"  canonical feature union: {len(features)} (schema-ordered)")
"""

if old_block not in c:
    print("=" * 72)
    print("ANCHOR STILL NOT FOUND. Showing lines 70-84 (normalized):")
    print("=" * 72)
    lines = c.split("\n")
    for i in range(69, min(85, len(lines))):
        print(f"  {i+1:3d}: {lines[i]!r}")
    sys.exit(2)

c = c.replace(old_block, new_block)
print("[OK] feature ordering fix applied")

# Add assertion after node_index is built
old_assert = '    write_json(node_index, SCHEMA / "node_index.json")'
new_assert = """    # Sanity: feature column order must match node_index["feature"]
    for _i, _f_name in enumerate(features):
        assert node_index["feature"][_f_name] == _i, (
            f"BUG: features[{_i}]={_f_name} but node_index assigns "
            f"{node_index['feature'][_f_name]}. X[:, i] would be mismatched."
        )
    write_json(node_index, SCHEMA / "node_index.json")"""

if old_assert in c:
    c = c.replace(old_assert, new_assert)
    print("[OK] feature-order assertion added after node_index build")
else:
    print("[WARN] assertion anchor not found; skipped")

if crlf:
    c = c.replace("\n", "\r\n")
with open(TARGET, "w", encoding="utf-8", newline="") as f:
    f.write(c)
print("[OK] build_phase2.py saved")