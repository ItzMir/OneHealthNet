"""
Guards against the silent index-ordering bugs found in Phase 2
(feature columns sorted alphabetically while feature nodes were in file order;
disease_order.json sorted while node_index was in file order).

Use: build ONE ordered list per node type from node_index.json, store its hash next
to every array/model, and assert on load.
"""
import hashlib
import json


def ordered_names(node_index_type):
    """node_index[type] = {node_id: index}. Returns names sorted by index; indices must be 0..n-1."""
    idx = sorted(node_index_type.values())
    assert idx == list(range(len(idx))), "node indices are not a dense 0..n-1 range"
    return [k for k, _ in sorted(node_index_type.items(), key=lambda kv: kv[1])]


def schema_hash(*ordered_lists):
    h = hashlib.sha256()
    for lst in ordered_lists:
        h.update(json.dumps(list(lst)).encode())
        h.update(b"|")
    return h.hexdigest()[:16]


def assert_same_order(a, b, what="order"):
    a, b = list(a), list(b)
    if a != b:
        diff = [(i, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y][:5]
        raise AssertionError(f"{what} mismatch (len {len(a)} vs {len(b)}); first diffs: {diff}")
