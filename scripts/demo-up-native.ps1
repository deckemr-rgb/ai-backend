param(
    [Parameter(Mandatory)][string]$RuntimeRoot,
    [ValidateRange(1024, 65535)][int]$WebPort = 5189,
    [ValidateRange(1024, 65535)][int]$GoPort = 28099,
    [ValidateRange(1024, 65535)][int]$AiPort = 28009,
    [ValidateRange(1024, 65535)][int]$PostgresPort = 26508,
    [ValidateRange(0, 65535)][int]$TrainingPort = 0,
    [ValidateSet('large-v3', 'large-v3-turbo')][string]$SttModel = 'large-v3-turbo',
    [switch]$RefreshFrontend,
    [switch]$RefreshAI,
    [switch]$RefreshBackend,
    [switch]$SkipWarmup,
    # Hanya untuk percakapan fiktif yang disengaja dijadikan bahan evaluasi: audio dipindah ke audio/_kept.
    [switch]$KeepAudio
)
. (Join-Path $PSScriptRoot 'demo-common.ps1')

$runtime = (Resolve-Path -LiteralPath $RuntimeRoot).Path
$work = Join-Path $runtime 'demo-native'
$backend = (Resolve-Path (Join-Path $DemoRoot '../BE-MEDVOICE')).Path
$frontend = (Resolve-Path (Join-Path $DemoRoot '../FE-MEDVOICE')).Path
$pgBin = Join-Path $runtime 'postgresql-16.14/pgsql/bin'
$go = Join-Path $runtime 'go1.27.3/go/bin/go.exe'
$ollama = Join-Path $runtime 'ollama-0.40.16/ollama.exe'
$stt = Join-Path $runtime "models-ranged/$sttModel"
$terms = Join-Path $DemoRoot '.local/terminology-fiktif.sqlite'
$demoICD = Join-Path $DemoRoot '.local/terminology-icd-demo-2010.sqlite'
if (Test-Path -LiteralPath $demoICD) { $terms = $demoICD }
$catalog = Join-Path $DemoRoot '.local/terminology-who-cms-2010.sqlite'
if (Test-Path -LiteralPath $catalog) { $terms = $catalog }
$cachedDependencies = Join-Path $runtime 'fe-deps-1ee44a5/node_modules'
foreach ($path in @($pgBin, $go, $ollama, $stt, $terms, $cachedDependencies)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Aset demo lokal belum tersedia di $path" }
}
if (@($WebPort, $GoPort, $AiPort, $PostgresPort | Sort-Object -Unique).Count -ne 4) {
    throw 'Setiap layanan demo perlu port yang berbeda.'
}
$null = New-Item -ItemType Directory -Force -Path $work
$env:UV_CACHE_DIR = Join-Path $runtime 'uv-cache'
$env:UV_PROJECT_ENVIRONMENT = Join-Path $runtime 'ai-venv'
$env:GOCACHE = Join-Path $runtime 'gocache'
$env:GOMODCACHE = Join-Path $runtime 'gomodcache'
$env:GOTMPDIR = Join-Path $runtime 'gotmp'
$uv = (Get-Command uv.exe).Source
$node = (Get-Command node.exe).Source

function Start-LocalService([string]$Name, [string]$Executable, [string[]]$Arguments, [string]$Directory) {
    $parameters = @{
        FilePath = $Executable
        WorkingDirectory = $Directory
        WindowStyle = 'Hidden'
        RedirectStandardOutput = Join-Path $work "$Name.out.log"
        RedirectStandardError = Join-Path $work "$Name.err.log"
        PassThru = $true
    }
    if ($Arguments.Count -gt 0) { $parameters.ArgumentList = $Arguments }
    $null = Start-Process @parameters
}

function Wait-LocalHttp([string]$Url, [hashtable]$Headers = @{}) {
    $limit = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $limit) {
        try { Invoke-WebRequest -UseBasicParsing -Uri $Url -Headers $Headers -TimeoutSec 3 | Out-Null; return } catch { Start-Sleep -Seconds 2 }
    }
    throw "Layanan demo belum menjawab $Url"
}

