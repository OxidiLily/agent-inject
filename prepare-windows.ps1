# Dot-source dari install-tools.ps1 dan install-shared-adapters.ps1. Menyiapkan prasyarat Windows supaya installer tidak perlu diulang di terminal baru.

# Tambahkan entri PATH registry (Machine + User) yang belum ada di proses ini.
function Update-SessionPath {
  $have = @($env:PATH -split ';' | ForEach-Object { $_.TrimEnd('\') })
  foreach ($scope in 'Machine', 'User') {
    foreach ($dir in @([Environment]::GetEnvironmentVariable('Path', $scope) -split ';')) {
      if ($dir -and $have -notcontains $dir.TrimEnd('\')) { $env:PATH += ";$dir"; $have += $dir.TrimEnd('\') }
    }
  }
}

# Taruh $Dir paling depan. Entri lain dan tanda %VAR% yang belum diekspansi dipertahankan.
function Add-PathFirst([string]$PathValue, [string]$Dir) {
  $rest = @($PathValue -split ';' | Where-Object { $_ -and $_.TrimEnd('\') -ne $Dir.TrimEnd('\') })
  (@($Dir) + $rest) -join ';'
}

# Python asli harus mendahului alias Microsoft Store. Alias tidak dihapus, hanya kalah urutan.
function Set-PythonFirst([string]$PythonExe) {
  $dir = Split-Path -Parent $PythonExe
  $current = Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
  $env:PATH = Add-PathFirst $env:PATH $dir
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
  try {
    $old = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
    $persisted = @(([Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::ExpandEnvironmentVariables($old)) -split ';' | Where-Object { $_ })
    $first = $persisted | Where-Object { Test-Path -LiteralPath (Join-Path $_ 'python.exe') } | Select-Object -First 1
    if ($first -and $first.TrimEnd('\') -eq $dir.TrimEnd('\')) { Write-Output "[ok] python -> $PythonExe"; return }
    $key.SetValue('Path', (Add-PathFirst $old $dir), 'ExpandString')
  } finally { $key.Close() }
  # Menghapus variabel yang tidak ada = cara murah menyiarkan WM_SETTINGCHANGE agar terminal baru membaca PATH baru.
  [Environment]::SetEnvironmentVariable('LAST_RITE_PATH_REFRESH', $null, 'User')
  Write-Output "[ok] PATH user: $dir ditaruh paling depan (sebelumnya python -> $($current.Source))"
}

# Tambahkan $Dir di akhir PATH user (permanen) dan PATH proses ini, bila belum ada.
function Add-UserPath([string]$Dir) {
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
  try {
    $old = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
    $have = @([Environment]::ExpandEnvironmentVariables($old) -split ';' | ForEach-Object { $_.TrimEnd('\') })
    if ($have -notcontains $Dir.TrimEnd('\')) {
      $key.SetValue('Path', ((@($old -split ';' | Where-Object { $_ }) + $Dir) -join ';'), 'ExpandString')
      Write-Output "[ok] PATH user: + $Dir"
    }
  } finally { $key.Close() }
  [Environment]::SetEnvironmentVariable('LAST_RITE_PATH_REFRESH', $null, 'User')
  if (@($env:PATH -split ';' | ForEach-Object { $_.TrimEnd('\') }) -notcontains $Dir.TrimEnd('\')) { $env:PATH += ";$Dir" }
}

# Agent bawaan. Installer resmi menaruh claude.exe di ~\.local\bin tetapi tidak mengubah PATH.
# Gagal = peringatan saja, supaya agent lain tetap diproses.
function Install-ClaudeCode([string]$BinDir = (Join-Path $HOME '.local\bin'), [string]$Url = 'https://claude.ai/install.ps1') {
  if (Get-Command claude -ErrorAction SilentlyContinue) { Write-Output '[ok] Claude Code tersedia'; return }
  $exe = Join-Path $BinDir 'claude.exe'
  if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
    Write-Output "[run] Memasang Claude Code ($Url)..."
    $tmp = Join-Path ([IO.Path]::GetTempPath()) "claude-install-$([guid]::NewGuid().ToString('N')).ps1"
    try {
      [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
      Invoke-WebRequest -Uri $Url -OutFile $tmp -UseBasicParsing
      & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $tmp
      if ($LASTEXITCODE -ne 0) { throw "installer keluar dengan kode $LASTEXITCODE" }
      if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw "$exe tidak ditemukan setelah instalasi" }
    } catch { Write-Warning "Claude Code gagal dipasang: $($_.Exception.Message). Pasang manual: https://code.claude.com/docs/en/setup"; return }
    finally { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
  }
  Add-UserPath $BinDir
  Write-Output "[ok] Claude Code: $exe"
}

# winget resmi lewat modul Microsoft.WinGet.Client: https://github.com/microsoft/winget-cli
function Install-WinGet {
  if (Get-Command winget -ErrorAction SilentlyContinue) { Write-Output '[ok] winget tersedia'; return }
  Write-Output '[run] Memasang winget (modul Microsoft.WinGet.Client dari PSGallery)...'
  try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = 'SilentlyContinue'
    if (-not (Get-Module -ListAvailable Microsoft.WinGet.Client)) {
      Install-PackageProvider -Name NuGet -MinimumVersion 2.8.5.201 -Scope CurrentUser -Force | Out-Null
      Install-Module -Name Microsoft.WinGet.Client -Repository PSGallery -Scope CurrentUser -Force
    }
    Import-Module Microsoft.WinGet.Client
    Repair-WinGetPackageManager -Latest | Out-Null
  } catch { throw "Gagal memasang winget otomatis: $($_.Exception.Message) Pasang 'App Installer' dari Microsoft Store, lalu jalankan ulang." }
  Update-SessionPath
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw "winget terpasang tetapi belum terdeteksi. Pasang 'App Installer' dari Microsoft Store, lalu jalankan ulang." }
  Write-Output '[ok] winget terpasang'
}
