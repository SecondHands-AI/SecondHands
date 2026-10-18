# Copy of experiments/qnn/export_gesture.py with the phase MLP in place of the gesture model.
# Run on the laptop from the artifacts\qnn\ folder with the ARM64 Python, after copying this
# file, phase_model.py, and phase_mlp.pt next to it:
#   python-arm64\python.exe export_phase_qnn.py
# The SDK and environment block below is the recipe's, unchanged, so lint and format are
# switched off for this file to keep it a line-for-line copy.
# ruff: noqa: E402, F401, I001
# fmt: off
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.append(str(HERE))
SDK = HERE / 'qairt/2.37.0.250724'
QNN = SDK / 'lib/aarch64-windows-msvc'
os.environ['PATH'] = str(QNN) + ';' + os.environ['PATH']
os.environ['ADSP_LIBRARY_PATH'] = str(SDK / 'lib/hexagon-v73/unsigned')
os.environ['QNN_SDK_ROOT'] = str(SDK)
os.environ['FLATC_EXECUTABLE'] = str(HERE / 'aot-python/executorch/data/bin/flatc.exe')
_dlls = [os.add_dll_directory(str(QNN)), os.add_dll_directory(str(HERE / 'runtime'))]

import numpy as np
import torch
import executorch.backends.qualcomm.python.PyQnnManagerAdaptor as binding
import executorch.backends.qualcomm.utils.check_qnn_version as version

# The upstream helper assumes x64 AOT; this process and SDK libraries are ARM64.
version._get_sdk_build_id = lambda _: binding.GetQnnSdkBuildId(str(QNN / 'QnnHtp.dll'))

from executorch.backends.qualcomm.utils.utils import (
    generate_htp_compiler_spec,
    generate_qnn_executorch_compiler_spec,
    to_edge_transform_and_lower_to_qnn,
)
from executorch.backends.qualcomm.serialization.qc_schema import QcomChipset
from phase_model import PhaseMLP

model = PhaseMLP().eval()
# The state_dict from experiments/phase_classifier/train.py, copied beside this script;
# the repository copy lives under models/phase_mlp/ when it is small enough to commit.
weights_path = HERE / 'phase_mlp.pt'
if not weights_path.is_file():
    weights_path = HERE.parent / 'models/phase_mlp/phase_mlp.pt'
loaded = torch.load(weights_path, map_location='cpu', weights_only=True)
print(weights_path.name, len(loaded), flush=True)
print(model.load_state_dict(loaded, strict=True), flush=True)

torch.manual_seed(123)
inputs = (torch.rand(1, 180),)
out = HERE / 'phase'
out.mkdir(exist_ok=True)
with torch.inference_mode():
    model(*inputs).numpy().tofile(out / 'reference.raw')
for i, tensor in enumerate(inputs):
    tensor.numpy().tofile(out / f'input_{i}.raw')
(out / 'input_list.txt').write_text('input_0.raw\n')
print('QNN', version.get_sdk_build_id(), flush=True)
specs = generate_qnn_executorch_compiler_spec(
    QcomChipset.SC8380XP, generate_htp_compiler_spec(use_fp16=True), debug=False
)
edge = to_edge_transform_and_lower_to_qnn(model, inputs, specs)
print(edge.exported_program().graph_module.code, flush=True)
program = edge.to_executorch()
dest = out / 'phase_qnn.pte'
dest.write_bytes(program.buffer)
print('EXPORTED', dest.name, dest.stat().st_size, flush=True)
