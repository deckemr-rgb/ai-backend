param(
    [string]$RuntimeRoot = 'D:/MedVoice-Tools',
    [ValidateRange(1024, 65535)][int]$Port = 5190,
    [switch]$RefreshFrontend
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$runtime = (Resolve-Path -LiteralPath $RuntimeRoot).Path
$python = Join-Path $runtime 'ai-venv/Scripts/python.exe'
$logs = Join-Path $root '.local/roleplay'
$url = "http://127.0.0.1:$Port"
if (-not (Test-Path -LiteralPath $python)) { throw 'Lingkungan Python MedVoice lokal belum tersedia.' }

function Test-Training([string]$Address) {
    try {
        $state = Invoke-RestMethod -Uri "$Address/health" -TimeoutSec 2
        return $state.medvoice_fine_tuning -eq $true
    } catch { return $false }
}
if (-not (Test-Training $url)) {
    $null = New-Item -ItemType Directory -Force -Path $logs
    $parameters = @{
        FilePath = $python
        WindowStyle = 'Hidden'
        WorkingDirectory = $root
        PassThru = $true
        ArgumentList = @('-m', 'training.roleplay', '--runtime', ('"{0}"' -f $runtime), '--port', "$Port")
        RedirectStandardOutput = Join-Path $logs 'studio.out.log'
        RedirectStandardError = Join-Path $logs 'studio.err.log'
    }
    $process = Start-Process @parameters
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if ($process.HasExited) { throw "Layanan fine-tuning berhenti. Lihat $logs/studio.err.log" }
        if (Test-Training $url) { $ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw "Layanan fine-tuning belum siap. Lihat $logs/studio.err.log" }
}
$reload = $RefreshFrontend -or -not (Test-Training 'http://localhost:5189/local-training')
& (Join-Path $PSScriptRoot 'demo-up-native.ps1') -RuntimeRoot $runtime -TrainingPort $Port -RefreshFrontend:$reload
if (-not (Test-Training 'http://localhost:5189/local-training')) { throw 'Fine-tuning belum tersambung ke frontend MedVoice.' }
Write-Output "Fine-tuning tersedia di http://localhost:5189/ui/#/fine-tuning"
