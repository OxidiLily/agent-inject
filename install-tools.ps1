$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'find-python.ps1')
. (Join-Path $PSScriptRoot 'prepare-windows.ps1')
Update-SessionPath
$py = Find-Python
Set-PythonFirst $py
Install-WinGet
& $py (Join-Path $PSScriptRoot 'install-tools.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
