"""
Control graphs for the 'does the knowledge graph actually help?' test.

If the real KG does not beat a degree-preserving shuffled KG (same node degrees,
same edge counts, wrong biology), the graph structure is not what is helping.

edge_index: int array of shape (2, E) = [src_indices; dst_indices] for ONE relation.
"""
import zlib

import numpy as np


def degree_preserving_shuffle(edge_index, seed=0, swaps_per_edge=10, allow_self_loops=False):
    """Double-edge swap: (a->b),(c->d) becomes (a->d),(c->b). Keeps every node's
    in- and out-degree; never creates duplicates."""
    ei = np.asarray(edge_index, dtype=np.int64)
    assert ei.ndim == 2 and ei.shape[0] == 2
    E = ei.shape[1]
    if E < 2:
        return ei.copy()
    rng = np.random.default_rng(seed)
    src, dst = ei[0].copy(), ei[1].copy()
    existing = set(zip(src.tolist(), dst.tolist()))
    assert len(existing) == E, "input relation already contains duplicate edges"
    for _ in range(swaps_per_edge * E):
        i, j = rng.integers(0, E, size=2)
        if i == j:
            continue
        a, b, c, d = int(src[i]), int(dst[i]), int(src[j]), int(dst[j])
        if a == c or b == d:
            continue
        if (a, d) in existing or (c, b) in existing:
            continue
        if not allow_self_loops and (a == d or c == b):
            continue
        existing.difference_update([(a, b), (c, d)])
        existing.update([(a, d), (c, b)])
        dst[i], dst[j] = d, b
    out = np.stack([src, dst])
    _check(ei, out)
    return out


def random_graph(edge_index, n_src, n_dst, seed=0):
    """Same number of edges, endpoints drawn uniformly (degrees NOT preserved)."""
    E = np.asarray(edge_index).shape[1]
    assert E <= n_src * n_dst
    rng = np.random.default_rng(seed)
    pairs = set()
    while len(pairs) < E:
        pairs.add((int(rng.integers(n_src)), int(rng.integers(n_dst))))
    return np.array(sorted(pairs), dtype=np.int64).T


def shuffle_relations(edge_dict, relations, seed=0):
    """edge_dict: {relation_name: (2,E) array}. Shuffles only the listed relations."""
    out = {}
    for k, v in edge_dict.items():
        out[k] = degree_preserving_shuffle(v, seed=seed + zlib.crc32(k.encode()) % 100000) if k in relations else v
    return out


def _check(old, new):
    assert old.shape == new.shape
    for row in (0, 1):
        assert np.array_equal(np.bincount(old[row], minlength=old.max() + 1),
                              np.bincount(new[row], minlength=old.max() + 1)), "degree changed"
    assert len(set(zip(new[0].tolist(), new[1].tolist()))) == new.shape[1], "duplicate edges"
