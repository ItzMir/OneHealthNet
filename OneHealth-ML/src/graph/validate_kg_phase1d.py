#!/usr/bin/env python3
"""
Phase 1D - Graph validation and consolidation.

Reads everything from Phase 1B and Phase 1C, runs the full validation
suite, and writes a clean, unified view of the knowledge graph for
Phase 2 consumption.

Emits to data/graph/phase1d/:
  unified_kg_nodes.csv               (all nodes: features + concepts + processes + diseases)
  unified_kg_edges_predictive.csv    (feature->concept, concept->process, process->disease, concept->disease)
  unified_kg_edges_provenance.csv    (diagnostic criteria ONLY)
  per_disease_concept_masks.csv      (for Phase 2 patient-graph masking)
  graph_stats.json                   (comprehensive metrics)
  curator_signoff_queue.csv          (prioritized human-review list)
  phase1d_validation_report.json     (machine-checkable PASS/FAIL)
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
P1B = ROOT / "data" / "graph" / "phase1b"
P1C = ROOT / "data" / "graph" / "phase1c"
OUT = ROOT / "data" / "graph" / "phase1d"
OUT.mkdir(parents=True, exist_ok=True)


def load(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(path)
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def split_list(cell: str, sep: str = ";") -> list:
    return [x.strip() for x in cell.split(sep) if x.strip()]


def build_adjacency(edges_df: pd.DataFrame) -> dict:
    adj = defaultdict(set)
    for _, r in edges_df.iterrows():
        adj[r["source_id"]].add(r["target_id"])
    return adj


def weak_components(nodes, edges_df: pd.DataFrame) -> list:
    undirected = defaultdict(set)
    for _, r in edges_df.iterrows():
        undirected[r["source_id"]].add(r["target_id"])
        undirected[r["target_id"]].add(r["source_id"])
    seen, components = set(), []
    for node in nodes:
        if node in seen:
            continue
        comp, frontier = [], [node]
        while frontier:
            cur = frontier.pop()
            if cur in seen:
                continue
            seen.add(cur)
            comp.append(cur)
            for nxt in undirected.get(cur, ()):
                if nxt not in seen:
                    frontier.append(nxt)
        components.append(comp)
    return components


def has_cycle(nodes, adj: dict) -> bool:
    color = {}
    def dfs(n):
        color[n] = 1
        for nxt in adj.get(n, ()):
            c = color.get(nxt, 0)
            if c == 1:
                return True
            if c == 0 and dfs(nxt):
                return True
        color[n] = 2
        return False
    for n in nodes:
        if color.get(n, 0) == 0:
            if dfs(n):
                return True
    return False


def main() -> int:
    # ------------------------------------------------------------------
    # Load all inputs
    # ------------------------------------------------------------------
    feature_to_concept = load(P1B / "feature_to_concept_edges.csv")
    concept_nodes = load(P1B / "concept_nodes.csv")
    mapping_review = load(P1B / "mapping_review_queue.csv")

    disease_nodes = load(P1C / "disease_nodes.csv")
    process_nodes = load(P1C / "process_nodes.csv")
    evidence_registry = load(P1C / "evidence_registry.csv")
    ctp = load(P1C / "concept_to_process_edges.csv")
    ptd = load(P1C / "process_to_disease_edges.csv")
    ctd = load(P1C / "concept_to_disease_direct_edges.csv")
    diag = load(P1C / "diagnostic_criterion_edges.csv")

    with open(ROOT / "data" / "processed" / "leakage_map.json", "r", encoding="utf-8") as f:
        leakage_map = json.load(f)

    # ------------------------------------------------------------------
    # Node and evidence sets
    # ------------------------------------------------------------------
    feature_ids = set(feature_to_concept["source_id"])
    concept_ids = set(concept_nodes["concept_id"])
    process_ids = set(process_nodes["process_id"])
    disease_ids = set(disease_nodes["disease_id"])
    evidence_ids = set(evidence_registry["evidence_id"])
    all_node_ids = feature_ids | concept_ids | process_ids | disease_ids

    # Build a feature->concept lookup (for later semantic checks)
    feat_to_concept = dict(zip(feature_to_concept["source_id"], feature_to_concept["target_id"]))
    concept_to_feats = defaultdict(list)
    for f, c in feat_to_concept.items():
        concept_to_feats[c].append(f)

    # ------------------------------------------------------------------
    # Unify nodes and edges
    # ------------------------------------------------------------------
    unified_nodes = []
    for fid in feature_ids:
        unified_nodes.append({
            "node_id": fid, "node_type": "feature", "node_label": fid,
            "layer": "predictive", "source_file": "phase1b/feature_to_concept_edges.csv",
        })
    for _, r in concept_nodes.iterrows():
        unified_nodes.append({
            "node_id": r["concept_id"], "node_type": "concept",
            "node_label": r["concept_label"], "layer": "predictive",
            "source_file": "phase1b/concept_nodes.csv",
        })
    for _, r in process_nodes.iterrows():
        unified_nodes.append({
            "node_id": r["process_id"], "node_type": "process",
            "node_label": r["process_label"], "layer": "predictive",
            "source_file": "phase1c/process_nodes.csv",
        })
    for _, r in disease_nodes.iterrows():
        unified_nodes.append({
            "node_id": r["disease_id"], "node_type": "disease",
            "node_label": r["disease_label"], "layer": "predictive",
            "source_file": "phase1c/disease_nodes.csv",
        })
    unified_nodes_df = pd.DataFrame(unified_nodes).drop_duplicates(subset=["node_id"]).reset_index(drop=True)

    predictive_rows = []
    for _, r in feature_to_concept.iterrows():
        predictive_rows.append({
            "source_id": r["source_id"], "source_type": "feature",
            "relation": r["relation"], "target_id": r["target_id"], "target_type": "concept",
            "evidence_ids": "", "mechanism_strength": "",
            "graph_layer": "predictive", "review_status": "draft",
            "notes": r.get("notes", ""),
        })
    for _, r in ctp.iterrows():
        predictive_rows.append({
            "source_id": r["source_id"], "source_type": "concept",
            "relation": r["relation"], "target_id": r["target_id"], "target_type": "process",
            "evidence_ids": r["evidence_ids"], "mechanism_strength": "",
            "graph_layer": r["graph_layer"], "review_status": r["review_status"],
            "notes": r.get("notes", ""),
        })
    for _, r in ptd.iterrows():
        predictive_rows.append({
            "source_id": r["source_id"], "source_type": "process",
            "relation": r["relation"], "target_id": r["target_id"], "target_type": "disease",
            "evidence_ids": r["evidence_ids"], "mechanism_strength": r["mechanism_strength"],
            "graph_layer": r["graph_layer"], "review_status": r["review_status"],
            "notes": r.get("notes", ""),
        })
    for _, r in ctd.iterrows():
        predictive_rows.append({
            "source_id": r["source_id"], "source_type": "concept",
            "relation": r["relation"], "target_id": r["target_id"], "target_type": "disease",
            "evidence_ids": r["evidence_ids"], "mechanism_strength": "",
            "graph_layer": r["graph_layer"], "review_status": r["review_status"],
            "notes": r.get("notes", ""),
        })
    predictive_df = pd.DataFrame(predictive_rows)

    provenance_rows = []
    for _, r in diag.iterrows():
        provenance_rows.append({
            "source_id": r["source_id"], "source_type": "concept",
            "relation": r["relation"], "target_id": r["target_id"], "target_type": "disease",
            "evidence_ids": r["evidence_ids"], "criterion_type": r["criterion_type"],
            "graph_layer": r["graph_layer"], "review_status": r["review_status"],
            "notes": r.get("notes", ""),
        })
    provenance_df = pd.DataFrame(provenance_rows)

    unified_nodes_df.to_csv(OUT / "unified_kg_nodes.csv", index=False)
    predictive_df.to_csv(OUT / "unified_kg_edges_predictive.csv", index=False)
    provenance_df.to_csv(OUT / "unified_kg_edges_provenance.csv", index=False)

    # ------------------------------------------------------------------
    # HARD validation
    # ------------------------------------------------------------------
    hard_errors = []
    soft_warnings = []

    if len(feature_ids) != 104:
        hard_errors.append({"check": "feature_count", "expected": 104, "got": len(feature_ids)})

    # Endpoints exist
    for name, df in [("predictive", predictive_df), ("provenance", provenance_df)]:
        missing = set()
        for _, r in df.iterrows():
            if r["source_id"] not in all_node_ids:
                missing.add(r["source_id"])
            if r["target_id"] not in all_node_ids:
                missing.add(r["target_id"])
        if missing:
            hard_errors.append({"check": f"{name}_missing_endpoints", "ids": sorted(missing)})

    # Duplicate edges
    dup = predictive_df.duplicated(subset=["source_id", "relation", "target_id"], keep=False)
    if dup.any():
        hard_errors.append({
            "check": "duplicate_predictive_edges",
            "detail": predictive_df[dup][["source_id", "relation", "target_id"]].to_dict("records"),
        })

    # Self-loops
    self_loops = predictive_df[predictive_df["source_id"] == predictive_df["target_id"]]
    if len(self_loops):
        hard_errors.append({"check": "self_loops", "detail": self_loops.to_dict("records")})

    # Directional correctness
    expected_pairs = {("feature", "concept"), ("concept", "process"),
                      ("concept", "disease"), ("process", "disease")}
    bad_dir = [
        {"source": r["source_id"], "source_type": r["source_type"],
         "target": r["target_id"], "target_type": r["target_type"]}
        for _, r in predictive_df.iterrows()
        if (r["source_type"], r["target_type"]) not in expected_pairs
    ]
    if bad_dir:
        hard_errors.append({"check": "directional_violations", "detail": bad_dir})

    # No disease outgoing in predictive
    dis_out = predictive_df[predictive_df["source_type"] == "disease"]
    if len(dis_out):
        hard_errors.append({"check": "disease_has_outgoing_predictive", "detail": dis_out.to_dict("records")})

    # Evidence coverage
    strong_types = {"guideline", "consensus", "cohort"}
    strong_ids = set(
        evidence_registry[evidence_registry["citation_type"].isin(strong_types)]["evidence_id"]
    )
    missing_evidence = []
    for _, r in predictive_df.iterrows():
        if r["source_type"] == "feature":
            continue  # structural, no evidence expected
        ev = split_list(r["evidence_ids"])
        if not ev:
            missing_evidence.append(r.to_dict())
        else:
            unknown = [e for e in ev if e not in evidence_ids]
            if unknown:
                missing_evidence.append({"edge": r.to_dict(), "unknown_evidence": unknown})
    for _, r in provenance_df.iterrows():
        if not split_list(r["evidence_ids"]):
            missing_evidence.append({"layer": "provenance", **r.to_dict()})
    if missing_evidence:
        hard_errors.append({"check": "edges_missing_or_bad_evidence", "detail": missing_evidence})

    # Every feature has an outgoing concept edge
    feat_out = predictive_df[predictive_df["source_type"] == "feature"]
    orphan_features = sorted(feature_ids - set(feat_out["source_id"]))
    if orphan_features:
        hard_errors.append({"check": "features_without_concept", "detail": orphan_features})

    # Every concept has outgoing
    concept_out = predictive_df[predictive_df["source_type"] == "concept"]
    orphan_concepts = sorted(concept_ids - set(concept_out["source_id"]))
    if orphan_concepts:
        hard_errors.append({"check": "concepts_without_outgoing", "detail": orphan_concepts})

    # Every disease has incoming
    dis_in = predictive_df[predictive_df["target_type"] == "disease"]
    orphan_diseases = sorted(disease_ids - set(dis_in["target_id"]))
    if orphan_diseases:
        hard_errors.append({"check": "diseases_without_incoming", "detail": orphan_diseases})

    # Acyclicity
    adj = build_adjacency(predictive_df)
    if has_cycle(all_node_ids, adj):
        hard_errors.append({"check": "predictive_layer_has_cycle"})

    # ------------------------------------------------------------------
    # SOFT checks
    # ------------------------------------------------------------------
    components = weak_components(all_node_ids, predictive_df)
    component_count = len(components)
    if component_count > 1:
        small = [
            {"size": len(c), "nodes": sorted(c)}
            for c in sorted(components, key=len)
            if len(c) < 20
        ]
        soft_warnings.append({
            "check": "multiple_weak_components",
            "component_count": component_count,
            "small_components": small,
            "note": "Isolated subgraphs are usually intentional confounder nodes "
                    "(e.g., exam season). Confirm with curator whether they should "
                    "remain in the graph or be dropped from Phase 2.",
        })

    process_out = predictive_df[predictive_df["source_type"] == "process"]
    dead_end_processes = sorted(process_ids - set(process_out["source_id"]))
    if dead_end_processes:
        soft_warnings.append({
            "check": "dead_end_processes",
            "detail": dead_end_processes,
            "note": "Process nodes with no disease contribution. Expected for "
                    "confounders (e.g., ENV_EXAMINATION_SEASON). Confirm intent.",
        })

    # ------------------------------------------------------------------
    # Semantic checks: leakage_map vs graph risk-factor treatment
    # ------------------------------------------------------------------
    semantic_mismatches = []
    for _, r in ctd.iterrows():
        if r["relation"] != "risk_factor_for":
            continue
        concept_id = r["source_id"]
        disease_id = r["target_id"]
        disease_key = disease_id.replace("D_", "").lower()
        leak_key = None
        for k in leakage_map.keys():
            if k.replace("label_", "").lower() == disease_key:
                leak_key = k
                break
        if leak_key is None:
            continue
        leak_features = set(leakage_map[leak_key])
        features_for_concept = set(concept_to_feats.get(concept_id, []))
        overlap = sorted(features_for_concept & leak_features)
        if overlap:
            semantic_mismatches.append({
                "concept": concept_id,
                "disease": disease_id,
                "features_masked_in_tabular": overlap,
                "graph_relation": r["relation"],
                "issue": "Feature(s) masked for this disease in the deployed tabular "
                         "leakage_map.json, but the graph encodes the corresponding "
                         "concept as a risk_factor_for the same disease. The tabular "
                         "mask may be over-conservative, or the graph edge should be "
                         "downgraded. Requires clinician decision.",
            })

    # ------------------------------------------------------------------
    # Per-disease concept masks (for Phase 2 patient-graph masking)
    # ------------------------------------------------------------------
    mask_rows = []
    for _, r in diag.iterrows():
        cid = r["source_id"]
        did = r["target_id"]
        d_row = disease_nodes[disease_nodes["disease_id"] == did]
        d_label = d_row.iloc[0]["disease_label"] if len(d_row) else did
        c_row = concept_nodes[concept_nodes["concept_id"] == cid]
        c_label = c_row.iloc[0]["concept_label"] if len(c_row) else cid
        source_features = ";".join(sorted(concept_to_feats.get(cid, [])))
        mask_rows.append({
            "disease_id": did,
            "disease_label": d_label,
            "concept_id": cid,
            "concept_label": c_label,
            "source_features": source_features,
            "rationale": f"diagnostic_criterion_for {did} ({r['criterion_type']})",
            "evidence_ids": r["evidence_ids"],
        })
    mask_df = pd.DataFrame(mask_rows)
    mask_df.to_csv(OUT / "per_disease_concept_masks.csv", index=False)

    # ------------------------------------------------------------------
    # Curator signoff queue
    # ------------------------------------------------------------------
    queue = []

    # HIGH: needs_review features from Phase 1B
    for _, r in mapping_review.iterrows():
        if r["evidence_status"] == "needs_review":
            queue.append({
                "priority": "HIGH",
                "category": "mapping_needs_review",
                "item_type": "feature",
                "item_id": r["nhanes_variable"],
                "reason": "Feature flagged needs_review in Phase 1B",
                "suggestion": "Clinician confirms clinical concept and predictive role",
                "source_file": "phase1b/mapping_review_queue.csv",
            })

    # HIGH: semantic mismatches
    for m in semantic_mismatches:
        queue.append({
            "priority": "HIGH",
            "category": "leakage_map_vs_graph_mismatch",
            "item_type": "edge",
            "item_id": f"{m['concept']} --risk_factor_for--> {m['disease']}",
            "reason": m["issue"],
            "suggestion": "Decide: keep graph edge, remove tabular mask, or downgrade edge",
            "source_file": "phase1c/concept_to_disease_direct_edges.csv",
        })

    # MEDIUM: self-report diagnostic criteria
    for _, r in diag.iterrows():
        if r["criterion_type"] == "self_report_criterion":
            queue.append({
                "priority": "MEDIUM",
                "category": "self_report_as_diagnostic",
                "item_type": "edge",
                "item_id": f"{r['source_id']} --{r['relation']}--> {r['target_id']}",
                "reason": "Self-reported condition used as diagnostic criterion",
                "suggestion": "Confirm this is acceptable (it is the deployed label definition)",
                "source_file": "phase1c/diagnostic_criterion_edges.csv",
            })

    # MEDIUM: diseases at minimum primary-process count (== 3)
    for _, d_row in disease_nodes.iterrows():
        prim = ptd[(ptd["target_id"] == d_row["disease_id"]) & (ptd["mechanism_strength"] == "primary")]
        if len(prim) <= 3:
            queue.append({
                "priority": "MEDIUM",
                "category": "disease_at_minimum_primary_threshold",
                "item_type": "disease",
                "item_id": d_row["disease_id"],
                "reason": f"Only {len(prim)} primary process(es) contribute",
                "suggestion": "Clinician confirms no missing primary mechanisms",
                "source_file": "phase1c/process_to_disease_edges.csv",
            })

    # MEDIUM: dead-end processes
    for p in dead_end_processes:
        queue.append({
            "priority": "MEDIUM",
            "category": "dead_end_process",
            "item_type": "process",
            "item_id": p,
            "reason": "Process has no outgoing disease contribution",
            "suggestion": "Confirm this is intentional (confounder) or remove from graph",
            "source_file": "phase1c/process_nodes.csv",
        })

    # MEDIUM: edges with only weak evidence (textbook / documentation / equation)
    weak_only_edges = []
    for df_edges, name in [(ctp, "concept_to_process"),
                            (ptd, "process_to_disease"),
                            (ctd, "concept_to_disease_direct")]:
        for _, r in df_edges.iterrows():
            evs = set(split_list(r["evidence_ids"]))
            if not (evs & strong_ids):
                weak_only_edges.append((name, r))
    for name, r in weak_only_edges:
        queue.append({
            "priority": "MEDIUM",
            "category": "non_guideline_evidence",
            "item_type": "edge",
            "item_id": f"{r['source_id']} --{r['relation']}--> {r['target_id']}",
            "reason": f"Evidence: {r['evidence_ids']} (no guideline/consensus/cohort source)",
            "suggestion": "Confirm textbook evidence is acceptable for this edge",
            "source_file": f"phase1c/{name}.csv",
        })

    # LOW: missing standard codes (curation to-do)
    for _, r in mapping_review.iterrows():
        if r["evidence_status"] != "needs_review" and r["issues"]:
            queue.append({
                "priority": "LOW",
                "category": "missing_standard_codes",
                "item_type": "feature",
                "item_id": r["nhanes_variable"],
                "reason": r["issues"],
                "suggestion": "Assign LOINC / SNOMED codes in Phase 1E curation",
                "source_file": "phase1b/mapping_review_queue.csv",
            })

    # LOW: batch confirm draft edges
    queue.append({
        "priority": "LOW",
        "category": "batch_confirm_draft_edges",
        "item_type": "batch",
        "item_id": f"{len(predictive_df)} predictive edges",
        "reason": "All predictive edges are review_status=draft",
        "suggestion": "Batch approve OR spot-check; promotion to clinician_reviewed is "
                      "required before publication claims",
        "source_file": "phase1d/unified_kg_edges_predictive.csv",
    })

    queue_df = pd.DataFrame(queue)
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    queue_df["_p"] = queue_df["priority"].map(order)
    queue_df = queue_df.sort_values(["_p", "category", "item_id"]).drop(columns=["_p"]).reset_index(drop=True)
    queue_df.to_csv(OUT / "curator_signoff_queue.csv", index=False)

    # ------------------------------------------------------------------
    # Graph stats
    # ------------------------------------------------------------------
    relation_counts = predictive_df["relation"].value_counts().to_dict()
    type_triple_counts = (
        predictive_df.groupby(["source_type", "relation", "target_type"]).size().to_dict()
    )
    type_triple_counts = {f"{s}|{r}|{t}": int(v) for (s, r, t), v in type_triple_counts.items()}

    in_deg = Counter(predictive_df["target_id"])
    out_deg = Counter(predictive_df["source_id"])
    degree_stats = {}
    for nt, node_set in [("feature", feature_ids), ("concept", concept_ids),
                          ("process", process_ids), ("disease", disease_ids)]:
        ins = [in_deg.get(n, 0) for n in node_set]
        outs = [out_deg.get(n, 0) for n in node_set]
        degree_stats[nt] = {
            "count": len(node_set),
            "in_degree_mean": round(sum(ins) / max(len(ins), 1), 2),
            "in_degree_min": min(ins) if ins else 0,
            "in_degree_max": max(ins) if ins else 0,
            "out_degree_mean": round(sum(outs) / max(len(outs), 1), 2),
            "out_degree_min": min(outs) if outs else 0,
            "out_degree_max": max(outs) if outs else 0,
        }

    stats = {
        "node_counts": {
            "features": len(feature_ids),
            "concepts": len(concept_ids),
            "processes": len(process_ids),
            "diseases": len(disease_ids),
            "total": len(all_node_ids),
        },
        "edge_counts": {
            "predictive_total": int(len(predictive_df)),
            "provenance_total": int(len(provenance_df)),
            "by_relation": relation_counts,
            "by_type_triple": type_triple_counts,
        },
        "connectivity": {
            "component_count": component_count,
            "largest_component_size": max((len(c) for c in components), default=0),
            "components": [
                {"size": len(c), "sample_nodes": sorted(c)[:5]} for c in components
            ],
        },
        "acyclicity": {"predictive_layer_has_cycle": has_cycle(all_node_ids, adj)},
        "node_degree_stats": degree_stats,
        "semantic_mismatches": semantic_mismatches,
        "curator_queue_summary": queue_df.groupby("priority").size().to_dict(),
    }
    with open(OUT / "graph_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    # ------------------------------------------------------------------
    # Validation report
    # ------------------------------------------------------------------
    hard_checks = {
        "feature_count_104": len(feature_ids) == 104,
        "all_endpoints_exist": not any(e["check"].endswith("_missing_endpoints") for e in hard_errors),
        "no_duplicate_edges": not any(e["check"] == "duplicate_predictive_edges" for e in hard_errors),
        "no_self_loops": not any(e["check"] == "self_loops" for e in hard_errors),
        "directional_correctness": not any(e["check"] == "directional_violations" for e in hard_errors),
        "no_disease_outgoing_predictive": not any(e["check"] == "disease_has_outgoing_predictive" for e in hard_errors),
        "acyclic_predictive_layer": not any(e["check"] == "predictive_layer_has_cycle" for e in hard_errors),
        "all_edges_have_evidence": not any(e["check"] == "edges_missing_or_bad_evidence" for e in hard_errors),
        "all_features_have_concept": not any(e["check"] == "features_without_concept" for e in hard_errors),
        "all_concepts_have_outgoing": not any(e["check"] == "concepts_without_outgoing" for e in hard_errors),
        "all_diseases_have_incoming": not any(e["check"] == "diseases_without_incoming" for e in hard_errors),
    }
    soft_checks = {
        "single_connected_component": component_count == 1,
        "no_dead_end_processes": len(dead_end_processes) == 0,
    }

    verdict = "PASS" if all(hard_checks.values()) else "FAIL"
    if verdict == "PASS" and not all(soft_checks.values()):
        verdict = "PASS_WITH_WARNINGS"

    report = {
        "verdict": verdict,
        "hard_checks": hard_checks,
        "soft_checks": soft_checks,
        "errors": hard_errors,
        "warnings": soft_warnings,
        "outputs": {
            "unified_nodes": str((OUT / "unified_kg_nodes.csv").relative_to(ROOT)),
            "unified_predictive_edges": str((OUT / "unified_kg_edges_predictive.csv").relative_to(ROOT)),
            "unified_provenance_edges": str((OUT / "unified_kg_edges_provenance.csv").relative_to(ROOT)),
            "per_disease_concept_masks": str((OUT / "per_disease_concept_masks.csv").relative_to(ROOT)),
            "graph_stats": str((OUT / "graph_stats.json").relative_to(ROOT)),
            "curator_signoff_queue": str((OUT / "curator_signoff_queue.csv").relative_to(ROOT)),
        },
    }
    with open(OUT / "phase1d_validation_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # ------------------------------------------------------------------
    # Console
    # ------------------------------------------------------------------
    print("=" * 78)
    print(f"PHASE 1D GRAPH VALIDATION   [{verdict}]")
    print("=" * 78)
    print("Nodes:")
    for k in ["features", "concepts", "processes", "diseases", "total"]:
        print(f"  {k:12s}: {stats['node_counts'][k]}")
    print()
    print("Edges:")
    print(f"  predictive  : {stats['edge_counts']['predictive_total']}")
    for triple, n in sorted(stats["edge_counts"]["by_type_triple"].items()):
        print(f"    {triple:32s}: {n}")
    print(f"  provenance  : {stats['edge_counts']['provenance_total']}")
    print()
    print("Hard checks (must pass):")
    for k, v in hard_checks.items():
        print(f"  {'[PASS]' if v else '[FAIL]'}  {k}")
    print()
    print("Soft checks (warn if fail):")
    for k, v in soft_checks.items():
        print(f"  {'[PASS]' if v else '[WARN]'}  {k}")
    print()
    if semantic_mismatches:
        print(f"Semantic mismatches (leakage_map vs graph): {len(semantic_mismatches)}")
        for m in semantic_mismatches:
            print(f"  {m['concept']} -> {m['disease']}  "
                  f"(masked features: {m['features_masked_in_tabular']})")
        print()
    print(f"Curator signoff queue: {len(queue_df)} items  "
          f"({stats['curator_queue_summary']})")
    print()
    if components:
        print(f"Components: {component_count} total, "
              f"largest = {max(len(c) for c in components)} nodes")
        if component_count > 1:
            for c in sorted(components, key=len):
                if len(c) < 20:
                    print(f"  small component ({len(c)}): {sorted(c)}")
        print()
    if hard_errors:
        print("ERRORS:")
        for e in hard_errors:
            print(json.dumps(e, indent=2))
    if soft_warnings:
        print("WARNINGS:")
        for w in soft_warnings:
            print(json.dumps(w, indent=2))
    print()
    print("Outputs written to:", OUT.relative_to(ROOT))
    return 0 if verdict != "FAIL" else 2


if __name__ == "__main__":
    sys.exit(main())