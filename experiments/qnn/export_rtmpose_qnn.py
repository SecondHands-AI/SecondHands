"""Lower the RTMPose .pt2 (from experiments/rtmpose_onnx_executorch.py) to the Qualcomm NPU.

Run on the Windows ARM64 laptop from experiments/qnn/ with the same environment as
export_gesture.py (torch 2.14.1+cpu, executorch 1.5.1 with the QNN backend, QAIRT SDK
2.37.0.250724 unpacked next to this file). Copy artifacts/rtmpose/rtmpose_body2d.pt2 from
the Mac into experiments/qnn/artifacts/qnn/ first, or pass its path as the only argument.
Writes rtmpose/input_0.raw, rtmpose/reference.raw, rtmpose/input_list.txt, rtmpose_qnn.pte.
"""

import operator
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

pt2 = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'artifacts/qnn/rtmpose_body2d.pt2'
ep = torch.export.load(str(pt2))
model = ep.module()
print('LOADED', pt2, flush=True)

torch.manual_seed(123)
inputs = (torch.rand(1, 3, 256, 192),)
out = HERE / 'rtmpose'
out.mkdir(exist_ok=True)
with torch.inference_mode():
    simcc_x, simcc_y = model(*inputs)
print('reference simcc_x', tuple(simcc_x.shape), 'simcc_y', tuple(simcc_y.shape), flush=True)
np.concatenate([simcc_x.numpy().ravel(), simcc_y.numpy().ravel()]).tofile(out / 'reference.raw')
for i, tensor in enumerate(inputs):
    tensor.numpy().tofile(out / f'input_{i}.raw')
(out / 'input_list.txt').write_text('input_0.raw\n')
print('QNN', version.get_sdk_build_id(), flush=True)
specs = generate_qnn_executorch_compiler_spec(
    QcomChipset.SC8380XP, generate_htp_compiler_spec(use_fp16=True), debug=False
)
edge = to_edge_transform_and_lower_to_qnn(model, inputs, specs)
graph = edge.exported_program().graph_module
print(graph.code, flush=True)
calls = [n for n in graph.graph.nodes if n.op == 'call_function' and n.target is not operator.getitem]
delegated = [n for n in calls if 'executorch_call_delegate' in str(n.target)]
cpu = sorted({str(n.target) for n in calls if n not in delegated})
print('DELEGATE CALLS', len(delegated), 'CPU NODES', len(calls) - len(delegated), cpu, flush=True)
program = edge.to_executorch()
dest = out / 'rtmpose_qnn.pte'
dest.write_bytes(program.buffer)
print('EXPORTED', dest.name, dest.stat().st_size, flush=True)
