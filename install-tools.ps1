$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'find-python.ps1')
$py = Find-Python
& $py (Join-Path $PSScriptRoot 'install-tools.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
