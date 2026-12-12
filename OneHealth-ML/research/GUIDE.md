# OneHealth-ML — Step-by-step guide (gate experiment)

Legend:  **[VS Code]** edit/read files locally · **[PowerShell]** run in the VS Code terminal (Windows) · **[Kaggle]** GPU notebook · **[Browser]** website

## What the audits already told us (so you know why we do this)
* The diabetes AUROC of 0.9675 is a **skip-pattern leak**, not a better model. NHANES asks DID040 / DIQ080 only of people who said they have diabetes, and DIQ160 only of people who did not.
  So *whether the answer is missing* gives the label away: DID040 present → 100 % diabetic (13.5 % of rows); DIQ160 missing → 89.7 % diabetic.
  The GNN feeds explicit missing-flags, and its diabetes mask hid only HbA1c and glucose.
* Real graph paths exist from DID040 and DIQ160 to D_DIABETES, so they were exploitable. DIQ080, sodium, osmolality and BUN have **no** path to diabetes/MetS (verified on the edge files).
  BUN does reach CKD (via renal filtration), so the "BUN only goes to hypertension" statement in your summary is not what the edge files contain.
* No other (disease, feature) pair among 7 × 104 has a missingness AUROC deviating from 0.5 by ≥ 0.15, apart from KIQ025 for CKD (already masked in both models).
* The fix is **not** to rebuild Phase 1C–2. One policy file (strict = deployed tabular map ∩ 104 inputs) feeds both models; masked features get value 0 AND missing = 1.

## Known issues to keep in mind
1. `train_phase3.py` uses a constant learning rate and no warm-up/cosine scheduler, while your summary says warm-up + cosine. The new runners use warm-up + cosine for both models (same code).
2. `build_view_batch` adds CPU edge tensors to GPU offsets. My runner moves the schema tensors to the device first, so it is safe either way.
3. Fold 3 (train 2005-10) lacks 9 features that did not exist yet (RIDRETH3, BMXHIP, ALQ142, …). They are treated as "unavailable" (value 0, flagged missing) in that fold.
4. The tabular runner is a **matched** recipe: no auxiliary MetS head, per-disease-mean BCE. Expect a number slightly different from the deployed 0.8265; the aux head becomes a later ablation.
5. **I could not run PyTorch in my sandbox.** The numpy parts (folds, preprocessing, audits, graph shuffling, aggregation, packaging) were tested on your real files; `fit.py`, `run_gnn_fold.py`, `run_tabular_fold.py` were only syntax-checked. Step 3 (smoke test) is mandatory; send me any traceback.

