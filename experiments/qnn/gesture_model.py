# Neural forward methods extracted from Qualcomm AI Hub Models mediapipe_hand_gesture.
# Copyright (c) 2025 Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause
import torch
from torch import nn
import torch.nn.functional as F

class _InnerGestureMLP(nn.Module):
    """
    Inner submodel
    Takes a 64D input (local hand coords + handedness scalar)
    and processes it through the 7-block residual MLP.
    """

    def __init__(self, dropout_p: float=0.1, bn_eps: float=0.001) -> None:
        super().__init__()
        self.fc0 = nn.Linear(64, 128, bias=True)
        self.bn0 = nn.BatchNorm1d(128, eps=bn_eps)
        self.act = nn.SiLU()
        self.drop = nn.Dropout(dropout_p)
        self.fcs = nn.ModuleList([nn.Linear(128, 128, bias=True) for _ in range(7)])
        self.bns_after_add = nn.ModuleList([nn.BatchNorm1d(128, eps=bn_eps, momentum=0.01) for _ in range(6)])
        self._init_weights()

    def _init_weights(self) -> None:
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.xavier_uniform_(m.weight)
                if m.bias is not None:
                    nn.init.zeros_(m.bias)

    def forward(self, x64: torch.Tensor) -> torch.Tensor:
        """Processes the 64D input through the residual stack."""
        z0 = self.fc0(x64)
        h = self.drop(self.act(self.bn0(z0)))
        s = z0 + self.fcs[0](h)
        for i in range(1, 6):
            h_i = self.drop(self.act(self.bns_after_add[i - 1](s)))
            s = s + self.fcs[i](h_i)
        h6 = self.drop(self.act(self.bns_after_add[5](s)))
        return s + self.fcs[6](h6)

class CannedGestureClassifier(nn.Module):
    """
    Top-level model configured specifically with preprocessed hand-only and handedness input.
    Combined mediapipe gesture embedder and classifier
    Input is preprocessed hand landmarks with handedness
    returns an array of scores indicating gesture probabilities.
    """

    def __init__(self, dropout_p: float=0.1, bn_eps: float=0.001, num_classes: int=8) -> None:
        super().__init__()
        self.inner_mlp = _InnerGestureMLP(dropout_p=dropout_p, bn_eps=bn_eps)
        self.bn_out = nn.BatchNorm1d(128, eps=bn_eps, momentum=0.01)
        self.act_out = nn.SiLU()
        self.drop_out = nn.Dropout(dropout_p)
        self.fc_out = nn.Linear(128, 128, bias=True)
        self.gamma = nn.Parameter(torch.ones(128))
        self.beta = nn.Parameter(torch.zeros(128))
        self.fc = nn.Linear(128, num_classes, bias=True)
        self._init_weights()

    def _init_weights(self) -> None:
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.xavier_uniform_(m.weight)
                if m.bias is not None:
                    nn.init.zeros_(m.bias)

    def forward(self, x64_a: torch.Tensor, x64_b: torch.Tensor) -> torch.Tensor:
        """
        Forward pass for the gesture embedder/classifier.

        Parameters
        ----------
        x64_a
            Tensor of shape (1, 64). Preprocessed features for branch A
            corresponding to the original (non-mirrored) hand. Each row contains:
            63 normalized landmark features (flattened from 21 * 3),
            and 1 handedness scalar in {0.0, 1.0}.
        x64_b
            Tensor of shape (1, 64). Preprocessed features for branch B
            corresponding to the mirrored hand (x-flip). Each row contains:
            63 normalized landmark features (flattened from 21 * 3),
            and 1 handedness scalar in {0.0, 1.0}, inverted relative to x64_a.

        Returns
        -------
        logits : torch.Tensor
            Probabilities (softmax over classes) of shape (1, 8).
        """
        a = self.inner_mlp(x64_a)
        b = self.inner_mlp(x64_b)
        s = a + b
        h = self.drop_out(self.act_out(self.bn_out(s)))
        emb = self.fc_out(h)
        x = emb * self.gamma + self.beta
        x = F.relu(x, inplace=True)
        logits = self.fc(x)
        return F.softmax(logits, dim=-1)