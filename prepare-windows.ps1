# Dot-source dari install-tools.ps1. Menyiapkan prasyarat Windows supaya installer tidak perlu diulang di terminal baru.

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
