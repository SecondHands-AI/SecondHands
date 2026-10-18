$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$msvc = (Get-ChildItem -LiteralPath "$root/toolchain/msvc/VC/Tools/MSVC" -Directory | Select-Object -Last 1).FullName
$kit = "$root/toolchain/msvc/Windows Kits/10"
$sdkVersion = (Get-ChildItem -LiteralPath "$kit/Include" -Directory | Select-Object -Last 1).Name
$env:PATH = "$msvc/bin/Hostarm64/arm64;$kit/bin/$sdkVersion/arm64;$root/../venvs/qnn-export/Scripts;$env:PATH"
$env:INCLUDE = "$msvc/include;$kit/Include/$sdkVersion/ucrt;$kit/Include/$sdkVersion/shared;$kit/Include/$sdkVersion/um;$kit/Include/$sdkVersion/winrt"
$env:LIB = "$msvc/lib/arm64;$kit/Lib/$sdkVersion/ucrt/arm64;$kit/Lib/$sdkVersion/um/arm64"
$env:VCToolsInstallDir = "$msvc/"
$env:VSCMD_ARG_HOST_ARCH = 'arm64'
$env:VSCMD_ARG_TGT_ARCH = 'arm64'
$qnnHeader = Get-ChildItem -LiteralPath "$root/qairt" -Recurse -Filter QnnInterface.h | Select-Object -First 1
if (-not $qnnHeader) { throw 'Extracted QNN headers not found' }
$qnnSdk = $qnnHeader.Directory.Parent.Parent.FullName
$env:QNN_SDK_ROOT = $qnnSdk
$pythonDev = "$root/python-devel/tools"
$configureArgs = @(
    '-S', "$root/stream-src", '-B', "$root/build-stream", '-G', 'Ninja',
    '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_SYSTEM_NAME=Windows', '-DCMAKE_SYSTEM_PROCESSOR=ARM64',
    "-DQNN_SDK_ROOT=$qnnSdk", "-DPYTHON_EXECUTABLE=$root/python-arm64/python.exe",
    "-DPYTHON_INCLUDE_DIR=$pythonDev/include", "-DPYTHON_LIBRARY=$pythonDev/libs/python312.lib",
    "-DPython3_EXECUTABLE=$root/python-arm64/python.exe", "-DPython3_INCLUDE_DIR=$pythonDev/include",
    "-DPython3_LIBRARY=$pythonDev/libs/python312.lib", '-DPYBIND11_FINDPYTHON=ON'
    "-DPython_EXECUTABLE=$root/python-arm64/python.exe", "-DPython_INCLUDE_DIR=$pythonDev/include",
    "-DPython_LIBRARY=$pythonDev/libs/python312.lib",
    "-DFLATC_EXECUTABLE=$root/aot-python/executorch/data/bin/flatc.exe"
)
$ErrorActionPreference = 'Continue'
& cmake @configureArgs
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& cmake --build "$root/build-stream" --target secondhands_qnn_stream PyQnnManagerAdaptor --parallel 6
exit $LASTEXITCODE
