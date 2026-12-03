$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3.11 -c "import sys" 2>$null
    if ($LASTEXITCODE -eq 0) {
        & py -3.11 "$root\setup.py" @args
    } else {
        & py -3.12 "$root\setup.py" @args
    }
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    & python "$root\setup.py" @args
} else {
    Write-Error "Python 3.11 veya 3.12 bulunamadı. README'ye bakın."
    exit 1
}
exit $LASTEXITCODE
