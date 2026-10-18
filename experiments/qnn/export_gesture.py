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
from gesture_model import CannedGestureClassifier

model = CannedGestureClassifier().eval()
weights = {}
for filename in ['gesture_embedder.pth', 'gesture_classifier.pth']:
    path = HERE.parent / 'models/mediapipe-hand-gesture' / filename
    loaded = torch.load(path, map_location='cpu', weights_only=True)
    print(filename, len(loaded), flush=True)
    weights.update(loaded)
# The upstream wrapper moves these fixed preprocessing constants outside the model.
for key in ['center_idx', 'x_mirror']:
    print('Preprocessing constant', key, weights.pop(key).tolist(), flush=True)
print(model.load_state_dict(weights, strict=True), flush=True)

torch.manual_seed(123)
inputs = (torch.rand(1, 64), torch.rand(1, 64))
out = HERE / 'gesture'
out.mkdir(exist_ok=True)
with torch.inference_mode():
    model(*inputs).numpy().tofile(out / 'reference.raw')
for i, tensor in enumerate(inputs):
    tensor.numpy().tofile(out / f'input_{i}.raw')
(out / 'input_list.txt').write_text('input_0.raw input_1.raw\n')
print('QNN', version.get_sdk_build_id(), flush=True)
specs = generate_qnn_executorch_compiler_spec(
    QcomChipset.SC8380XP, generate_htp_compiler_spec(use_fp16=True), debug=False
)
edge = to_edge_transform_and_lower_to_qnn(model, inputs, specs)
print(edge.exported_program().graph_module.code, flush=True)
program = edge.to_executorch()
dest = out / 'gesture_qnn.pte'
dest.write_bytes(program.buffer)
print('EXPORTED', dest.name, dest.stat().st_size, flush=True)
