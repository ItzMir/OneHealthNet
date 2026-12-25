"""R-GCN baseline for the OneHealth KG.

Readout: per-disease query attention pooling over the disease node's
incoming neighbors. This mirrors OneHealth-Net's per-disease query attention
and prevents mean-pool dilution of diagnostic signal.
"""
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch_geometric.nn import HeteroConv, SAGEConv

NODE_TYPES = ["feature", "concept", "process", "disease"]
RELATIONS = [
    ("feature", "maps_to", "concept"),
    ("concept", "measures", "process"),
    ("process", "contributes_to", "disease"),
    ("concept", "associated_with", "disease"),
    ("concept", "risk_factor_for", "disease"),
]
NODE_COUNTS = {"feature": 104, "concept": 98, "process": 30, "disease": 7}
NUM_DISEASES = 7


class OneHealthRGCN(nn.Module):
    def __init__(self, schema_tensors: dict, disease_order_ids: list,
                 feature_dim: int = 3, hidden: int = 128,
                 num_layers: int = 3, dropout: float = 0.2, attn_heads: int = 4):
        super().__init__()
        self.hidden = hidden
        self.disease_order_ids = disease_order_ids

        self.feature_tok_w = nn.Parameter(torch.randn(104, hidden) * 0.02)
        self.feature_tok_b = nn.Parameter(torch.zeros(104, hidden))
        self.miss_emb = nn.Embedding(2, hidden)
        self.mask_emb = nn.Embedding(2, hidden)

        self.concept_emb = nn.Embedding(NODE_COUNTS["concept"], hidden)
        self.process_emb = nn.Embedding(NODE_COUNTS["process"], hidden)
        self.disease_emb = nn.Embedding(NODE_COUNTS["disease"], hidden)

        self.convs = nn.ModuleList([
            HeteroConv({rel: SAGEConv(hidden, hidden) for rel in RELATIONS},
                       aggr="sum")
            for _ in range(num_layers)
        ])
        self.norms = nn.ModuleList([
            nn.ModuleDict({t: nn.LayerNorm(hidden) for t in NODE_TYPES})
            for _ in range(num_layers)
        ])

        self.disease_queries = nn.Parameter(torch.randn(NUM_DISEASES, hidden) * 0.02)
        self.disease_attns = nn.ModuleList([
            nn.MultiheadAttention(hidden, attn_heads, dropout=dropout,
                                   batch_first=True)
            for _ in range(NUM_DISEASES)
        ])
        self.disease_heads = nn.ModuleList([
            nn.Linear(hidden, 1) for _ in range(NUM_DISEASES)
        ])
        self.dropout = dropout

        self._build_neighbor_positions(schema_tensors)

    def _build_neighbor_positions(self, schema_tensors: dict):
        """For each disease d, record: (a) local schema edge positions whose
        target is d, grouped by (src_type, relation); (b) the total number of
        local schema edges per (src_type, relation)."""
        self.disease_neighbors = {}
        self.disease_E_local = {}
        for d_idx, d_id in enumerate(self.disease_order_ids):
            by_group = {}
            for (src_t, rel, dst_t), ei in schema_tensors.items():
                if dst_t != "disease":
                    continue
                tgt = ei[1]
                positions = (tgt == d_idx).nonzero(as_tuple=True)[0].tolist()
                if positions:
                    by_group[(src_t, rel)] = positions
                    self.disease_E_local[(src_t, rel)] = int(ei.shape[1])
            self.disease_neighbors[d_id] = by_group

    def _tokenize_features(self, x_feature: torch.Tensor, batch_size: int) -> torch.Tensor:
        B = batch_size
        feat_val = x_feature[:, 0:1]
        feat_miss = x_feature[:, 1:2].long().squeeze(-1)
        feat_mask = x_feature[:, 2:3].long().squeeze(-1)
        h = feat_val * self.feature_tok_w.repeat(B, 1) + self.feature_tok_b.repeat(B, 1)
        return h + self.miss_emb(feat_miss) + self.mask_emb(feat_mask)

    def _readout(self, h_dict: dict, edge_index_dict: dict,
                 batch_size: int, device: torch.device) -> torch.Tensor:
        B = batch_size
        logits = []
        for d_idx, d_id in enumerate(self.disease_order_ids):
            groups = []
            for (src_t, rel), positions in self.disease_neighbors[d_id].items():
                K = len(positions)
                k_arr = torch.tensor(positions, dtype=torch.long, device=device)
                E_local = self.disease_E_local[(src_t, rel)]
                # Patient p's edge k sits at p * E_local + k in the batched array.
                edge_positions = (
                    torch.arange(B, device=device).unsqueeze(1) * E_local
                    + k_arr.unsqueeze(0)
                ).reshape(-1)  # [B*K], ordered patient-major
                n_batched = edge_index_dict[(src_t, rel, "disease")].shape[1]
                assert edge_positions.max().item() < n_batched, \
                    f"edge_position {edge_positions.max().item()} >= {n_batched}"
                src_nodes = edge_index_dict[(src_t, rel, "disease")][0][edge_positions]
                h_src = h_dict[src_t][src_nodes].view(B, K, self.hidden)  # [B, K, hidden]
                groups.append(h_src)
            if not groups:
                logits.append(torch.zeros(B, 1, device=device))
                continue
            h_all = torch.cat(groups, dim=1)  # [B, N_total, hidden]
            q = self.disease_queries[d_idx].unsqueeze(0).expand(B, -1).unsqueeze(1)
            pooled, _ = self.disease_attns[d_idx](q, h_all, h_all)
            logits.append(self.disease_heads[d_idx](pooled.squeeze(1)))
        return torch.cat(logits, dim=1)

    def forward(self, x_feature: torch.Tensor, edge_index_dict: dict,
                batch_size: int) -> torch.Tensor:
        device = x_feature.device
        h_dict = {
            "feature": self._tokenize_features(x_feature, batch_size),
            "concept": self.concept_emb(
                torch.arange(NODE_COUNTS["concept"], device=device).repeat(batch_size)),
            "process": self.process_emb(
                torch.arange(NODE_COUNTS["process"], device=device).repeat(batch_size)),
            "disease": self.disease_emb(
                torch.arange(NODE_COUNTS["disease"], device=device).repeat(batch_size)),
        }
        for conv, norm_dict in zip(self.convs, self.norms):
            h_new = conv(h_dict, edge_index_dict)
            h_dict = {
                t: norm_dict[t](h_dict[t] + h_new.get(t, torch.zeros_like(h_dict[t])))
                for t in NODE_TYPES
            }
            h_dict = {
                t: F.dropout(F.relu(v), p=self.dropout, training=self.training)
                for t, v in h_dict.items()
            }
        return self._readout(h_dict, edge_index_dict, batch_size, device)