# AiAgents-setup (Windows, Linux, macOS)

Setup adapter/policy tersedia via Windows BAT dan POSIX shell. Instalasi tool lintas platform tersedia melalui `install-tools.py`; Windows wrapper memakai `install-tools.ps1`.

## Mulai cepat

1. Pastikan `SOUL.md` di folder ini berisi policy yang benar.
2. Windows: klik `install-shared-adapters.bat`. Linux/macOS: jalankan `./install-shared-adapters.sh`.
3. Entry point menjalankan adapter/policy, lalu instalasi empat tool.
4. Tutup dan buka ulang agent agar konfigurasi baru dimuat.

Instalasi dapat memasang package software dan memodifikasi user-level skills/channels. Python 3.10+ (semua OS) dan Homebrew (macOS/Linux) harus sudah ada; bila hilang, skrip berhenti dengan petunjuk. Di Windows, `winget` dipasang otomatis bila belum ada, folder Python asli ditaruh paling depan di PATH user (mendahului alias Microsoft Store), dan PATH dimuat ulang tanpa perlu membuka terminal baru. Claude Code adalah agent bawaan di Windows: dipasang lewat installer resmi bila belum ada, dan `~\.local\bin` ditambahkan ke PATH user (dilewati bila target agent lain dipilih).

Argumen target opsional diteruskan ke installer, misalnya jalankan dari CMD/PowerShell: `install-shared-adapters.bat codex`. Injeksi saja: `python inject-agent-policy.py`.

## File utama

- `install-shared-adapters.bat`: launcher Windows; jalankan adapter, injeksi policy, lalu pemasangan tools.
- `install-shared-adapters.sh`: launcher Linux/macOS untuk pemasangan tools.
- `install-tools.py`: installer tools lintas OS.
- `install-tools.ps1`: wrapper Windows.
- `find-python.ps1`: mencari Python 3.10+ yang benar-benar jalan (melewati alias Microsoft Store); dipakai semua `.ps1`.
- `prepare-windows.ps1`: prasyarat Windows (PATH, `winget`, Claude Code); dipakai `install-tools.ps1` dan `install-shared-adapters.ps1`.
- `inject-agent-policy.py`: menyisipkan/memperbarui blok policy bertanda (lintas OS). `.ps1` = pembungkus.
- `SOUL.md`: policy kanonis yang dibaca agent.
- `grounded-search.py`: pencarian dan pencatatan Sessions.
- `Sessions/`, `Skills/`, `knowledge-base.md`: state bersama.
- `Skills/<name>/`: skill pihak ketiga yang di-vendor; lihat `SOURCE.md` di folder itu untuk URL + commit upstream.
- `kredensial/`: manifest `<Service>.md` + secret store terenkripsi `kredensial.vault` (DPAPI + prefix acak di `prefix.dat`); tidak di-commit.
- `kredensial.py`: satu-satunya akses secret: `list`, `set KEY`, `run KEY -- <cmd>`, `get KEY`, `delete KEY`, `migrate` (kredensial.env lama -> vault).
- `install-shared-adapters.ps1`: menyiapkan adapter untuk agent terdeteksi (Windows).
- `install-shared-adapters.sh`: launcher POSIX; menjalankan installer tools.

Jangan hapus `SOUL.md`, `grounded-search.py`, `Sessions/`, `Skills/`, `knowledge-base.md`, atau `kredensial/`: skrip/policy merujuknya. File `.ps1` juga diperlukan sebagai implementasi yang dipanggil BAT. `inject-agent-policy.bat` opsional bila selalu memakai BAT gabungan.

## Target konfigurasi (per OS)

Injeksi policy: `inject-agent-policy.py` (Windows, Linux, macOS; `.ps1` hanya pembungkus). Argumen opsional: home alternatif.

| Agent | Windows | Linux / macOS |
|---|---|---|
| Hermes | `$HERMES_HOME` atau `%LOCALAPPDATA%\hermes` (`SOUL.md`, `AGENTS.md`, `profiles/*/SOUL.md`) | `$HERMES_HOME` atau `~/.hermes` |
| Claude Code | `~\.claude\CLAUDE.md` | `~/.claude/CLAUDE.md` |
| Codex | `$CODEX_HOME` atau `~\.codex` + `AGENTS.md` | sama, `~/.codex/AGENTS.md` |
| OpenCode | `$XDG_CONFIG_HOME` atau `~\.config` + `opencode/AGENTS.md` | sama |
| OpenClaw | `$OPENCLAW_WORKSPACE` atau `~\.openclaw\workspace` (`AGENTS.md`, `SOUL.md`) | sama |

