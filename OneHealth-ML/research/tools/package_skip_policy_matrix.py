import os
import json
import hashlib
import zipfile
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "onehealth_skip_policy_matrix.zip"

INCLUDE = ["research", "src", "data/graph/phase2"]

SKIP_DIRS = {
    ".git", ".venv-1", ".venv-3.12", "__pycache__",
    "runs", ".ipynb_checkpoints", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "node_modules"
}

SKIP_EXTENSIONS = {
    ".pyc", ".pyo", ".pt", ".pth", ".zip", ".npz"
}

SKIP_FILES = {
    "kaggle_gate_experiment.ipynb"
}

REQUIRED = [
    "research/tools/run_skip_policy_matrix.py",
    "research/tools/skip_ablation_gbdt.py",
    "research/tabular/run_tabular_fold.py",
    "research/graph/run_gnn_fold.py",
    "research/common/fit.py",
    "research/tools/fold_data.py",
    "research/tools/splits.py",
    "research/tools/train_utils.py",
    "research/tools/schema_guard.py",
    "research/tools/graph_controls.py",
    "research/protocol/analysis_plan_v2.md",
    "research/policy/policy_strict.json",
    "research/policy/policy_skipleak.json",
    "research/policy/mask_plan_strict.json",
    "research/policy/mask_plan_skipleak.json",
    "research/policy/policy_skipleak.meta.json",
    "src/graph/train_phase3.py",
    "src/graph/models/rgcn.py",
    "src/models/deep_learning/onehealth_net.py",
    "data/graph/phase2/feature_values.npy",
    "data/graph/phase2/feature_missing.npy",
    "data/graph/phase2/labels.npy",
    "data/graph/phase2/labels_present.npy",
    "data/graph/phase2/patient_ids.csv",
    "data/graph/phase2/preprocessing_stats.json",
    "data/graph/phase2/schema/node_index.json",
    "data/graph/phase2/schema/disease_order.json",
]

for rel in REQUIRED:
    if not (ROOT / rel).is_file():
        raise FileNotFoundError(f"Required package file missing: {rel}")

edge_files = list(
    (ROOT / "data/graph/phase2/schema").glob("edge_index_*.npy")
)
if not edge_files:
    raise RuntimeError("No graph edge-index arrays found.")

try:
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT, text=True, stderr=subprocess.DEVNULL
    ).strip()
except Exception:
    commit = "unknown"

files = []
for top in INCLUDE:
    base = ROOT / top
    if not base.is_dir():
        raise FileNotFoundError(f"Required directory missing: {top}")

    for current, dirs, names in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)

        for name in sorted(names):
            path = Path(current) / name
            rel = path.relative_to(ROOT)

            if name in SKIP_FILES:
                continue
            if path.suffix.lower() in SKIP_EXTENSIONS:
                continue
            if "phase2_external" in rel.parts or "runs" in rel.parts:
                continue
            if path.is_symlink():
                continue

            files.append((path, rel.as_posix()))

if not files:
    raise RuntimeError("No files selected for package.")

manifest = {
    "package": "OneHealth skip-policy matched matrix",
    "git_commit": commit,
    "included_roots": INCLUDE,
    "excluded": [
        "NHANES 2021-2023 phase2_external cohort",
        "local runs and smoke-test artifacts",
        "model checkpoints",
        "Python virtual environments and caches"
    ],
    "folds": [4, 6],
    "seeds": [1, 2, 3],
    "models": ["tabular", "rgcn"],
    "policies": ["strict", "skipleak"],
    "expected_runs": 24,
    "phase2_rows": 18425,
    "feature_count": 104,
    "edge_index_files": len(edge_files),
    "external_cohort_included": False
}

with zipfile.ZipFile(
    OUTPUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
) as archive:
    for path, arcname in files:
        archive.write(path, arcname)

    archive.writestr(
        "KAGGLE_EXPERIMENT_MANIFEST.json",
        json.dumps(manifest, indent=2) + "\n"
    )

with zipfile.ZipFile(OUTPUT, "r") as archive:
    names = archive.namelist()

    if any("phase2_external" in n for n in names):
        raise RuntimeError("External cohort was accidentally packaged.")
    if any("/runs/" in n or n.startswith("runs/") for n in names):
        raise RuntimeError("Local run outputs were accidentally packaged.")
    if not all(any(n == r for n in names) for r in REQUIRED):
        raise RuntimeError("Package is missing required files.")

sha = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()

print("\nPACKAGE CREATED SUCCESSFULLY")
print("File:", OUTPUT)
print("Included files:", len(files) + 1)
print(f"Compressed size: {OUTPUT.stat().st_size / 1e6:.2f} MB")
print("Git commit:", commit)
print("Graph edge arrays:", len(edge_files))
print("2021-2023 cohort included: NO")
print("Local runs included: NO")
print("SHA256:", sha)
