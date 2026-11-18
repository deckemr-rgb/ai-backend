# Menyalakan layanan AI lokal khusus evaluasi, terpisah dari tumpukan demo.
# Pemakaian: . .\scripts\eval-ai-up.ps1 -RuntimeRoot D:\MedVoice-Tools [-SttModel large-v3] [-Port 28020]
# Skrip di-dot-source agar variabel lingkungan tetap tersedia untuk perintah evaluasi berikutnya.
param(
    [Parameter(Mandatory)][string]$RuntimeRoot,
    [ValidateSet('large-v3-turbo', 'large-v3')][string]$SttModel = 'large-v3-turbo',
    [ValidateRange(1024, 65535)][int]$Port = 28020,
    [switch]$Restart
)
$ErrorActionPreference = 'Stop'
$runtime = (Resolve-Path -LiteralPath $RuntimeRoot).Path
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$work = Join-Path $runtime 'eval30-runs'
$null = New-Item -ItemType Directory -Force -Path $work
$keyFile = Join-Path $work 'service-key.txt'
if (-not (Test-Path -LiteralPath $keyFile)) {
    $bytes = New-Object byte[] 24
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    [IO.File]::WriteAllText($keyFile, [Convert]::ToBase64String($bytes).Replace('+', 'A').Replace('/', 'B'))
}
$env:AI_SERVICE_KEY = (Get-Content -LiteralPath $keyFile -Raw).Trim()
$env:AI_PROVIDER = 'local'
$env:ANALYSIS_PROVIDER = 'ollama'
$env:ALLOW_REMOTE_LLM = 'false'
$env:STT_MODEL = $SttModel
$env:STT_MODEL_PATH = Join-Path $runtime "models-ranged/$SttModel"
$env:STT_SCRATCH = Join-Path $runtime 'stt-tmp'
$env:API_HOST_PORT = "$Port"
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = 'true'
$env:OLLAMA_MODELS = Join-Path $runtime 'ollama-models'
$env:UV_CACHE_DIR = Join-Path $runtime 'uv-cache'
$env:UV_PROJECT_ENVIRONMENT = Join-Path $runtime 'ai-venv'
$cuda = Get-ChildItem (Join-Path $runtime 'cuda12/nvidia') -Directory |
    ForEach-Object { Join-Path $_.FullName 'bin' } | Where-Object { Test-Path -LiteralPath $_ }
if ($env:Path -notlike "*cuda12*") { $env:Path = ($cuda -join ';') + ';' + $env:Path }

function Test-EvalAi {
    try {
        $health = Invoke-RestMethod "http://127.0.0.1:$Port/ai/v1/health" -TimeoutSec 3 `
            -Headers @{ 'X-AI-Service-Key' = $env:AI_SERVICE_KEY }
        return $health.stt.model -eq $SttModel
    } catch { return $false }
}

$listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
if ($listener -and ($Restart -or -not (Test-EvalAi))) {
    Stop-Process -Id $listener.OwningProcess -Force
    Start-Sleep -Seconds 2
}
try { Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:11434/api/version' -TimeoutSec 3 | Out-Null } catch {
    Start-Process -FilePath (Join-Path $runtime 'ollama-0.40.16/ollama.exe') -ArgumentList 'serve' `
        -WindowStyle Hidden -RedirectStandardOutput (Join-Path $work 'ollama.out.log') `
        -RedirectStandardError (Join-Path $work 'ollama.err.log')
}
if (-not (Test-EvalAi)) {
    Start-Process -FilePath (Get-Command uv.exe).Source -WorkingDirectory $repo -WindowStyle Hidden `
        -ArgumentList @('run', '--locked', '--extra', 'stt', 'python', '-m', 'app') `
        -RedirectStandardOutput (Join-Path $work "ai-$Port.out.log") `
        -RedirectStandardError (Join-Path $work "ai-$Port.err.log")
    $limit = (Get-Date).AddSeconds(120)
    while (-not (Test-EvalAi)) {
        if ((Get-Date) -gt $limit) { throw "Layanan AI evaluasi belum menjawab di port $Port" }
        Start-Sleep -Seconds 2
    }
}
Write-Output "Layanan AI evaluasi siap di port $Port dengan STT $SttModel"
