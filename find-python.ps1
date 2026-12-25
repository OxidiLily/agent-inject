# Dot-source, lalu panggil Find-Python. Mengembalikan path Python 3.10+ yang benar-benar jalan.
# Tiap kandidat dijalankan, bukan cuma dicek ada: alias Microsoft Store (WindowsApps\python.exe) ada di PATH tapi keluar 9009.
function Find-Python {
  $ErrorActionPreference = 'Continue'  # PS 5.1: stderr native + 'Stop' = exception
  $probe = 'import sys; sys.exit(1) if sys.version_info < (3, 10) else print(sys.executable)'
  foreach ($name in 'python', 'python3', 'py') {
    foreach ($cmd in @(Get-Command $name -All -CommandType Application -ErrorAction SilentlyContinue)) {
      $pre = @(if ($name -eq 'py') { '-3' })
      try { $exe = & $cmd.Source @pre -c $probe 2>$null | Select-Object -Last 1 } catch { continue }
      if ($LASTEXITCODE -eq 0 -and $exe -and (Test-Path -LiteralPath $exe -PathType Leaf)) { return $exe }
    }
  }
  throw 'Python 3.10+ tidak ditemukan. Pasang dari https://www.python.org/downloads/ lalu jalankan ulang. Alias Microsoft Store (python.exe di WindowsApps) bukan Python asli.'
}
