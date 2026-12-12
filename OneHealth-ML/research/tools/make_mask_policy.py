"""
Single source of truth for per-disease leakage masks, shared by the GNN and the tabular model.

Starts from the deployed tabular map (data/processed/leakage_map.json), keeps the names that are among the
104 inputs, and writes for each variant:
  policy_<variant>.json      {disease_id: [feature names]}          (tabular runner reads this)
  mask_plan_<variant>.json   {disease_id: [feature node indices]}   (GNN runner reads this; same format as mask_plan.json)
  policy_<variant>.meta.json schema hash + the reasons for every override

Variants
  strict   = deployed tabular map restricted to the 104 inputs (the matched-comparison baseline)
  lenient  = strict minus label-ADJACENT RISK FACTORS that are not diagnostic criteria:
               D_CVD: MCQ300A, MCQ300C (family history)   D_HYPERTENSION: BPXPLS, BPXPULS (pulse)
             Never relaxed: DIQ160/DID040/DIQ080 for diabetes - their MISSINGNESS encodes the label
             (see skip_pattern_audit.py).
Masked features are also flagged missing in both models' input views, so missingness of a masked feature is hidden too.
"""
import argparse, json, os
from schema_guard import ordered_names, schema_hash

LENIENT_DROP = {
    "D_CVD": ["MCQ300A", "MCQ300C"],
    "D_HYPERTENSION": ["BPXPLS", "BPXPULS"],
}
NEVER_RELAX = {"D_DIABETES": ["DIQ160", "DID040", "DIQ080"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--leakage-map", required=True)
    ap.add_argument("--node-index", required=True)
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    leak = json.load(open(a.leakage_map)); ni = json.load(open(a.node_index))
    feats = ordered_names(ni["feature"]); dis = ordered_names(ni["disease"]); fset = set(feats)
    h = schema_hash(feats, dis)
    os.makedirs(a.out_dir, exist_ok=True)
    for variant in ("strict", "lenient"):
        pol, notes = {}, {}
        for d in dis:
            names = [f for f in leak["label_" + d[2:].lower()] if f in fset]
            if variant == "lenient":
                drop = [f for f in LENIENT_DROP.get(d, []) if f in names]
                assert not (set(drop) & set(NEVER_RELAX.get(d, []))), "tried to relax a skip-pattern leak"
                names = [f for f in names if f not in drop]
                if drop:
                    notes[d] = f"unmasked label-adjacent risk factors: {drop}"
            pol[d] = sorted(names)
        plan = {d: sorted(feats.index(f) for f in pol[d]) for d in dis}
        json.dump(pol, open(f"{a.out_dir}/policy_{variant}.json", "w"), indent=1)
        json.dump(plan, open(f"{a.out_dir}/mask_plan_{variant}.json", "w"))
        json.dump({"variant": variant, "schema_hash": h, "notes": notes,
                   "counts": {d: len(pol[d]) for d in dis}}, open(f"{a.out_dir}/policy_{variant}.meta.json", "w"), indent=1)
        print(variant, {d: len(pol[d]) for d in dis})
    print("schema_hash", h)


if __name__ == "__main__":
    main()
