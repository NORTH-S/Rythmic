# One-click: environment -> train -> install in Ollama -> evaluate -> demo.
# Safe to run again: finished steps are skipped. Progress: llm\out\status.txt, full log: llm\out\run_log.txt
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force "llm\out" | Out-Null
$log = Join-Path $root "llm\out\run_log.txt"
$status = Join-Path $root "llm\out\status.txt"
$env:PYTHONUNBUFFERED = "1"
$env:PYTHONIOENCODING = "utf-8"
$env:HF_HUB_DISABLE_PROGRESS_BARS = "1"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
$env:TQDM_DISABLE = "1"

function Log($msg) { $line = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $msg; Write-Host $line; Add-Content -Path $log -Value $line -Encoding utf8 }
function Step($name) { Log "=== STEP: $name ==="; Set-Content -Path $status -Value "RUNNING: $name" -Encoding utf8 }
function Fail($msg) { Log "FAILED: $msg"; Set-Content -Path $status -Value "FAILED: $msg" -Encoding utf8; exit 1 }
function Run($exe, [string[]]$argList) {
    & $exe @argList 2>&1 | ForEach-Object { $s = "$_"; Write-Host $s; Add-Content -Path $log -Value $s -Encoding utf8 }
    return $LASTEXITCODE
}

Log "ERO one-click run started in $root"

# 1. Python ---------------------------------------------------------------
Step "find Python"
$py = $null
foreach ($v in @("3.12", "3.11", "3.13", "3.10")) {
    $out = & py "-$v" -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $out) { $py = "$out".Trim(); break }
}
if (-not $py) {
    $out = & python -c "import sys; print(sys.executable if (3,10) <= sys.version_info[:2] <= (3,13) else '')" 2>$null
    if ($LASTEXITCODE -eq 0 -and "$out".Trim()) { $py = "$out".Trim() }
}
if (-not $py) {
    Log "No suitable Python found; installing Python 3.12 with winget"
    Run "winget" @("install", "-e", "--id", "Python.Python.3.12", "--scope", "user", "--silent", "--accept-package-agreements", "--accept-source-agreements") | Out-Null
    $cand = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
    if (Test-Path $cand) { $py = $cand } else { Fail "Python install failed; install Python 3.12 from python.org and run again" }
}
Log "Python: $py"

# 2. venv -----------------------------------------------------------------
Step "virtual environment"
$vpy = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $vpy)) {
    if ((Run $py @("-m", "venv", ".venv")) -ne 0) { Fail "could not create .venv" }
}
Run $vpy @("-m", "pip", "install", "--upgrade", "pip", "--progress-bar", "off", "-q") | Out-Null

# 3. PyTorch with CUDA 12.8 (RTX 50-series) --------------------------------
Step "PyTorch (CUDA 12.8, about 3 GB download)"
& $vpy -c "import torch,sys; sys.exit(0 if torch.cuda.is_available() else 1)" 2>$null
if ($LASTEXITCODE -ne 0) {
    if ((Run $vpy @("-m", "pip", "install", "torch", "--index-url", "https://download.pytorch.org/whl/cu128", "--progress-bar", "off")) -ne 0) { Fail "torch install failed" }
}
Step "other packages"
if ((Run $vpy @("-m", "pip", "install", "-r", "llm\requirements.txt", "--progress-bar", "off")) -ne 0) { Fail "requirements install failed" }
Step "GPU check"
if ((Run $vpy @("-c", "import torch; assert torch.cuda.is_available(), 'CUDA not available'; p=torch.cuda.get_device_properties(0); print('GPU OK:', p.name, round(p.total_memory/2**30,1), 'GB; torch', torch.__version__)")) -ne 0) { Fail "PyTorch cannot see the GPU (update the NVIDIA driver)" }

# 4. data + train -----------------------------------------------------------
Step "dataset"
if (-not (Test-Path "llm\data\train.jsonl")) { if ((Run $vpy @("-m", "llm.gen_dataset")) -ne 0) { Fail "dataset generation failed" } }
Step "training (about 20-40 min; first run downloads the 3 GB base model)"
if (-not (Test-Path "llm\out\adapter\adapter_config.json")) {
    if ((Run $vpy @("-m", "llm.train_lora")) -ne 0) {
        Log "Training failed; retrying with smaller batch"
        if ((Run $vpy @("-m", "llm.train_lora", "--batch", "2", "--accum", "8")) -ne 0) { Fail "training failed" }
    }
} else { Log "adapter already trained; skipping" }

# 5. Ollama -------------------------------------------------------------------
Step "Ollama"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    $o = Join-Path $env:LOCALAPPDATA "Programs\Ollama"
    if (Test-Path (Join-Path $o "ollama.exe")) { $env:Path = "$o;$env:Path" }
    else {
        Log "Ollama not found; installing with winget"
        Run "winget" @("install", "-e", "--id", "Ollama.Ollama", "--silent", "--accept-package-agreements", "--accept-source-agreements") | Out-Null
        $env:Path = "$o;$env:Path"
        if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { Fail "Ollama install failed; install from ollama.com and run again" }
    }
}
$up = $false
try { Invoke-WebRequest -UseBasicParsing -Uri "http://localhost:11434/api/tags" -TimeoutSec 3 | Out-Null; $up = $true } catch {}
if (-not $up) {
    Log "starting Ollama server"
    Start-Process -WindowStyle Hidden -FilePath "ollama" -ArgumentList "serve"
    Start-Sleep -Seconds 8
}
Step "install model in Ollama"
if ((Run $vpy @("-m", "llm.export_ollama")) -ne 0) { Fail "Ollama export failed" }

# 6. evaluate + demo ------------------------------------------------------------
Step "evaluate"
Run $vpy @("-m", "llm.evaluate") | Out-Null
Step "demo"
& $vpy -m sim.demo 2>&1 | Out-File -FilePath "llm\out\demo_output.txt" -Encoding utf8
Log "ALL DONE"
Set-Content -Path $status -Value "DONE" -Encoding utf8