function Restart-NativeWeb {
    $listeners = @(Get-NetTCPConnection -LocalPort $WebPort -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique)
    foreach ($listener in $listeners) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId = $listener"
        if (-not $process -or $process.Name -ne 'node.exe' -or
            $process.CommandLine -notmatch 'node_modules/vite/bin/vite.js.+vite\.native\.config\.mjs') {
            throw "Port $WebPort sedang dipakai proses selain frontend demo."
        }
        Stop-Process -Id $listener -ErrorAction Stop
    }
    Start-NativeWeb
}

function Start-NativeWeb {
$web = Join-Path $work 'web'
$null = New-Item -ItemType Directory -Force -Path $web
foreach ($entry in @('index.html', 'package.json', 'vite.config.js', 'src', 'public')) {
    Copy-Item -LiteralPath (Join-Path $frontend $entry) -Destination $web -Recurse -Force
}
$localDependencies = Join-Path $web 'node_modules'
if (-not (Test-Path -LiteralPath $localDependencies)) {
    $null = New-Item -ItemType Junction -Path $localDependencies -Target $cachedDependencies
}
$env:DEV_PORT = "$WebPort"
$env:DEV_API_UPSTREAM = "http://127.0.0.1:$GoPort"
$env:MEDVOICE_VITE_DEPS = $cachedDependencies
if ($TrainingPort) {
    $env:VITE_MEDVOICE_TRAINING = '1'
    $env:MEDVOICE_TRAINING_UPSTREAM = "http://127.0.0.1:$TrainingPort"
} else {
    Remove-Item Env:VITE_MEDVOICE_TRAINING, Env:MEDVOICE_TRAINING_UPSTREAM -ErrorAction SilentlyContinue
}
$nativeVite = @'
import base from "./vite.config.js";
import { defineConfig, mergeConfig, searchForWorkspaceRoot } from "vite";

export default defineConfig((environment) => mergeConfig(base(environment), {
  server: { fs: { allow: [searchForWorkspaceRoot(process.cwd()), process.env.MEDVOICE_VITE_DEPS] } },
}));
'@
[IO.File]::WriteAllText((Join-Path $web 'vite.native.config.mjs'), $nativeVite, (New-Object Text.UTF8Encoding($false)))
Start-LocalService 'web' $node @('node_modules/vite/bin/vite.js', '--strictPort', '--config', 'vite.native.config.mjs') $web
Wait-LocalHttp "http://localhost:$WebPort/ui/"
}

