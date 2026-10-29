"""
OneHealth-Net v3 architecture used by the final four-seed deployment ensemble.
This matches the architecture in notebooks/deep_learning/Kaggle_notebook.ipynb.
"""

import torch
import torch.nn as nn


class OneHealthNetV3(nn.Module):
    def __init__(self, n_features, n_diseases, leak_mask,
                 d_model=96, n_heads=6, n_layers=2, dropout=0.15):
        super().__init__()
        self.n_features = n_features
        self.n_diseases = n_diseases

        self.register_buffer(
            "leak_mask", torch.tensor(leak_mask, dtype=torch.bool)
        )
        self.tok_weight = nn.Parameter(torch.randn(n_features, d_model) * 0.02)
        self.tok_bias = nn.Parameter(torch.zeros(n_features, d_model))
        self.mask_embed = nn.Parameter(torch.randn(d_model) * 0.02)

        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=n_heads,
            dim_feedforward=d_model * 4,
            dropout=dropout,
            batch_first=True,
            activation="gelu",
            norm_first=True,
        )
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=n_layers)
        self.norm = nn.LayerNorm(d_model)

        self.disease_queries = nn.Parameter(torch.randn(n_diseases, d_model) * 0.02)
        self.pool_attn = nn.MultiheadAttention(
            d_model, n_heads, dropout=dropout, batch_first=True
        )
        self.heads = nn.ModuleList([nn.Linear(d_model, 1) for _ in range(n_diseases)])
        self.aux_head = nn.Linear(d_model, 1)

    def forward(self, x):
        B, F = x.shape
        D = self.n_diseases

        base = x.unsqueeze(-1) * self.tok_weight.unsqueeze(0) + self.tok_bias.unsqueeze(0)
        tokens = base.unsqueeze(1).expand(B, D, F, -1).clone()
        m = self.leak_mask.unsqueeze(0).expand(B, D, F)
        tokens[m] = self.mask_embed
        tokens = tokens.reshape(B * D, F, -1)

        h = self.norm(self.encoder(tokens))
        q = self.disease_queries.unsqueeze(0).expand(B, D, -1).reshape(B * D, 1, -1)
        pooled, _ = self.pool_attn(q, h, h)
        pooled = pooled.reshape(B, D, -1)

        logits = torch.stack(
            [self.heads[i](pooled[:, i]).squeeze(-1) for i in range(D)],
            dim=1,
        )
        return logits, self.aux_head(pooled.mean(dim=1))