`LAST_RITE_SETUP_ROOT` mengubah root shared state.

## Integrasi Hermes oleh `install-tools.py`

- RTK: `rtk init -g --agent hermes --auto-patch` (plugin `rtk-rewrite`).
- Ponytail: `hermes plugins install DietrichGebert/ponytail --enable`; fallback clone ke `<HERMES_HOME>/plugins/ponytail` + `hermes plugins enable ponytail`.
- Headroom: proxy `:8787` dijalankan dengan `OPENAI_TARGET_API_URL` (default `http://localhost:20128`, ubah via `HEADROOM_UPSTREAM`). `model.base_url` Hermes dialihkan ke `http://127.0.0.1:8787/v1` hanya bila base_url lama = upstream dan proxy terbukti meneruskan `/v1/models`. Rollback: `hermes config set model.base_url <url lama>`.
- Autostart (`install_autostart`): Windows = registry `HKCU\...\Run\LastRite-Services`; Linux = `systemd --user` unit `last-rite-services`; macOS belum (tambah launchd agent yang menjalankan `install-tools.py --start`). Saat login menjalankan `install-tools.py --start`: hidupkan 9Router (:20128) dan proxy headroom (:8787) tanpa jendela, hanya bila belum listening. Installer juga langsung menyalakannya di akhir pemasangan. 9Router tampil sebagai ikon tray dan hanya menerima koneksi dari PC ini; untuk akses LAN set env `NINEROUTER_HOST=0.0.0.0`. Hapus: `reg delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v LastRite-Services /f`.
- Semua langkah Hermes dilewati bila `hermes` tidak ada. Restart Hermes setelahnya.

## Persyaratan dan batasan

- Windows: PowerShell 5.1+, Python 3.10+, winget, uv.
- macOS/Linux: Python 3.10+, Homebrew, uv; launcher `install-shared-adapters.sh`.
- `winget` dan `uv` dipasang otomatis di Windows; `uv` via Homebrew di macOS/Linux. Python dan Homebrew tidak dipasang otomatis.
- Adapter hanya dibuat bila executable agent terdeteksi; hanya Claude Code yang dipasang otomatis (Windows). POSIX launcher menjalankan injeksi policy (Python) lalu tools; adapter bootstrap `install-shared-adapters.ps1` masih khusus Windows.
- Installer memasang RTK, Headroom, Ponytail, Browser Use CLI + skill, Agent Reach defaults + skill, dan mengunduh 9Router skill ke shared Skills.
- Tidak memasang cloud credentials, logins, atau API keys.
- Setiap tahap memverifikasi command bila tersedia. Kegagalan menghentikan alur; package yang sudah terpasang tidak otomatis di-rollback.
- Browser Use dan Agent Reach setup dapat mengubah user-level skill/channel files. Review hasil dan mulai ulang agent bila perlu.

## Helper sesi manual

```powershell
python .\grounded-search.py search "kata kunci" --root $PWD
python .\grounded-search.py record --root $PWD --agent hermes --topic "Topik" --question "Pertanyaan ringkas" --answer "Jawaban ringkas" --sources "URL atau sumber"
```

Simpan secret: `python .\kredensial.py set GITHUB_TOKEN` (input tersembunyi). Pakai: `python .\kredensial.py run GITHUB_TOKEN -- gh api user`.

Jangan catat password, token, atau secret. Policy menginstruksikan agent memakai helper; helper tidak berjalan otomatis di latar belakang.

## Verifikasi

```powershell
Test-Path .\grounded-search.py
python .\grounded-search.py search "kata kunci uji" --root $PWD
Select-String -Path "$env:LOCALAPPDATA\hermes\SOUL.md" -Pattern 'MULAI linux-dashboard'
```

Pencarian tanpa hasil menampilkan pesan informatif; itu bukan error.