$identityFile = Join-Path $work 'secrets.json'
if (-not (Test-Path -LiteralPath $identityFile)) {
    @{ postgres = New-DemoSecret; jwt = New-DemoSecret; pepper = New-DemoSecret; ai = New-DemoSecret } |
        ConvertTo-Json | Set-Content -LiteralPath $identityFile -Encoding UTF8
}
$identity = Get-Content -LiteralPath $identityFile -Raw -Encoding UTF8 | ConvertFrom-Json
$env:OLLAMA_HOST = '127.0.0.1:21434'
$env:OLLAMA_URL = "http://$env:OLLAMA_HOST"
$env:OLLAMA_NO_CLOUD = 'true'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:OLLAMA_MODELS = Join-Path $runtime 'ollama-models'
$env:OLLAMA_MODEL = 'qwen2.5:7b-instruct-q4_K_M'
try { $null = Invoke-RestMethod "$env:OLLAMA_URL/api/version" -TimeoutSec 3 } catch {
    Start-LocalService 'ollama' $ollama @('serve') $work
    Wait-LocalHttp "$env:OLLAMA_URL/api/version"
}
$models = Invoke-RestMethod "$env:OLLAMA_URL/api/tags" -TimeoutSec 5
if ($env:OLLAMA_MODEL -notin $models.models.name) { throw "Model ekstraksi $env:OLLAMA_MODEL tidak tersedia di $env:OLLAMA_URL" }
$running = $false
try {
    $status = Invoke-RestMethod -Uri "http://127.0.0.1:$AiPort/ai/v1/health" `
        -Headers @{ 'X-AI-Service-Key' = $identity.ai } -TimeoutSec 3
    $goReady = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$GoPort/readyz" -TimeoutSec 3
    $webReady = Invoke-WebRequest -UseBasicParsing -Uri "http://localhost:$WebPort/ui/" -TimeoutSec 3
    $running = $status.stt.model -in @('large-v3', 'large-v3-turbo') -and $goReady.StatusCode -eq 200 -and $webReady.StatusCode -eq 200
} catch { }
if ($running -and -not $RefreshAI -and -not $RefreshBackend) {
    if ($RefreshFrontend) { Restart-NativeWeb }
    if (-not $SkipWarmup -and $status.stt.status -ne 'loaded') {
        Wait-DemoWarmup @{ DEMO_AI_PORT = $AiPort; DEMO_AI_KEY = $identity.ai }
    }
    Write-Output "MedVoice demo native tersedia di http://localhost:$WebPort/ui/"
    return
}
$cluster = Join-Path $work 'pgdata'
if (-not (Test-Path -LiteralPath (Join-Path $cluster 'PG_VERSION'))) {
    $passwordFile = Join-Path $work 'initdb-password'
    try {
        [IO.File]::WriteAllText($passwordFile, "$($identity.postgres)`n", (New-Object Text.UTF8Encoding($false)))
        & (Join-Path $pgBin 'initdb.exe') -D $cluster -U medvoice_demo -A scram-sha-256 --encoding=UTF8 --locale=C "--pwfile=$passwordFile"
        if ($LASTEXITCODE) { throw 'Tidak dapat menginisialisasi PostgreSQL demo' }
    } finally { Remove-Item -LiteralPath $passwordFile -ErrorAction SilentlyContinue }
}
& (Join-Path $pgBin 'pg_ctl.exe') -D $cluster status *> $null
if ($LASTEXITCODE) {
    & (Join-Path $pgBin 'pg_ctl.exe') -D $cluster -l (Join-Path $work 'postgres.log') -o "-h 127.0.0.1 -p $PostgresPort" -w start
    if ($LASTEXITCODE) { throw 'Tidak dapat menyalakan PostgreSQL demo' }
}
$env:DATABASE_URL = "postgres://medvoice_demo:$($identity.postgres)@127.0.0.1:$PostgresPort/postgres?sslmode=disable"
$env:APP_ENV = 'development'
$env:TIMEZONE = 'Asia/Jakarta'
$env:SENTRY_DSN = ''
$env:JWT_SECRET = $identity.jwt
$env:API_KEY_PEPPER = $identity.pepper
$env:AI_SERVICE_KEY = $identity.ai
$env:KEEP_AUDIO = if ($KeepAudio) { 'true' } else { 'false' }
$env:HTTP_ADDR = "127.0.0.1:$GoPort"
$env:AI_BACKEND_URL = "http://127.0.0.1:$AiPort"
$env:CORS_ALLOWED_ORIGINS = "http://localhost:$WebPort"
$env:AUDIO_DIR = Join-Path $work 'audio'

$cuda = Get-ChildItem (Join-Path $runtime 'cuda12/nvidia') -Directory |
    ForEach-Object { Join-Path $_.FullName 'bin' } | Where-Object { Test-Path -LiteralPath $_ }
$env:Path = ($cuda -join ';') + ';' + $env:Path
$env:AI_PROVIDER = 'local'
$env:ANALYSIS_PROVIDER = 'ollama'
$env:STT_MODEL = $sttModel
$env:EXTRACT_PROMPT = 'v1'
$env:ANALYSIS_BUDGET_SECONDS = '300'
$env:STT_MODEL_PATH = $stt
$env:API_HOST_PORT = "$AiPort"
$env:TERMINOLOGY_DATABASE = $terms

