param([string]$TargetHome = $HOME)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'find-python.ps1')
$py = Find-Python
& $py (Join-Path $PSScriptRoot 'inject-agent-policy.py') $TargetHome
exit $LASTEXITCODE
