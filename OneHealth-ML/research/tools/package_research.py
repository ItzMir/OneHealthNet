"""
Zip exactly what Kaggle needs (forward-slash paths, no .pt / raw data / pycache) into onehealth_research_kaggle.zip.
Run from the project root (PowerShell):   python research/tools/package_research.py
"""
import os, sys, zipfile

INCLUDE = ["research", "src", os.path.join("data", "graph", "phase2"), os.path.join("data", "graph", "phase2_external")]
SKIP_DIRS = {"__pycache__", ".git", ".venv-1", ".venv-3.12", "runs"}
SKIP_EXT = {".pt", ".pyc", ".zip"}


def main(out="onehealth_research_kaggle.zip"):
    n, size = 0, 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for top in INCLUDE:
            if not os.path.isdir(top):
                sys.exit(f"missing folder {top} - run this from the project root")
            for root, dirs, files in os.walk(top):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for f in files:
                    if os.path.splitext(f)[1] in SKIP_EXT:
                        continue
                    p = os.path.join(root, f)
                    z.write(p, p.replace(os.sep, "/")); n += 1; size += os.path.getsize(p)
    print(f"{out}: {n} files, {size/1e6:.1f} MB uncompressed")


if __name__ == "__main__":
    main()
