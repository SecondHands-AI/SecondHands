<#
.SYNOPSIS
Set up and measure the SecondHands Tier 0 environment on a Windows machine.

.DESCRIPTION
Implements brief B6 (Wiki/design/implementation-briefs.md, "B6 - Tier 0 environment
on the laptop"). Tier 0 is one x64 Python 3.12 process, emulated on the Windows ARM64
Snapdragon laptop, because ExecuTorch and OpenCV publish Windows wheels for x64 only.

The script, in order:
  1. Records machine facts (Windows build, OS and process architecture, CPU, RAM, disk).
  2. Installs the tools that are missing, under <Root>\tools: uv, an x64 CPython 3.12
     managed by uv, just (x64 build), and Bun (x64 build; the baseline build on ARM64).
     Git must already be installed.
  3. Clones or updates the repository at <Root>\SecondHands on the requested branch.
  4. Runs "uv sync --locked --extra vision --extra dashboard" and checks the interpreter.
  5. Runs "just test-vision" (the Python baseline tests).
  6. Runs "just smoke-executorch" and "just smoke-yolo-pose-executorch" and keeps
     their JSON results.
  7. Optionally runs "bun install --cwd ui --frozen-lockfile".
  8. Writes a summary JSON, a transcript, and every command's output under
     <Root>\runs\<Initials>\. Copy the numbers from there to the Wiki.

Nothing here opens the camera. Measured numbers are CPU numbers for this machine
only. Re-running is safe: installed tools and the checkout are reused.

.PARAMETER Root
Base folder. Default C:\sh, the layout proposed in Wiki/runbooks/team-workflow.md.

.PARAMETER RepoUrl
Repository to clone. A local path works for rehearsals.

.PARAMETER Branch
Branch to check out. Default main.

.PARAMETER Initials
Folder name under <Root>\runs for this person's results.

.PARAMETER StdlibVenv
Create .venv with python -m venv before uv sync (automatic in SSH sessions).

.PARAMETER SkipInstall
Do not install any tool; fail if one is missing.

.PARAMETER SkipUi
Do not install Bun or the UI dependencies.

.PARAMETER SkipYolo
Do not run the YOLO pose export check (about 500 MB of downloads on first run).

.PARAMETER NoPersist
Do not change the user's PATH or UV_PYTHON environment variables. The session
still uses the installed tools.

.PARAMETER DryRun
Print the planned steps and machine facts; change nothing and download nothing.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\laptop-setup.ps1

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\laptop-setup.ps1 -Root C:\sh -Initials vp -SkipUi
#>
[CmdletBinding()]
param(
    # Create the checkout's .venv with the interpreter's own venv module before uv sync.
    # Needed in SSH sessions, where uv's venv launcher cannot start (Windows error 448 on
    # uv's junction directory). Automatic when SSH_CONNECTION is set.
    [switch]$StdlibVenv,
    [string]$Root = "C:\sh",
    [string]$RepoUrl = "https://github.com/SecondHands-AI/SecondHands.git",
    [string]$Branch = "main",
    [string]$Initials = "vp",
    [switch]$SkipInstall,
    [switch]$SkipUi,
    [switch]$SkipYolo,
    [switch]$NoPersist,
    [switch]$DryRun
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$PythonRequest = "cpython-3.12-windows-x86_64-none"
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$ToolsDir = Join-Path $Root "tools"
$Checkout = Join-Path $Root "SecondHands"
$RunDir = Join-Path (Join-Path $Root "runs") $Initials
$Summary = [ordered]@{
    script = "scripts/laptop-setup.ps1"
    started = (Get-Date).ToString("s")
    root = $Root
    branch = $Branch
    steps = [ordered]@{}
}

function Write-Step([string]$Text) {
    Write-Host ("[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $Text)
}

function Add-SessionPath([string]$Dir) {
    if (-not (Test-Path $Dir)) { return }
    $parts = $env:PATH -split ";"
    if ($parts -notcontains $Dir) { $env:PATH = "$Dir;$env:PATH" }
}

function Save-UserPath([string]$Dir) {
    if ($NoPersist -or $DryRun) { return }
    $current = [Environment]::GetEnvironmentVariable("PATH", "User")
    if ($null -eq $current) { $current = "" }
    if (($current -split ";") -notcontains $Dir) {
        [Environment]::SetEnvironmentVariable("PATH", "$Dir;$current", "User")
        Write-Step "Added $Dir to the user PATH (new terminals pick it up)."
    }
}

function Get-MachineFacts {
    $os = Get-CimInstance Win32_OperatingSystem
    $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
    $drive = Get-PSDrive -Name ($Root.Substring(0, 1)) -ErrorAction SilentlyContinue
    $info = [System.Runtime.InteropServices.RuntimeInformation]
    $free = $null
    if ($drive) { $free = [math]::Round($drive.Free / 1GB, 1) }
    [ordered]@{
        windows = $os.Caption
        windows_version = $os.Version
        os_architecture = [string]$info::OSArchitecture
        process_architecture = [string]$info::ProcessArchitecture
        processor = $cpu.Name
        logical_processors = $cpu.NumberOfLogicalProcessors
        ram_gb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
        free_disk_gb = $free
        powershell = $PSVersionTable.PSVersion.ToString()
    }
}

function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$Arguments = @(),
        [string]$WorkingDirectory = $Checkout,
        [switch]$AllowFailure
    )
    $quoted = @()
    foreach ($a in $Arguments) {
        if ($a -match "\s") { $quoted += ('"{0}"' -f $a) } else { $quoted += $a }
    }
    $outFile = Join-Path $RunDir ("{0}-{1}.out.txt" -f $Stamp, $Name)
    $errFile = Join-Path $RunDir ("{0}-{1}.err.txt" -f $Stamp, $Name)
    Write-Step ("{0}: {1} {2}" -f $Name, $Exe, ($quoted -join " "))
    if ($DryRun) { return [ordered]@{ exit_code = $null; seconds = $null; dry_run = $true; stdout = "" } }
    $resolved = (Get-Command $Exe -ErrorAction Stop).Source
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $startArgs = @{
        FilePath = $resolved
        WorkingDirectory = $WorkingDirectory
        NoNewWindow = $true
        Wait = $true
        PassThru = $true
        RedirectStandardOutput = $outFile
        RedirectStandardError = $errFile
    }
    if ($quoted.Count -gt 0) { $startArgs.ArgumentList = $quoted }
    $proc = Start-Process @startArgs
    $watch.Stop()
    $stdout = ""
    $stderr = ""
    if (Test-Path $outFile) { $stdout = [string](Get-Content $outFile -Raw) }
    if (Test-Path $errFile) { $stderr = [string](Get-Content $errFile -Raw) }
    $tail = (($stdout + "`n" + $stderr).Trim() -split "`r?`n" | Select-Object -Last 6) -join "`n"
    Write-Host $tail
    $result = [ordered]@{
        exit_code = $proc.ExitCode
        seconds = [math]::Round($watch.Elapsed.TotalSeconds, 1)
        stdout_file = $outFile
        stderr_file = $errFile
        stdout = $stdout
    }
    if ($proc.ExitCode -ne 0 -and -not $AllowFailure) {
        throw ("{0} failed with exit code {1}; see {2}" -f $Name, $proc.ExitCode, $errFile)
    }
    return $result
}

function Get-LastJson([string]$Text) {
    # The smoke scripts print one pretty-printed JSON object last; find its opening brace.
    if (-not $Text) { return $null }
    $start = $Text.LastIndexOf("`n{")
    if ($start -lt 0) { $start = $Text.IndexOf("{") } else { $start += 1 }
    if ($start -lt 0) { return $null }
    try { return ($Text.Substring($start) | ConvertFrom-Json) } catch { return $null }
}

function Install-Zip([string]$Name, [string]$Url, [string]$ExeName) {
    $dir = Join-Path $ToolsDir $Name
    $existing = Get-ChildItem $dir -Recurse -Filter $ExeName -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($existing) { return $existing.DirectoryName }
    Write-Step "Downloading $Url"
    if ($DryRun) { return $dir }
    New-Item -ItemType Directory -Force $dir | Out-Null
    $zip = Join-Path $ToolsDir "$Name.zip"
    Invoke-WebRequest -Uri $Url -OutFile $zip -UseBasicParsing
    Expand-Archive -Path $zip -DestinationPath $dir -Force
    Remove-Item $zip -Force
    $exe = Get-ChildItem $dir -Recurse -Filter $ExeName | Select-Object -First 1
    if (-not $exe) { throw "$ExeName not found after extracting $Name" }
    return $exe.DirectoryName
}

function Install-Tools {
    $tools = [ordered]@{}
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        throw "Git is not installed. Install Git for Windows (x64) first, then re-run."
    }
    $tools.git = [string](& git --version)

    $uvDir = Join-Path $ToolsDir "uv"
    Add-SessionPath $uvDir
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        if ($SkipInstall) { throw "uv is missing and -SkipInstall was given." }
        Write-Step "Installing uv into $uvDir with the official installer."
        if (-not $DryRun) {
            New-Item -ItemType Directory -Force $uvDir | Out-Null
            $env:UV_INSTALL_DIR = $uvDir
            $env:UV_NO_MODIFY_PATH = "1"
            $installer = Invoke-RestMethod -Uri "https://astral.sh/uv/install.ps1" -UseBasicParsing
            Invoke-Expression $installer
            Add-SessionPath $uvDir
        }
    }
    if (-not $DryRun) {
        $tools.uv = [string](& uv --version)
        Save-UserPath (Split-Path (Get-Command uv).Source)
    }

    # x64 CPython 3.12 managed by uv. On ARM64 Windows this is the emulated interpreter
    # that has wheels for every package in the lock files.
    $env:UV_PYTHON = $PythonRequest
    if (-not $DryRun) {
        $null = Invoke-Native -Name "uv-python-install" -Exe "uv" -Arguments @("python", "install", $PythonRequest) -WorkingDirectory $Root
        $found = Invoke-Native -Name "uv-python-find" -Exe "uv" -Arguments @("python", "find", $PythonRequest) -WorkingDirectory $Root
        $tools.python = $found.stdout.Trim()
        if (-not $NoPersist) {
            [Environment]::SetEnvironmentVariable("UV_PYTHON", $PythonRequest, "User")
            Write-Step "Set user environment variable UV_PYTHON=$PythonRequest so every uv command uses x64 Python 3.12."
        }
    }

    $justDir = Join-Path $ToolsDir "just"
    Add-SessionPath $justDir
    if (-not (Get-Command just -ErrorAction SilentlyContinue)) {
        if ($SkipInstall) { throw "just is missing and -SkipInstall was given." }
        $release = Invoke-RestMethod -Uri "https://api.github.com/repos/casey/just/releases/latest" -UseBasicParsing
        $tag = $release.tag_name
        $asset = $release.assets | Where-Object { $_.name -eq "just-$tag-x86_64-pc-windows-msvc.zip" } | Select-Object -First 1
        if (-not $asset) { throw "No x64 Windows asset in just release $tag" }
        $dir = Install-Zip -Name "just" -Url $asset.browser_download_url -ExeName "just.exe"
        Add-SessionPath $dir
    }
    if (-not $DryRun) {
        $tools.just = [string](& just --version)
        Save-UserPath (Split-Path (Get-Command just).Source)
    }

    if (-not $SkipUi) {
        $bunDir = Join-Path $ToolsDir "bun"
        Add-SessionPath $bunDir
        if (-not (Get-Command bun -ErrorAction SilentlyContinue)) {
            if ($SkipInstall) { throw "bun is missing and -SkipInstall was given." }
            # The baseline build avoids AVX2, which x64 emulation on ARM64 may not provide.
            $flavor = "bun-windows-x64"
            if ([string][System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture -eq "Arm64") { $flavor = "bun-windows-x64-baseline" }
            $dir = Install-Zip -Name "bun" -Url "https://github.com/oven-sh/bun/releases/latest/download/$flavor.zip" -ExeName "bun.exe"
            Add-SessionPath $dir
        }
        if (-not $DryRun) {
            $tools.bun = [string](& bun --version)
            Save-UserPath (Split-Path (Get-Command bun).Source)
        }
    }

    # ExecuTorch's Windows wheel ships no flatc; XNNPACK lowering shells out to it and
    # honours FLATC_EXECUTABLE. 24.3.25 is the version the Linux and macOS wheels bundle.
    $flatcDir = Join-Path $ToolsDir "flatc"
    $flatcExe = Join-Path $flatcDir "flatc.exe"
    if (-not (Test-Path $flatcExe)) {
        if ($SkipInstall) { throw "flatc is missing and -SkipInstall was given." }
        $dir = Install-Zip -Name "flatc" -Url "https://github.com/google/flatbuffers/releases/download/v24.3.25/Windows.flatc.binary.zip" -ExeName "flatc.exe"
        $flatcExe = Join-Path $dir "flatc.exe"
    }
    $env:FLATC_EXECUTABLE = $flatcExe
    if (-not $DryRun) {
        $tools.flatc = [string](& $flatcExe --version)
        if (-not $NoPersist) {
            [Environment]::SetEnvironmentVariable("FLATC_EXECUTABLE", $flatcExe, "User")
            Write-Step "Set user environment variable FLATC_EXECUTABLE=$flatcExe"
        }
    }
    return $tools
}

