"""
Step 0 audit: for every disease, compare the tabular leakage mask with the KG mask.

Reports, per (disease, feature):
  VISIBLE_REACHABLE  masked in tabular, NOT masked in KG, and a directed KG path
                     feature -> ... -> disease exists (<= --max-hops)  -> REAL leak risk
  VISIBLE_NO_PATH    masked in tabular, NOT masked in KG, but no directed path
                     -> cannot influence that disease's logit (benign)
  MASKED_IN_KG       masked in KG, NOT masked in tabular -> KG disadvantaged
  (agreement is not listed)
Reachability uses the edge_index_<src>__<rel>__<dst>.npy files next to mask_plan.json, forward
direction only (both R-GCN and HGT use forward relations only; no reverse edges).
NOTE: path analysis does not cover SKIP-PATTERN leaks (missingness); run skip_pattern_audit.py too.
Tabular-masked names that are not among the 104 input features are listed separately
(they cannot matter for either model).

ASSUMED FILE FORMATS (the script fails loudly if they do not hold):
  leakage_map.json   {"label_diabetes": [feature names...], ...}
  node_index.json    {"feature": {"LBXGH": 0, ...}, "disease": {"D_DIABETES": 0, ...}, ...}
  disease_order.json ["D_DIABETES", ...] or [{"disease_id": "D_DIABETES", ...}, ...]
                      (must equal node_index["disease"] by index)
  mask_plan.json     {"D_DIABETES": [feature indices OR feature names], ...}

Usage:
  python audit_mask_parity.py --leakage-map data/processed/leakage_map.json \
     --node-index data/graph/phase2/schema/node_index.json \
     --disease-order data/graph/phase2/schema/disease_order.json \
     --mask-plan data/graph/phase2/schema/mask_plan.json \
     [--known-isolated LBXSNASI LBXSOSSI LBXSBU] --out mask_parity.csv
"""
import argparse
import csv
import glob
import json
import os
import re
import sys
from collections import defaultdict

import numpy as np

from schema_guard import ordered_names, assert_same_order


def disease_to_label_key(disease_id):          # D_METABOLIC_SYNDROME -> label_metabolic_syndrome
    assert disease_id.startswith("D_"), disease_id
    return "label_" + disease_id[2:].lower()


def load_relations(schema_dir):
    rels = {}
    for p in glob.glob(os.path.join(schema_dir, "edge_index_*.npy")):
        parts = re.sub(r"^edge_index_|\.npy$", "", os.path.basename(p)).split("__")
        if len(parts) == 3:
            rels[tuple(parts)] = np.load(p)
    if not rels:
        sys.exit(f"no edge_index_*__*__*.npy files in {schema_dir}")
    return rels


def reachable_diseases(rels, feature_idx, max_hops=3):
    """Directed BFS from one feature node; returns set of disease node indices reached."""
    adj = defaultdict(lambda: defaultdict(set))          # (type, idx) -> {(type, idx)}
    for (st, _rel, dt), ei in rels.items():
        for s_, d_ in ei.T:
            adj[(st, int(s_))][dt].add(int(d_))
    frontier, seen, found = {("feature", feature_idx)}, {("feature", feature_idx)}, set()
    for _ in range(max_hops):
        nxt = set()
        for node in frontier:
            for dt, targets in adj[node].items():
                for t in targets:
                    if (dt, t) not in seen:
                        seen.add((dt, t)); nxt.add((dt, t))
                        if dt == "disease":
                            found.add(t)
        frontier = nxt
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--leakage-map", required=True)
    ap.add_argument("--node-index", required=True)
    ap.add_argument("--disease-order", required=True)
    ap.add_argument("--mask-plan", required=True)
    ap.add_argument("--edge-dir", default=None,
                    help="folder with edge_index_*.npy (default: folder of --mask-plan)")
    ap.add_argument("--max-hops", type=int, default=3, help="message-passing layers in the GNN")
    ap.add_argument("--known-isolated", nargs="*", default=[],
                    help="(fallback) features known to have no path; ignored when edges are found")
    ap.add_argument("--out", default="mask_parity.csv")
    a = ap.parse_args()

    leak = json.load(open(a.leakage_map))
    node_index = json.load(open(a.node_index))
    plan = json.load(open(a.mask_plan))

    features = ordered_names(node_index["feature"])
    diseases = ordered_names(node_index["disease"])
    order = [x["disease_id"] if isinstance(x, dict) else x for x in json.load(open(a.disease_order))]
    assert_same_order(order, diseases, "disease_order.json vs node_index")
    fset = set(features)
    import os as _os
    rels = load_relations(a.edge_dir or _os.path.dirname(_os.path.abspath(a.mask_plan)))
    fidx = node_index["feature"]
    reach = {f: reachable_diseases(rels, fidx[f], a.max_hops) for f in features}
    dis_idx = node_index["disease"]

    rows, n_risk, n_gap = [], 0, 0
    for d in diseases:
        key = disease_to_label_key(d)
        if key not in leak:
            sys.exit(f"{key} missing from leakage_map.json")
        tab_all = set(leak[key])
        tab = tab_all & fset
        raw = plan.get(d, [])
        kg = {features[x] if isinstance(x, int) else x for x in raw}
        unknown = kg - fset
        if unknown:
            sys.exit(f"{d}: mask_plan names not in feature nodes: {sorted(unknown)}")
        print(f"\n{d}: tabular masks {len(tab)} of the 104 inputs "
              f"(+{len(tab_all - fset)} names outside the input), KG masks {len(kg)}")
        for f in sorted(tab - kg):
            status = "VISIBLE_REACHABLE" if dis_idx[d] in reach[f] else "VISIBLE_NO_PATH"
            n_risk += status == "VISIBLE_REACHABLE"
            rows.append([d, f, status, True, False]); print(f"  {status:18s} {f}")
        for f in sorted(kg - tab):
            n_gap += 1
            rows.append([d, f, "MASKED_IN_KG", False, True]); print(f"  {'MASKED_IN_KG':18s} {f}")
        for f in sorted(tab_all - fset):
            rows.append([d, f, "TABULAR_NAME_NOT_IN_INPUT", True, False])

    with open(a.out, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["disease", "feature", "status", "tabular_masked", "kg_masked"])
        w.writerows(rows)
    print(f"\nSUMMARY: {n_risk} unresolved VISIBLE_REACHABLE pairs, {n_gap} MASKED_IN_KG pairs -> {a.out}")
    sys.exit(1 if n_risk else 0)


if __name__ == "__main__":
    main()
