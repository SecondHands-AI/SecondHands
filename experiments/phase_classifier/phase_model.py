"""The System 1 phase classifier as a plain `torch.nn.Module`, with no file I/O.

The laptop export (`export_phase_qnn.py`) imports this file next to itself, as the
Qualcomm gesture recipe does with its model class. The graph is Linear and ReLU only, on
one float input of fixed shape `(1, 180)`, so every operator can be delegated to the
Hexagon NPU. The output is five logits in the order of
`secondhands.analysis.phase_features.CLASSES`; the softmax is applied by the caller.
"""

import torch
from torch import nn

IN_FEATURES = 180
HIDDEN = (64, 32)
NUM_CLASSES = 5


class PhaseMLP(nn.Module):
    """180 -> 64 -> 32 -> 5 multilayer perceptron over one flattened keypoint window."""

    def __init__(
        self,
        in_features: int = IN_FEATURES,
        hidden: tuple[int, int] = HIDDEN,
        num_classes: int = NUM_CLASSES,
    ):
        super().__init__()
        self.fc1 = nn.Linear(in_features, hidden[0])
        self.fc2 = nn.Linear(hidden[0], hidden[1])
        self.fc3 = nn.Linear(hidden[1], num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = torch.relu(self.fc1(x))
        x = torch.relu(self.fc2(x))
        return self.fc3(x)
