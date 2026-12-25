#!/usr/bin/env python3
"""Package Phase 2 tensors + Phase 3 code for Kaggle upload."""
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "data" / "graph" / "_kaggle_upload"
STAGE.mkdir(parents=True, exist_ok=True)

# Files to include (relative to ROOT)
FILES = [
    # Phase 2 training tensors
    "data/graph/phase2/feature_values.npy",
    "data/graph/phase2/feature_missing.npy",
    "data/graph/phase2/labels.npy",
    "data/graph/phase2/labels_present.npy",
    "data/graph/phase2/patient_ids.csv",
    "data/graph/phase2/preprocessing_stats.json",
    "data/graph/phase2/split_index.json",
    # Phase 2 external tensors
    "data/graph/phase2_external/feature_values.npy",
    "data/graph/phase2_external/feature_missing.npy",
    "data/graph/phase2_external/labels.npy",
    "data/graph/phase2_external/labels_present.npy",
    "data/graph/phase2_external/patient_ids.csv",
    # Schema
    "data/graph/phase2/schema/disease_order.json",
    "data/graph/phase2/schema/mask_plan.json",
    "data/graph/phase2/schema/node_index.json",
    "data/graph/phase2/schema/edge_index_feature__maps_to__concept.npy",
    "data/graph/phase2/schema/edge_index_concept__measures__process.npy",
    "data/graph/phase2/schema/edge_index_process__contributes_to__disease.npy",
    "data/graph/phase2/schema/edge_index_concept__associated_with__disease.npy",
    "data/graph/phase2/schema/edge_index_concept__risk_factor_for__disease.npy",
    # Code
    "src/graph/__init__.py",
    "src/graph/models/__init__.py",
    "src/graph/models/rgcn.py",
    "src/graph/models/hgt.py",
    "src/graph/train_phase3.py",
]

missing = []
for rel in FILES:
    src = ROOT / rel
    if not src.exists():
        missing.append(rel)
        continue
    dst = STAGE / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

if missing:
    print(f"FATAL: {len(missing)} files missing:")
    for m in missing:
        print(f"  {m}")
    sys.exit(1)

# Create ZIP
zip_path = ROOT / "data" / "graph" / "onehealth_phase3_kaggle.zip"
if zip_path.exists():
    zip_path.unlink()

with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for rel in FILES:
        zf.write(STAGE / rel, arcname=rel)

# Report
zip_mb = zip_path.stat().st_size / 1024 / 1024
uncompressed = sum((STAGE / rel).stat().st_size for rel in FILES) / 1024 / 1024

print("=" * 72)
print("KAGGLE PACKAGE READY")
print("=" * 72)
print(f"  Source files:      {len(FILES)}")
print(f"  Uncompressed size: {uncompressed:.1f} MB")
print(f"  Compressed size:   {zip_mb:.1f} MB")
print(f"  ZIP location:      {zip_path.relative_to(ROOT)}")
print()
print("Contents by category:")
cats = {}
for rel in FILES:
    cat = rel.split("/")[1] if "/" in rel else "root"
    cats.setdefault(cat, []).append(rel)
for cat, items in sorted(cats.items()):
    size = sum((STAGE / r).stat().st_size for r in items) / 1024
    print(f"  {cat:15s}  {len(items):2d} files  {size:8.1f} KB")

print()
print("Next: upload this ZIP to Kaggle as a private dataset.")