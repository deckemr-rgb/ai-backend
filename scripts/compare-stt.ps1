# Bandingkan large-v3-turbo dan large-v3 pada token klinis split validation.
param([string]$RuntimeRoot = 'D:\MedVoice-Tools', [string[]]$Splits = @('validation'))
$ErrorActionPreference = 'Stop'
foreach ($model in @('large-v3-turbo', 'large-v3')) {
    . (Join-Path $PSScriptRoot 'eval-ai-up.ps1') -RuntimeRoot $RuntimeRoot -SttModel $model
    Push-Location (Join-Path $PSScriptRoot '..')
    try {
        & uv.exe run --locked --extra stt python -m eval.compare_stt --name "stt-$model" --splits @Splits
        if ($LASTEXITCODE) { throw "Perbandingan STT $model gagal" }
    } finally { Pop-Location }
}
