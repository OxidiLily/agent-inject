param([string]$TargetHome = $HOME)
$ErrorActionPreference = 'Stop'
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { throw 'Python 3.10+ required.' }
& $py.Source (Join-Path $PSScriptRoot 'inject-agent-policy.py') $TargetHome
exit $LASTEXITCODE