function Sync-Checkout {
    if (Test-Path (Join-Path $Checkout ".git")) {
        Write-Step "Updating existing checkout at $Checkout"
        if (-not $DryRun) {
            $null = Invoke-Native -Name "git-fetch" -Exe "git" -Arguments @("fetch", "origin")
            $null = Invoke-Native -Name "git-checkout" -Exe "git" -Arguments @("checkout", $Branch)
            $null = Invoke-Native -Name "git-pull" -Exe "git" -Arguments @("pull", "--ff-only", "origin", $Branch)
        }
    } else {
        Write-Step "Cloning $RepoUrl ($Branch) into $Checkout"
        if (-not $DryRun) {
            New-Item -ItemType Directory -Force $Root | Out-Null
            $null = Invoke-Native -Name "git-clone" -Exe "git" -Arguments @("clone", "--branch", $Branch, $RepoUrl, $Checkout) -WorkingDirectory $Root
        }
    }
    if ($DryRun) { return "(dry run)" }
    return (Invoke-Native -Name "git-head" -Exe "git" -Arguments @("log", "--oneline", "-1")).stdout.Trim()
}

# ----------------------------------------------------------------------------- main

New-Item -ItemType Directory -Force $RunDir | Out-Null
$transcript = Join-Path $RunDir "$Stamp-laptop-setup.log"
try { Start-Transcript -Path $transcript | Out-Null } catch { Write-Step "Transcript unavailable: $($_.Exception.Message)" }
$exitCode = 1
try {
    Write-Step "SecondHands Tier 0 setup. Root=$Root Branch=$Branch DryRun=$DryRun"
    $Summary.machine = Get-MachineFacts
    $Summary.machine | Format-Table -AutoSize | Out-String | Write-Host

    $Summary.steps.tools = Install-Tools
    $Summary.steps.checkout = Sync-Checkout

    if (($StdlibVenv -or $env:SSH_CONNECTION) -and -not $DryRun) {
        $venvPy = Join-Path $Checkout ".venv\Scripts\python.exe"
        $launcherOk = $false
        if (Test-Path $venvPy) { & $venvPy -c "pass" 2>$null; $launcherOk = ($LASTEXITCODE -eq 0) }
        if (-not $launcherOk) {
            Write-Step "Creating .venv with the interpreter's venv module (uv's launcher does not start in SSH sessions)."
            if (Test-Path (Join-Path $Checkout ".venv")) { Remove-Item -Recurse -Force (Join-Path $Checkout ".venv") }
            $basePy = (Invoke-Native -Name "uv-python-find-real" -Exe "uv" -Arguments @("python", "find", $PythonRequest) -WorkingDirectory $Root).stdout.Trim()
            # Resolve uv's minor-version junction to the real directory, which the session can traverse.
            $basePy = (Get-Item $basePy).FullName
            $null = Invoke-Native -Name "python-venv" -Exe $basePy -Arguments @("-m", "venv", (Join-Path $Checkout ".venv")) -WorkingDirectory $Checkout
        }
    }

    $sync = Invoke-Native -Name "uv-sync" -Exe "uv" -Arguments @("sync", "--locked", "--extra", "vision", "--extra", "dashboard")
    $Summary.steps.uv_sync = [ordered]@{ seconds = $sync.seconds; exit_code = $sync.exit_code }

    $probe = "import json, platform, sys, struct; d = dict(python=platform.python_version(), machine=platform.machine(), bits=8 * struct.calcsize('P'), executable=sys.executable); import numpy, cv2, mediapipe, fastapi; d.update(numpy=numpy.__version__, opencv=cv2.__version__, mediapipe=mediapipe.__version__, fastapi=fastapi.__version__); print(json.dumps(d))"
    $envCheck = Invoke-Native -Name "env-check" -Exe "uv" -Arguments @("run", "--locked", "--extra", "vision", "--extra", "dashboard", "python", "-c", $probe)
    if (-not $DryRun) { $Summary.steps.environment = Get-LastJson $envCheck.stdout }

    $tests = Invoke-Native -Name "test-vision" -Exe "just" -Arguments @("test-vision") -AllowFailure
    $Summary.steps.test_vision = [ordered]@{ exit_code = $tests.exit_code; seconds = $tests.seconds }
    if (-not $DryRun) {
        $Summary.steps.test_vision.last_line = [string](($tests.stdout.Trim() -split "`r?`n") | Select-Object -Last 1)
    }

    $smoke = Invoke-Native -Name "smoke-executorch" -Exe "just" -Arguments @("smoke-executorch") -AllowFailure
    $Summary.steps.smoke_executorch = [ordered]@{ exit_code = $smoke.exit_code; seconds = $smoke.seconds }
    if (-not $DryRun) { $Summary.steps.smoke_executorch.result = Get-LastJson $smoke.stdout }

    if (-not $SkipYolo) {
        $yolo = Invoke-Native -Name "smoke-yolo-pose" -Exe "just" -Arguments @("smoke-yolo-pose-executorch") -AllowFailure
        $Summary.steps.smoke_yolo_pose = [ordered]@{ exit_code = $yolo.exit_code; seconds = $yolo.seconds }
        if (-not $DryRun) {
            $Summary.steps.smoke_yolo_pose.result = Get-LastJson $yolo.stdout
            $saved = Join-Path $Checkout "artifacts\results\yolo-pose-executorch.json"
            if (Test-Path $saved) { Copy-Item $saved (Join-Path $RunDir "$Stamp-yolo-pose-executorch.json") -Force }
        }
    }

    if (-not $SkipUi) {
        $ui = Invoke-Native -Name "bun-install" -Exe "bun" -Arguments @("install", "--cwd", "ui", "--frozen-lockfile") -AllowFailure
        $Summary.steps.bun_install = [ordered]@{ exit_code = $ui.exit_code; seconds = $ui.seconds }
    }

    $failed = @()
    foreach ($entry in $Summary.steps.GetEnumerator()) {
        $value = $entry.Value
        if ($value -is [System.Collections.IDictionary] -and $value.Contains("exit_code")) {
            if ($null -ne $value.exit_code -and $value.exit_code -ne 0) { $failed += $entry.Key }
        }
    }
    if ($failed.Count -eq 0) { $Summary.status = "passed"; $exitCode = 0 } else { $Summary.status = "failed: " + ($failed -join ", ") }
} catch {
    $Summary.status = "error: " + $_.Exception.Message
    Write-Host $_.ScriptStackTrace
} finally {
    $Summary.finished = (Get-Date).ToString("s")
    $summaryFile = Join-Path $RunDir "$Stamp-laptop-setup.json"
    $Summary | ConvertTo-Json -Depth 8 | Out-File -FilePath $summaryFile -Encoding utf8
    Write-Step "Status: $($Summary.status)"
    Write-Step "Summary written to $summaryFile"
    try { Stop-Transcript | Out-Null } catch { }
}
exit $exitCode
