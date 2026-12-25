#!/usr/bin/env python3
"""Patch build_phase2.py to fix disease ordering. Handles CRLF line endings."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "src" / "graph" / "build_phase2.py"

if not TARGET.exists():
    print(f"FATAL: {TARGET} not found.")
    sys.exit(1)

# Read raw, preserve original line ending style
with open(TARGET, "r", encoding="utf-8", newline="") as f:
    raw = f.read()

# Detect line ending
crlf = "\r\n" in raw
line_end = "\r\n" if crlf else "\n"

# Normalize to \n for reliable matching
c = raw.replace("\r\n", "\n")

old_block = """    disease_nodes = sorted(
        kg_nodes[kg_nodes["node_type"] == "disease"]["node_id"].tolist()
    )
    # Alphabetical order: D_CKD, D_CVD, D_DIABETES, ...
    disease_order = [{"disease_id": d, "label_index": i}
                      for i, d in enumerate(disease_nodes)]
"""

new_block = """    # CRITICAL: disease ordering must match node_index["disease"] construction,
    # which iterates kg_nodes in file order. Sorting here would misalign the
    # disease readout with edge_index_*.npy targets, silently scrambling labels.
    disease_nodes = []
    _seen_diseases = set()
    for _, r in kg_nodes.iterrows():
        if r["node_type"] == "disease" and r["node_id"] not in _seen_diseases:
            disease_nodes.append(r["node_id"])
            _seen_diseases.add(r["node_id"])
    disease_order = [{"disease_id": d, "label_index": i}
                      for i, d in enumerate(disease_nodes)]
"""

if old_block not in c:
    print("=" * 72)
    print("ANCHOR STILL NOT FOUND. Showing lines 92-102 (normalized):")
    print("=" * 72)
    lines = c.split("\n")
    for i in range(91, min(103, len(lines))):
        print(f"  {i+1:3d}: {lines[i]!r}")
    sys.exit(2)

c = c.replace(old_block, new_block)
print("[OK] disease_nodes fix applied")

old_assert_anchor = '    write_json(node_index, SCHEMA / "node_index.json")'
new_assert_block = """    # Sanity: disease_order must match node_index["disease"] exactly
    for _i, _d_id in enumerate(disease_nodes):
        assert node_index["disease"][_d_id] == _i, (
            f"BUG: disease_order[{_i}]={_d_id} but node_index assigns "
            f"{node_index['disease'][_d_id]}. Edge arrays use node_index "
            f"ordering, so mismatch would cause mislabeled predictions."
        )
    write_json(node_index, SCHEMA / "node_index.json")"""

if old_assert_anchor in c:
    c = c.replace(old_assert_anchor, new_assert_block)
    print("[OK] assertion added after node_index build")
else:
    print("[WARN] assertion anchor not found; skipped")

# Restore original line ending style
if crlf:
    c = c.replace("\n", "\r\n")

with open(TARGET, "w", encoding="utf-8", newline="") as f:
    f.write(c)

print("[OK] build_phase2.py saved")
print(f"    Line ending style preserved: {'CRLF' if crlf else 'LF'}")