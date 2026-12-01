#!/usr/bin/env python3
"""Secret store bersama agent-inject: kredensial/kredensial.vault.

Windows: tiap nilai dienkripsi DPAPI (CurrentUser) dengan entropy = prefix acak; prefix disimpan
terenkripsi DPAPI di kredensial/prefix.dat. Format sama dengan vault Lily, jadi Lily bisa membacanya.
POSIX: DPAPI tidak ada -> nilai base64 di file chmod 600.
# ponytail: POSIX hanya dilindungi permission file; upgrade = libsecret/Keychain bila dibutuhkan.

Pemakaian (agent membaca nilai secara terarah, tidak pernah dump):
  python kredensial.py list
  python kredensial.py set GITHUB_TOKEN            # input tersembunyi; atau --stdin
  python kredensial.py run GITHUB_TOKEN -- gh repo list   # nilai hanya ke env proses anak (disarankan)
  python kredensial.py get GITHUB_TOKEN            # stdout, hanya untuk substitusi $(...)
  python kredensial.py delete GITHUB_TOKEN
  python kredensial.py migrate                     # kredensial.env plaintext -> vault, lalu hapus .env
"""
import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("LAST_RITE_SETUP_ROOT") or Path(__file__).resolve().parent)
CRED_DIR = ROOT / "kredensial"
VAULT = CRED_DIR / "kredensial.vault"
PREFIX_FILE = CRED_DIR / "prefix.dat"
LEGACY_ENV = CRED_DIR / "kredensial.env"
PREFIX_ENTROPY = b"agent-inject-prefix"
NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
WIN = sys.platform == "win32"


class VaultError(Exception):
    pass


# ---------- DPAPI (Windows, ctypes) ----------
def _dpapi(fn_name, data, entropy):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    def blob(b):
        buf = ctypes.create_string_buffer(b, len(b))
        return Blob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))), buf

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    src, k1 = blob(data)
    ent, k2 = blob(entropy)
    out = Blob()
    fn = getattr(crypt32, fn_name)
    fn.argtypes = [ctypes.POINTER(Blob), wintypes.LPCWSTR, ctypes.POINTER(Blob), ctypes.c_void_p,
                   ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    if not fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0, ctypes.byref(out)):
        raise VaultError("DPAPI gagal (%s): vault dibuat user/PC lain atau prefix salah" % fn_name)
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))
        del k1, k2


def _protect(value, prefix):
    raw = value.encode("utf-8")
    return base64.b64encode(_dpapi("CryptProtectData", raw, prefix) if WIN else raw).decode("ascii")


def _unprotect(token, prefix):
    raw = base64.b64decode(token, validate=True)
    return (_dpapi("CryptUnprotectData", raw, prefix) if WIN else raw).decode("utf-8")


# ---------- file & izin ----------
def _restrict(path):
    """Hanya user aktif (+SYSTEM di Windows) yang boleh akses."""
    if WIN:
        user = os.environ.get("USERNAME", "")
        if user:
            d = path.is_dir()
            subprocess.run(["icacls", str(path), "/inheritance:r",
                            "/grant:r", "%s:%sF" % (user, "(OI)(CI)" if d else ""),
                            "/grant:r", "SYSTEM:%sF" % ("(OI)(CI)" if d else "")], capture_output=True)
    else:
        os.chmod(path, 0o700 if path.is_dir() else 0o600)


def _atomic_write(path, data):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    _restrict(path)


def _prefix(create=False):
    if PREFIX_FILE.exists():
        raw = PREFIX_FILE.read_bytes()
        return (_dpapi("CryptUnprotectData", raw, PREFIX_ENTROPY) if WIN else base64.b64decode(raw)).decode()
    if not create:
        raise VaultError("prefix belum ada; jalankan: python kredensial.py set <KEY> atau migrate")
    p = "AI_" + secrets.token_urlsafe(18)
    CRED_DIR.mkdir(parents=True, exist_ok=True)
    _restrict(CRED_DIR)
    _atomic_write(PREFIX_FILE, _dpapi("CryptProtectData", p.encode(), PREFIX_ENTROPY) if WIN
                  else base64.b64encode(p.encode()))
    return p


def _load():
    if not VAULT.exists():
        return {"meta": None, "entries": {}}
    data = json.loads(VAULT.read_text(encoding="utf-8"))
    if not isinstance(data.get("entries"), dict):
        raise VaultError("kredensial.vault rusak")
    return data


