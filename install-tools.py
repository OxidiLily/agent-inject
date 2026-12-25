#!/usr/bin/env python3
"""Install the explicitly requested tools on Windows, Linux, or macOS."""
import os, platform, shutil, subprocess, sys, time
from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError, HTTPError

HEADROOM_HEALTH = "http://127.0.0.1:8787/health"
HEADROOM_V1 = "http://127.0.0.1:8787/v1"
UPSTREAM = os.environ.get("HEADROOM_UPSTREAM", "http://localhost:20128")  # 9Router; proxy forwards OpenAI-style calls here
ROUTER_HOST = os.environ.get("NINEROUTER_HOST", "127.0.0.1")  # 9router itself defaults to 0.0.0.0 (whole LAN)

ROOT = Path(__file__).resolve().parent
SKILL_URL = "https://raw.githubusercontent.com/decolua/9router/refs/heads/master/skills/9router/SKILL.md"

def run(args):
    print("[run]", " ".join(map(str, args)), flush=True)
    subprocess.run(list(map(str, args)), check=True)

def winget_has(pkg):
    # --source winget: skip msstore, whose terms prompt would hang invisibly under capture_output. stdin closed: any prompt fails instead of waiting.
    listed = subprocess.run(["winget", "list", "--id", pkg, "--exact", "--source", "winget", "--disable-interactivity"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return listed.returncode == 0 and pkg in listed.stdout


def install_rtk():
    osname = platform.system()
    if osname == "Windows":
        if not shutil.which("winget"): raise RuntimeError("winget unavailable; install RTK manually from https://github.com/rtk-ai/rtk")
        if not winget_has("rtk-ai.rtk"):
            run(["winget", "install", "--id", "rtk-ai.rtk", "--exact", "--source", "winget", "--accept-source-agreements", "--accept-package-agreements"])
        else: print("[ok] RTK already installed via winget")
        candidates = [Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/rtk.exe", Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"]
        for candidate in candidates:
            if candidate.is_file(): os.environ["PATH"] = str(candidate.parent) + os.pathsep + os.environ["PATH"]
            elif candidate.is_dir():
                for exe in candidate.glob("*/rtk.exe"):
                    os.environ["PATH"] = str(exe.parent) + os.pathsep + os.environ["PATH"]
    elif shutil.which("brew"):
        if subprocess.run(["brew", "list", "--versions", "rtk"],capture_output=True).returncode: run(["brew", "install", "rtk"])
        else: print("[ok] RTK already installed via Homebrew")
    else:
        raise RuntimeError("Homebrew unavailable; install RTK using official instructions: https://github.com/rtk-ai/rtk")
    if shutil.which("rtk"):
        run(["rtk", "--version"]); run(["rtk", "gain"])
    else: print("[warn] RTK installed but unavailable in PATH; restart terminal before rerunning")


def install_uv():
    os.environ["PATH"] += os.pathsep + str(Path.home() / ".local" / "bin")  # uv tool install target; usable without reopening the terminal
    if shutil.which("uv"): return
    if platform.system() == "Windows" and shutil.which("winget"):
        if not winget_has("astral-sh.uv"): run(["winget", "install", "--id=astral-sh.uv", "-e", "--source", "winget", "--accept-source-agreements", "--accept-package-agreements"])
    elif platform.system() in {"Linux", "Darwin"} and shutil.which("brew"):
        if subprocess.run(["brew","list","--versions","uv"],capture_output=True).returncode: run(["brew", "install", "uv"])
    else:
        raise RuntimeError("uv unavailable; follow official setup https://docs.astral.sh/uv/getting-started/installation/ then rerun")
    if not shutil.which("uv"):
        winget=Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet"
        for local in [winget / "Links/uv.exe", *winget.glob("Packages/astral-sh.uv_*/uv.exe")]:
            if local.is_file(): os.environ["PATH"] = str(local.parent) + os.pathsep + os.environ["PATH"]
    if not shutil.which("uv"): raise RuntimeError("uv installed but unavailable in PATH; restart terminal and rerun")


def install_python_tools():
    install_uv()
    run([sys.executable, "-c", "import sys; assert sys.version_info >= (3, 10), 'Python 3.10+ required'"])
    if shutil.which("browser-use"): print("[ok] browser-use already installed (upgrade: uv tool upgrade browser-use)")
    else:
        run(["uv", "tool", "install", "--upgrade", "--force", "browser-use"])
        if shutil.which("browser-use"): run(["browser-use", "--help"]); run(["browser-use", "skill", "install"])
        else: print("[warn] browser-use installed; reopen terminal to refresh PATH")
    if shutil.which("agent-reach"): print("[ok] agent-reach already installed")
    else:
        run(["uv", "tool", "install", "--force", "https://github.com/Panniantong/Agent-Reach/releases/latest/download/agent-reach.zip"])
        if shutil.which("agent-reach"): run(["agent-reach", "setup"]); run(["agent-reach", "channels"])
        else: print("[warn] agent-reach installed; reopen terminal and run agent-reach setup")


def headroom_executable():
    found = shutil.which("headroom")
    if found: return found
    suffix = ".exe" if platform.system() == "Windows" else ""
    candidate = Path.home() / ".local" / "bin" / f"headroom{suffix}"
    return str(candidate) if candidate.is_file() else None


def headroom_healthy():
    try:
        with urlopen(HEADROOM_HEALTH, timeout=3) as response:
            return response.status == 200
    except (URLError, HTTPError, OSError):
        return False


def spawn_hidden(cmd, log, env=None):
    """Detached, windowless background process (Windows: no console; POSIX: new session)."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("ab") as out:
        opts = {"stdin": subprocess.DEVNULL, "stdout": out, "stderr": subprocess.STDOUT, "cwd": str(Path.home()), "env": {**os.environ, **(env or {})}}
        if platform.system() == "Windows": opts["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        else: opts["start_new_session"] = True
        subprocess.Popen(list(map(str, cmd)), **opts)


def start_headroom(exe):
    spawn_hidden([exe, "proxy", "--port", "8787"], Path.home() / ".headroom" / "proxy.log", {"OPENAI_TARGET_API_URL": UPSTREAM})


def port_open(port):
    import socket
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_services():
    """Autostart entry: start 9Router and headroom proxy if not already listening. No installs."""
    router = shutil.which("9router")
    if router and not port_open(20128): spawn_hidden([router, "--tray", "-n", "--skip-update", "-H", ROUTER_HOST], Path.home() / ".9router-autostart.log")
    exe = headroom_executable()
    if exe and not headroom_healthy(): start_headroom(exe)


def start_now():
    """Start services right after install, so the first use does not need a re-login."""
    start_services()
    for _ in range(60):
        if port_open(20128): return print("[ok] 9Router running: http://localhost:20128 (tray icon; may sit under the ^ overflow)")
        time.sleep(1)
    print(f"[warn] 9Router not listening on :20128 after 60s; inspect {Path.home() / '.9router-autostart.log'}")


def install_autostart():
    """Register logon autostart: Windows HKCU Run key, Linux systemd --user. macOS: not implemented."""
    me = Path(__file__).resolve()
    system = platform.system()
    if system == "Windows":
        pw = Path(sys.executable).with_name("pythonw.exe")  # same interpreter as installer; pythonw = no console window
        py = str(pw) if pw.is_file() else sys.executable
        # HKCU Run: per-user logon autostart, no admin needed (schtasks ONLOGON requires admin)
        run(["reg", "add", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run", "/v", "LastRite-Services", "/t", "REG_SZ", "/d", f'"{py}" "{me}" --start', "/f"])
    elif system == "Linux" and shutil.which("systemctl"):
        unit = Path.home() / ".config/systemd/user/last-rite-services.service"
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text("[Unit]\nDescription=Last Rite services (9Router, headroom)\n\n[Service]\nType=oneshot\nExecStart=%s %s --start\n\n[Install]\nWantedBy=default.target\n" % (sys.executable, me))
        run(["systemctl", "--user", "daemon-reload"]); run(["systemctl", "--user", "enable", "last-rite-services.service"])
    else:
        return print("[skip] autostart not implemented for this OS (macOS: add a launchd agent running `install-tools.py --start`)")
    print("[ok] autostart registered: 9Router + headroom start at login")


def install_headroom():
    # Running proxy locks the tool dir on Windows: reinstall would fail. Healthy proxy = already installed.
    if headroom_executable() and headroom_healthy():
        print(f"[ok] headroom installed, proxy already healthy: {HEADROOM_HEALTH} (upgrade: stop proxy, then `uv tool upgrade headroom-ai`)")
        return
    run(["uv", "tool", "install", "--upgrade", "--force", "headroom-ai[proxy,code,ml]"])
    exe = headroom_executable()
    if not exe:
        raise RuntimeError("headroom installed but executable not found; reopen terminal and rerun")
    run([exe, "--version"])
    if headroom_healthy():
        print(f"[ok] headroom proxy already healthy: {HEADROOM_HEALTH}")
        return

    start_headroom(exe)
    log = Path.home() / ".headroom" / "proxy.log"
    for _ in range(90):
        if headroom_healthy():
            print(f"[ok] headroom proxy running in background: {HEADROOM_HEALTH} (log: {log})")
            return
        time.sleep(2)
    raise RuntimeError(f"headroom proxy did not become healthy in 180s; inspect {log}")


def hermes_home():
    """Hermes data dir per OS: Windows %LOCALAPPDATA%/hermes, else ~/.hermes."""
    if os.environ.get("HERMES_HOME"): return Path(os.environ["HERMES_HOME"])
    if platform.system() == "Windows" and os.environ.get("LOCALAPPDATA"): return Path(os.environ["LOCALAPPDATA"]) / "hermes"
    return Path.home() / ".hermes"


def hermes_cmd(*args, check=True):
    return subprocess.run(["hermes", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", check=check)


def route_hermes_via_headroom():
    """Point Hermes at headroom only when headroom forwards to the current upstream; else leave config alone."""
    if not shutil.which("hermes"): return print("[skip] hermes not found; headroom routing not applied")
    cur = hermes_cmd("config", "get", "model.base_url", check=False).stdout.strip().splitlines()
    cur = cur[-1].strip() if cur else ""
    if cur.rstrip("/") == HEADROOM_V1: return print("[ok] hermes already routed via headroom")
    if cur.rstrip("/") != UPSTREAM.rstrip("/") + "/v1":
        return print(f"[skip] hermes model.base_url={cur!r} is not {UPSTREAM}/v1; set HEADROOM_UPSTREAM to that origin and rerun")
    try:
        with urlopen(HEADROOM_V1 + "/models", timeout=20) as r: ok = r.status == 200 and b'"data"' in r.read()
    except (URLError, HTTPError, OSError): ok = False
    if not ok: return print("[warn] headroom does not reach upstream; hermes config unchanged")
    hermes_cmd("config", "set", "model.base_url", HEADROOM_V1)
    print(f"[ok] hermes model.base_url {cur} -> {HEADROOM_V1} (rollback: hermes config set model.base_url {cur})")


def install_rtk_hermes():
    if not (shutil.which("hermes") and shutil.which("rtk")): return print("[skip] rtk/hermes missing; rtk hermes integration not applied")
    if (hermes_home() / "plugins" / "rtk-rewrite").is_dir(): return print("[ok] rtk-rewrite plugin already installed for hermes")
    # rtk defaults to ~/.hermes, which Hermes on Windows does not read
    os.environ["HERMES_HOME"] = str(hermes_home())
    run(["rtk", "init", "-g", "--agent", "hermes", "--auto-patch"])


def install_ponytail():
    if not shutil.which("hermes"): return print("[skip] hermes not found; ponytail not installed")
    if "ponytail" in hermes_cmd("plugins", "list", check=False).stdout: return print("[ok] ponytail plugin already installed")
    if hermes_cmd("plugins", "install", "DietrichGebert/ponytail", "--enable", check=False).returncode == 0: return print("[ok] ponytail installed")
    # Hermes install check rejects plugin.json schema (upstream INSTALL.md): manual clone + enable
    dest = hermes_home() / "plugins" / "ponytail"
    if not dest.exists() and shutil.which("git"): run(["git", "clone", "--depth", "1", "https://github.com/DietrichGebert/ponytail.git", dest])
    hermes_cmd("plugins", "enable", "ponytail")
    print("[ok] ponytail cloned + enabled; restart hermes")


def claude_settings_text():
    f = Path.home() / ".claude" / "settings.json"
    return f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""


def install_rtk_claude():
    """RTK PreToolUse hook for Claude Code (settings.json + RTK.md). Idempotent."""
    if not (shutil.which("claude") and shutil.which("rtk")): return print("[skip] rtk/claude missing; rtk claude hook not applied")
    if "rtk" in claude_settings_text() and (Path.home() / ".claude" / "RTK.md").is_file(): return print("[ok] rtk hook already installed for claude")
    run(["rtk", "init", "-g", "--auto-patch"])
    print("[ok] rtk hook installed for claude; restart Claude Code")


def install_ponytail_claude():
    """Ponytail plugin for Claude Code via native `claude plugin` CLI. Idempotent."""
    if not shutil.which("claude"): return print("[skip] claude not found; ponytail (claude) not installed")
    def claude(*a): return subprocess.run(["claude", "plugin", *a], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if "ponytail@" in claude("list").stdout: return print("[ok] ponytail plugin already installed for claude")
    if "ponytail" not in claude("marketplace", "list").stdout:
        r = claude("marketplace", "add", "DietrichGebert/ponytail")
        if r.returncode: return print(f"[warn] ponytail marketplace add failed: {(r.stdout + r.stderr).strip()[:200]}")
    r = claude("install", "ponytail@ponytail")
    print("[ok] ponytail installed for claude; restart Claude Code" if r.returncode == 0 else f"[warn] ponytail install failed: {(r.stdout + r.stderr).strip()[:200]}")


def install_9router():
    npm = shutil.which("npm")
    if not npm: raise RuntimeError("npm unavailable; install Node.js then rerun")
    listed = subprocess.run([npm, "list", "-g", "9router", "--depth=0"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if listed.returncode == 0 and "9router@" in listed.stdout:
        print("[ok] 9router already installed globally")
    else:
        # Flag, not `npm config set`: that would overwrite the user's existing allow-scripts list.
        run([npm, "install", "-g", "--allow-scripts=9router", "9router"])
    binary = shutil.which("9router")
    if binary: run([binary, "--version"])
    else: print("[warn] 9router installed; reopen terminal to refresh PATH")


def install_9router_skill():
    target = ROOT / "Skills" / "9router" / "SKILL.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(SKILL_URL, timeout=30) as response: content = response.read()
    if not content.startswith(b"---") or b"name: 9router" not in content: raise RuntimeError("Upstream 9Router skill failed validation")
    content = content.replace(b"\r\n", b"\n")  # LF, matches .gitattributes
    if target.is_file() and target.read_bytes() == content: return print(f"[ok] 9Router skill unchanged: {target}")
    target.write_bytes(content)
    print(f"[ok] 9Router skill: {target}")


def main():
    if "--start" in sys.argv: return start_services()
    print(f"Platform: {platform.system()} / {platform.machine()}")
    if platform.system() not in {"Windows", "Linux", "Darwin"}: raise RuntimeError("Unsupported operating system")
    install_rtk(); install_rtk_hermes(); install_rtk_claude(); install_python_tools(); install_headroom(); route_hermes_via_headroom(); install_ponytail(); install_ponytail_claude(); install_9router(); install_9router_skill(); install_autostart(); start_now()
    print("[ok] All requested install steps completed; restart agent sessions if needed")






if __name__ == "__main__":
    try: main()
    except (subprocess.CalledProcessError,OSError,RuntimeError) as exc: print(f"[failed] {exc}",file=sys.stderr); sys.exit(1)
