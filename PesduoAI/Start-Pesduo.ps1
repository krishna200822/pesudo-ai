[CmdletBinding()]
param(
    [string] $Python,
    [string] $RuntimeDir,
    [string] $DataDir,
    [ValidateRange(1024,65535)] [int] $Port = 8010,
    [ValidateRange(1024,65535)] [int] $ModelPort = 8081,
    [ValidateRange(1024,65535)] [int] $ComparisonPort = 8082,
    [ValidateSet('CPU','OPTIX','CUDA')] [string] $RenderDevice = 'CPU',
    [switch] $Bootstrap,
    [switch] $Blender,
    [switch] $Model,
    [switch] $ComparisonModel,
    [switch] $PrepareOnly
)
$ErrorActionPreference = 'Stop'
$project = $PSScriptRoot
$state = Join-Path $project 'var'
New-Item -ItemType Directory -Force $state | Out-Null
if (!$RuntimeDir) { $RuntimeDir = Join-Path $state 'runtime' }
$RuntimeDir = [IO.Path]::GetFullPath($RuntimeDir)
if (!$DataDir) { $DataDir = Join-Path $state 'workspace' }
$DataDir = [IO.Path]::GetFullPath($DataDir)
$installedPython = Join-Path $project '.venv\Scripts\python.exe'
$env:npm_config_cache = Join-Path $state 'npm-cache'
$env:PIP_CACHE_DIR = Join-Path $state 'pip-cache'

function CheckExit([string] $step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed with exit code $LASTEXITCODE." }
}

function Start-VisionRuntime([string] $alias, [int] $localPort, [string] $weightsName, [string] $projectorName, [string] $revision) {
    $server = Join-Path $RuntimeDir 'llama\llama-server.exe'
    $weights = Join-Path $RuntimeDir $weightsName
    $projector = Join-Path $RuntimeDir $projectorName
    foreach ($file in @($server, $weights, $projector)) {
        if (!(Test-Path -LiteralPath $file)) { throw 'Local vision model files are missing. Run the requested model with -Bootstrap first.' }
    }
    $key = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    $keyFile = Join-Path $state ('llama-key-' + $PID + '-' + $localPort + '.txt')
    [IO.File]::WriteAllText($keyFile, $key)
    $keyFiles.Add($keyFile)
    $modelArguments = @('--host','127.0.0.1','--port',$localPort,'--model',('"' + $weights + '"'),
        '--mmproj',('"' + $projector + '"'),'--alias',$alias,'--ctx-size','2048','--threads','5',
        '--parallel','1','--n-gpu-layers','0','--no-webui','--api-key-file',('"' + $keyFile + '"'))
    $outputLog = Join-Path $state ('llama-output-' + $localPort + '.log')
    $errorLog = Join-Path $state ('llama-error-' + $localPort + '.log')
    $process = Start-Process -FilePath $server -ArgumentList $modelArguments -PassThru -WindowStyle Hidden -RedirectStandardOutput $outputLog -RedirectStandardError $errorLog
    $modelProcesses.Add($process)
    return @{ id=$alias; port=$localPort; revision=$revision; key=$key }
}