if ($running -and $RefreshBackend) {
    $goListener = Get-NetTCPConnection -LocalPort $GoPort -State Listen -ErrorAction Stop | Select-Object -First 1
    $old = (Get-Process -Id $goListener.OwningProcess).Path
    $slotA = Join-Path $work 'server.exe'
    $slotB = Join-Path $work 'server-next.exe'
    if ($old -notin @($slotA, $slotB)) { throw "Port $GoPort bukan milik server demo lokal." }
    $next = if ($old -eq $slotA) { $slotB } else { $slotA }
    Push-Location $backend
    try {
        & $go build -o $next ./cmd/server
        if ($LASTEXITCODE) { throw 'Build server demo gagal.' }
        & $go run ./cmd/migrate
        if ($LASTEXITCODE) { throw 'Migrasi demo gagal.' }
    } finally { Pop-Location }
    Stop-Process -Id $goListener.OwningProcess -ErrorAction Stop
    Start-LocalService 'go' $next @() $work
    try { Wait-LocalHttp "http://127.0.0.1:$GoPort/readyz" }
    catch { Start-LocalService 'go' $old @() $work; throw }
    if (-not $RefreshAI) {
        if ($RefreshFrontend) { Restart-NativeWeb }
        return
    }
}

if ($running -and $RefreshAI) {
    $listeners = @(Get-NetTCPConnection -LocalPort $AiPort -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique)
    foreach ($listener in $listeners) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId = $listener"
        if (-not $process -or $process.Name -ne 'python.exe' -or $process.CommandLine -notmatch '\s-m\s+app(?:\s|$)') {
            throw "Port $AiPort sedang dipakai proses selain layanan AI demo."
        }
        Stop-Process -Id $listener -ErrorAction Stop
    }
    Start-LocalService 'ai' $uv @('run', '--locked', '--extra', 'stt', 'python', '-m', 'app') $DemoRoot
    Wait-LocalHttp "http://127.0.0.1:$AiPort/ai/v1/health" @{ 'X-AI-Service-Key' = $identity.ai }
    if (-not $SkipWarmup) { Wait-DemoWarmup @{ DEMO_AI_PORT = $AiPort; DEMO_AI_KEY = $identity.ai } }
    Wait-LocalHttp "http://127.0.0.1:$GoPort/readyz"
    if ($RefreshFrontend) { Restart-NativeWeb }
    Write-Output "MedVoice demo native tersedia di http://localhost:$WebPort/ui/"
    return
}

Push-Location $backend
try {
    foreach ($binary in @('migrate', 'seed', 'server', 'admin')) {
        & $go build -o (Join-Path $work "$binary.exe") "./cmd/$binary"
        if ($LASTEXITCODE) { throw "Build $binary gagal" }
    }
} finally { Pop-Location }
Push-Location $work
try {
    & (Join-Path $work 'migrate.exe')
    if ($LASTEXITCODE) { throw 'Migrasi database demo gagal' }
    & (Join-Path $work 'seed.exe') -demo
    if ($LASTEXITCODE) { throw 'Seed database demo gagal' }
} finally { Pop-Location }
Start-LocalService 'ai' $uv @('run', '--locked', '--extra', 'stt', 'python', '-m', 'app') $DemoRoot
Start-LocalService 'go' (Join-Path $work 'server.exe') @() $work

Start-NativeWeb
Wait-LocalHttp "http://127.0.0.1:$GoPort/readyz"
$identityPath = Join-Path $work 'visit-key'
if (-not (Test-Path -LiteralPath $identityPath)) {
    $raw = & (Join-Path $work 'admin.exe') create-key -label antrean-demo rs-saya
    if ($LASTEXITCODE) { throw 'Gagal membuat kunci antrean demo native' }
    [IO.File]::WriteAllText($identityPath, (Get-DemoApiKey $raw), (New-Object Text.UTF8Encoding($false)))
}
Sync-DemoVisits $WebPort ([IO.File]::ReadAllText($identityPath))
if (-not $SkipWarmup) { Wait-DemoWarmup @{ DEMO_AI_PORT = $AiPort; DEMO_AI_KEY = $identity.ai } }
Write-Output "MedVoice demo native tersedia di http://localhost:$WebPort/ui/"