def _key(data, create=False):
    """Prefix -> entropy, diverifikasi dengan PBKDF2 di meta (deteksi prefix.dat yang tertukar)."""
    p = _prefix(create).encode()
    meta = data.get("meta")
    if not meta:
        salt = os.urandom(16)
        data["meta"] = {"salt": base64.b64encode(salt).decode(),
                        "check": base64.b64encode(hashlib.pbkdf2_hmac("sha256", p, salt, 200000)).decode()}
        return p
    salt, check = base64.b64decode(meta["salt"]), base64.b64decode(meta["check"])
    if not hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", p, salt, 200000), check):
        raise VaultError("prefix tidak cocok dengan kredensial.vault")
    return p


def _name(n):
    if not NAME.fullmatch(n or ""):
        raise VaultError("nama key tidak valid: %r" % n)
    return n


# ---------- API ----------
def names():
    return sorted(_load()["entries"])


def get(name):
    data = _load()
    tok = data["entries"].get(_name(name))
    return None if tok is None else _unprotect(tok, _key(data))


def put(name, value):
    if not value:
        raise VaultError("nilai kosong")
    data = _load()
    data["entries"][_name(name)] = _protect(value, _key(data, create=True))
    CRED_DIR.mkdir(parents=True, exist_ok=True)
    _atomic_write(VAULT, json.dumps(data, indent=2).encode("utf-8"))


def delete(name):
    data = _load()
    if data["entries"].pop(_name(name), None) is None:
        return False
    _atomic_write(VAULT, json.dumps(data, indent=2).encode("utf-8"))
    return True


def migrate():
    """Pindahkan kredensial.env plaintext ke vault; .env dihapus hanya bila semua nilai terverifikasi."""
    if not LEGACY_ENV.exists():
        return 0
    pairs = {}
    for line in LEGACY_ENV.read_text(encoding="utf-8", errors="replace").splitlines():
        k, sep, v = line.strip().partition("=")
        if sep and not line.lstrip().startswith("#") and NAME.fullmatch(k.strip()):
            pairs[k.strip()] = v.strip().strip('"').strip("'")
    for k, v in pairs.items():
        if v:
            put(k, v)
    if all(get(k) == v for k, v in pairs.items() if v):
        LEGACY_ENV.unlink()
    else:
        raise VaultError("verifikasi gagal; kredensial.env tidak dihapus")
    pairs.clear()
    return len(names())


def main(argv=None):
    ap = argparse.ArgumentParser(description="Secret store bersama agent-inject (DPAPI + prefix acak).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    g = sub.add_parser("get"); g.add_argument("name")
    s = sub.add_parser("set"); s.add_argument("name"); s.add_argument("--stdin", action="store_true")
    d = sub.add_parser("delete"); d.add_argument("name")
    r = sub.add_parser("run"); r.add_argument("names"); r.add_argument("command", nargs=argparse.REMAINDER)
    sub.add_parser("migrate")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            print("\n".join(names()))
        elif a.cmd == "get":
            v = get(a.name)
            if v is None:
                print("[x] %s tidak ada" % a.name, file=sys.stderr)
                return 1
            sys.stdout.write(v)
        elif a.cmd == "set":
            v = sys.stdin.readline().rstrip("\r\n") if a.stdin else getpass.getpass("Nilai %s (tersembunyi): " % a.name)
            put(a.name, v)
            print("[ok] %s tersimpan" % a.name)
        elif a.cmd == "delete":
            print("[ok] dihapus" if delete(a.name) else "[i] tidak ada")
        elif a.cmd == "run":
            cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
            if not cmd:
                ap.error("perintah kosong: run KEY[,KEY] -- <perintah>")
            env = dict(os.environ)
            for n in a.names.split(","):
                v = get(n)
                if v is None:
                    print("[x] %s tidak ada" % n, file=sys.stderr)
                    return 1
                env[n] = v
            return subprocess.call(cmd, env=env)
        elif a.cmd == "migrate":
            print("[ok] %d key di kredensial.vault; kredensial.env plaintext dihapus" % migrate()
                  if LEGACY_ENV.exists() else "[i] tidak ada kredensial.env untuk dimigrasi")
    except (VaultError, ValueError, KeyError, OSError) as e:
        print("[x] %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