## Step 0 — Put the files in the project  [VS Code + PowerShell]
Unzip `research.zip` so the folder sits at the **project root** (next to `src\` and `data\`):
```powershell
cd C:\path\to\OneHealth-ML
Expand-Archive -Path $HOME\Downloads\research.zip -DestinationPath . -Force
git checkout -b paper1-foundation
Add-Content .gitignore "`nruns/`nonehealth_research_kaggle.zip"
```
Use the `.venv-3.12` environment (torch CPU + PyG + sklearn). Do not upgrade numpy:
```powershell
.\.venv-3.12\Scripts\Activate.ps1
python -c "import numpy, pandas, sklearn, torch, torch_geometric; print(numpy.__version__)"   # if pandas is missing: pip install pandas
```

## Step 1 — Run the two audits  [PowerShell]
```powershell
python research\tools\audit_mask_parity.py --leakage-map data\processed\leakage_map.json --node-index data\graph\phase2\schema\node_index.json --disease-order data\graph\phase2\schema\disease_order.json --mask-plan data\graph\phase2\schema\mask_plan.json --out research\mask_parity.csv
python research\tools\skip_pattern_audit.py --phase2 data\graph\phase2 --out research\skip_pattern_audit.csv
```
Expected: 3 `VISIBLE_REACHABLE` pairs (DID040, DIQ160 → diabetes; MCQ300A → CVD, an intentional difference: family history is a legitimate risk factor), and the skip-pattern table listing DIQ160/DID040/DIQ080 for diabetes. The first command exits with code 1 on purpose when it finds a reachable gap.

## Step 2 — Build the shared mask policy  [PowerShell]
```powershell
python research\tools\make_mask_policy.py --leakage-map data\processed\leakage_map.json --node-index data\graph\phase2\schema\node_index.json --out-dir research\policy
```
Prints `schema_hash d1b6e723baa8d0c5` (same as the shipped files). `strict` is the matched baseline; `lenient` additionally unmasks CVD family history and HTN pulse (never the diabetes skip-pattern items).

## Step 3 — Smoke tests on CPU  [PowerShell]  (a few minutes each)
```powershell
python research\tabular\run_tabular_fold.py --fold 6 --seed 1 --smoke --policy research\policy\policy_strict.json --out runs\smoke_tab
python research\graph\run_gnn_fold.py --model rgcn --fold 6 --seed 1 --smoke --mask-plan research\policy\mask_plan_strict.json --out runs\smoke_gnn
```
Pass = both print "wrote runs\...\result.json". AUROCs are meaningless here (1 epoch, 400 rows). If anything fails, paste me the traceback before going on.

## Step 4 — Package for Kaggle  [PowerShell → Browser]
```powershell
python research\tools\package_research.py
```
**[Browser]** kaggle.com → Datasets → New Dataset → upload `onehealth_research_kaggle.zip`, name it `onehealth-research`, keep it private.

## Step 5 — Run the gate experiment  [Kaggle]
1. New Notebook → File → Import Notebook → `research\kaggle_gate_experiment.ipynb`. Add Data → your `onehealth-research` dataset. Settings: Accelerator **GPU T4**, **Internet ON**.
2. Run cells in order. Cell 4 is the **sanity gate**: the R-GCN diabetes AUROC on fold 6 must be roughly tabular-level (≈ 0.85-0.90). If it is still > 0.93, stop and tell me.
3. Then run cell 5 (tabular, 4 folds × 5 seeds — fast) and cell 6 (R-GCN real vs shuffled graph, folds 4 and 6 × 3 seeds = 12 runs). Check your GPU quota first; runs are resumable, so you can stop and re-run the notebook later.
4. Cell 7 aggregates. **Save Version → Save & Run All (Commit)** so the Output tab keeps `gate_results.zip` and `summary.csv`.

## Step 6 — Bring the results back  [Browser → PowerShell]
Download `summary.csv` and `gate_results.zip`; unzip the latter into `runs\`. Send me `summary.csv` (and the `result.json` of any run that looks odd).

## Step 7 — Pre-register the decision rules BEFORE looking at results  [VS Code]
Create `research\protocol\analysis_plan.md` with these rules (edit if you disagree, but fix them first):
* **G1 sanity:** GNN diabetes AUROC on fold 6 < 0.93.
* **G2 graph test:** real graph beats the shuffled graph in ≥ 5 of 6 paired (fold, seed) runs **and** mean difference ≥ +0.003 mean AUROC.
* **G3 vs tabular:** "GNN better" only if it beats tabular in ≥ 5 of 6 paired runs **and** by ≥ +0.003. Otherwise report "no accuracy advantage".
* The 2021-23 cohort is evaluated only with `--fold final --eval-external`, once per final configuration.

**What the outcomes mean.** G2 fails → the graph is not the accuracy lever: keep the KG as the provenance/audit tool for Paper 1, and spend the effort on tabular levers (numeric embeddings, missing-indicators, derived features auto-masked via the graph, pre-training). G2 passes → extend to HGT, all 4 folds, 5 seeds, then the final run.

## After the gate (I write these next, once you send results)
Matched GBDT / FT-Transformer / TabNet benchmark on the same folds and policy → the ceiling. Then the tabular levers as separate ablations; then the leakage-ladder and mask-position experiments.

## File map
| File | Runs on | Purpose |
|---|---|---|
| `tools/audit_mask_parity.py` | PowerShell | mask differences + directed-path reachability |
| `tools/skip_pattern_audit.py` | PowerShell | missingness-as-label-leak audit |
| `tools/make_mask_policy.py` | PowerShell | one mask policy for both models |
| `tools/splits.py`, `fold_data.py`, `train_utils.py`, `schema_guard.py`, `graph_controls.py` | imported | folds, per-fold preprocessing, metrics, order guards, shuffled graphs |
| `common/fit.py` | imported | shared PyTorch training loop |
| `graph/run_gnn_fold.py`, `tabular/run_tabular_fold.py` | PowerShell (smoke) + Kaggle | one run = one (model, graph, policy, fold, seed) |
| `tools/aggregate_results.py` | Kaggle + PowerShell | mean ± SD and paired differences |
| `tools/package_research.py` | PowerShell | builds the Kaggle zip |
| `kaggle_gate_experiment.ipynb` | Kaggle | the gate experiment |
