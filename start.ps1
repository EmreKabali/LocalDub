$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    Write-Error "Kurulum bulunamadı. Önce .\setup.ps1 çalıştırın."
    exit 1
}
& $python "$PSScriptRoot\launch.py"
exit $LASTEXITCODE