Push-Location $project
$modelProcesses = [Collections.Generic.List[Diagnostics.Process]]::new()
$keyFiles = [Collections.Generic.List[string]]::new()
try {
    if ($ComparisonModel) { $Model = $true }
    if ($Bootstrap) {
        if (!(Test-Path -LiteralPath $installedPython)) {
            if (!$Python) {
                $candidate = Get-Command python.exe -ErrorAction SilentlyContinue
                if ($candidate -and $candidate.Source -notlike '*\WindowsApps\*') {
                    & $candidate.Source -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)"
                    if ($LASTEXITCODE -eq 0) { $Python = $candidate.Source }
                }
            }
            if (!$Python) {
                $pyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
                if ($pyLauncher) {
                    $resolvedPython = & $pyLauncher.Source -3.12 -c "import sys; print(sys.executable)" 2>$null
                    if ($LASTEXITCODE -eq 0 -and $resolvedPython -and (Test-Path -LiteralPath $resolvedPython)) {
                        $Python = $resolvedPython
                    }
                }
            }
            if (!$Python) { throw 'Install Python 3.12 or pass -Python with its executable path.' }
            & $Python -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)"
            CheckExit 'Python 3.12 check'
            & $Python -m venv .venv
            CheckExit 'Virtual environment creation'
        }
        & $installedPython -m pip --disable-pip-version-check install -r requirements.txt
        CheckExit 'Python dependencies'
        Push-Location frontend
        try {
            npm ci --no-fund
            CheckExit 'Frontend dependencies'
            npm run build
            CheckExit 'Frontend build'
        } finally {
            Pop-Location
        }
        $bootstrapArgs = @('scripts/bootstrap_runtime.py', $RuntimeDir)
        if ($Blender) { $bootstrapArgs += '--blender' }
        if ($Model) { $bootstrapArgs += '--model' }
        if ($ComparisonModel) { $bootstrapArgs += '--comparison-model' }
        if ($Blender -or $Model) {
            & $installedPython @bootstrapArgs
            CheckExit 'Optional runtime setup'
        }
    }
    if ($PrepareOnly) { return }
    $runPython = if (Test-Path -LiteralPath $installedPython) { $installedPython } else { $Python }
    if (!$runPython -or !(Test-Path -LiteralPath 'frontend/dist/index.html')) {
        throw 'Run this script with -Bootstrap first.'
    }

    $env:PESDUO_DATA = $DataDir
    $env:PESDUO_RENDER_DEVICE = $RenderDevice
    $blenderPath = Join-Path $RuntimeDir 'blender\blender-4.5.10-windows-x64\blender.exe'
    if ($Blender -and !(Test-Path -LiteralPath $blenderPath)) {
        throw 'Blender runtime is missing. Run -Bootstrap -Blender.'
    }
    if (Test-Path -LiteralPath $blenderPath) { $env:PESDUO_BLENDER = $blenderPath }

    if ($Model) {
        if ($ModelPort -eq $Port -or ($ComparisonModel -and $ComparisonPort -in @($Port, $ModelPort))) {
            throw 'Choose distinct application and model ports.'
        }
        $baseline = Start-VisionRuntime 'smolvlm-256m' $ModelPort 'smolvlm.gguf' 'mmproj.gguf' 'b9e4379657e1450d04d02eec8e345667265b0a00/Q8_0/llama.cpp-b12870'
        $env:PESDUO_MODEL_ID = $baseline.id
        $env:PESDUO_MODEL_REVISION = $baseline.revision
        $env:PESDUO_MODEL_PORT = [string] $baseline.port
        $env:PESDUO_MODEL_KEY = $baseline.key
        if ($ComparisonModel) {
            $second = Start-VisionRuntime 'smolvlm-500m' $ComparisonPort 'smolvlm-500m.gguf' 'mmproj-500m.gguf' '72e986006ef53e37cdd3f6d4241c90b0f01df376/Q8_0/llama.cpp-b12870'
            $env:PESDUO_LOCAL_MODELS = '[' + (ConvertTo-Json -Compress -InputObject $second) + ']'
        }
    }
    Write-Host "Pesduo AI is starting at http://127.0.0.1:$Port. Press Ctrl+C to stop it."
    & $runPython -m uvicorn pesduo.api:app --host 127.0.0.1 --port $Port
    CheckExit 'Pesduo API'
} finally {
    foreach ($modelProcess in $modelProcesses) { if (!$modelProcess.HasExited) { Stop-Process -Id $modelProcess.Id } }
    foreach ($keyFile in $keyFiles) { if (Test-Path -LiteralPath $keyFile) { Remove-Item -LiteralPath $keyFile } }
    Pop-Location
}
