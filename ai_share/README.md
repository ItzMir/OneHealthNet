# OneHealthNet AI Share Context Bundle

Created: 2026-12-25 16:39:01 +06:00

This folder contains a curated snapshot for code/project-context review.

## Contents
- CURRENT_APP_SOURCE: current FastAPI backend and Vue frontend source, tests and migrations.
- LOCAL_RAG_CIDE: active index metadata, unified rules, CIDE checkpoints, builder source and reports where found.
- ML_RESEARCH_SOURCE: selected OneHealth-ML source, configuration, tests and research documentation where the local repository was found.
- PHASE0_AUDIT: Phase 0 audit files where found.
- RUNTIME_DIAGNOSTICS: dependency/runtime versions, Ollama availability, API health, sanitized allowlisted settings and Git snapshots.
- FILE_MANIFEST.csv: copied file paths, source paths, sizes and SHA-256 checksums.
- EXCLUDED_FILES.csv: files deliberately not copied by the safety filter.

## Safety exclusions
No .env file, database, PDF, ZIP, raw dataset, patient upload, virtual environment, node_modules, cache, model weights or model binary was copied. Model artifacts are inventoried by path, size and SHA-256 only where their directories were found. Per-file copy limit: 25 MiB.

## Counts
Copied files: 913
Excluded files logged: 259
Copied size (bytes): 190241065
ML repository found: C:\Mir\OneHealthNet\OneHealth-ML

Review FILE_MANIFEST.csv and EXCLUDED_FILES.csv before uploading. Do not add any secrets or patient data.
