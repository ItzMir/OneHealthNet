# Phase 0 results (20261221_185917)

| Step | Status | Detail |
|---|---|---|
| Git state | PASS | 2 repo(s) recorded -> git_state.txt. Check 'uncommitted' and 'unpushed' sections! |
| Backup | PASS | Copied to backup_snapshot (2320.3 MB). DHS-Data and git history NOT copied. |
| Backup (local RAG) | PASS | Copied C:\Mir\OneHealthNet-Local |
| Python | INFO | C:\Mir\OneHealthNet\OneHealthNet System\backend\.venv\Scripts\python.exe |
| Python version | INFO | Python 3.13.5 |
| Inventory (DB, tables, RAG, model hashes) | PASS | phase0_inventory.json + inventory_console.txt |
| Frontend npm ci | PASS | frontend_npm_ci.log |
| Frontend build | PASS | frontend_build.log (note bundle sizes) |
| Frontend audit (prod deps) | PASS | frontend_audit.log |
| pip check | FAIL | backend_pip_check.log |
| Backend tests (pytest) | PASS | 176 passed, 1 warning in 256.89s (0:04:16) |
| Alembic: fresh DB -> head | PASS | backend_alembic_fresh.log |
| Schema parity (tables and columns) | PASS | schema_parity.txt |
| API /api/health | PASS | responded; /api/health/model saved to api_health_model.json (note: this route is public) |
| Hygiene listing | INFO | hygiene.txt (listing only; nothing deleted or rotated) |
