"""Offline licence keys for Aperture Studio (7 days / 1 / 3 / 6 / 12 months / lifetime).

Key = 16 characters (XXXX-XXXX-XXXX-XXXX) holding
    expiry date (2 bytes; 65535 = LIFETIME) + machine code (3 bytes, 000000 = any computer) + HMAC signature (5 bytes)

photo_tool.py and keygen.py both import this file, so they always agree.
"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import subprocess
import sys
import uuid

# !!! Private signing secret. Keep it. If you change it, every key issued before stops working.
SECRET = bytes.fromhex("281b5d7271b671a088ce1f2b9a584661c0a9855c8a61583c")

EPOCH = dt.date(2025, 1, 1)
LIFETIME_DAYS = 0xFFFF      # special value in the date field = never expires
LIC_FILE = os.path.expanduser("~/.aperture_studio_license.json")

_ALPHA = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")
_FIX = str.maketrans({"0": "O", "1": "I", "8": "B"})


class LicenseError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


# ------------------------------------------------------------ machine
def machine_code():
    """6-character code that identifies this computer (customer sends it to you)."""
    raw = ""
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                                 capture_output=True, text=True, timeout=5).stdout
            for line in out.splitlines():
                if "IOPlatformUUID" in line:
                    raw = line.split('"')[-2]
                    break
        elif sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                                0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                raw = str(winreg.QueryValueEx(k, "MachineGuid")[0])
    except Exception:
        pass
    if not raw:
        raw = str(uuid.getnode())
    return hashlib.sha256(("aperture|" + raw).encode()).hexdigest()[:6].upper()


# --------------------------------------------------------------- keys
def _mac(payload):
    return hmac.new(SECRET, payload, hashlib.sha256).digest()[:5]


def make_key(expiry, machine=""):
    """expiry = last valid day (datetime.date) or None for a LIFETIME key;
    machine = 6 hex chars or '' for any computer."""
    if expiry is None:
        days = LIFETIME_DAYS
    else:
        days = (expiry - EPOCH).days
        if not 0 <= days < LIFETIME_DAYS:
            raise ValueError("expiry date out of range")
    m = bytes.fromhex(machine) if machine else b"\0\0\0"
    if len(m) != 3:
        raise ValueError("machine code must be 6 hex characters")
    payload = days.to_bytes(2, "big") + m
    raw = base64.b32encode(payload + _mac(payload)).decode()
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def normalize(key):
    s = "".join(c for c in key.upper() if c not in " -\t\r\n").translate(_FIX)
    if len(s) != 16 or any(c not in _ALPHA for c in s):
        raise LicenseError("bad")
    return "-".join(s[i:i + 4] for i in range(0, 16, 4))


def parse_key(key):
    """-> (expiry date or None for lifetime, machine hex or ''). Raises LicenseError('bad') if not genuine."""
    s = normalize(key).replace("-", "")
    try:
        data = base64.b32decode(s)
    except Exception:
        raise LicenseError("bad")
    payload, sig = data[:5], data[5:]
    if not hmac.compare_digest(sig, _mac(payload)):
        raise LicenseError("bad")
    days = int.from_bytes(payload[:2], "big")
    expiry = None if days == LIFETIME_DAYS else EPOCH + dt.timedelta(days=days)
    m = payload[2:].hex().upper()
    return expiry, ("" if m == "000000" else m)


# -------------------------------------------------------------- state
def _load():
    try:
        with open(LIC_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(d):
    try:
        with open(LIC_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception:
        pass


def _today_checked(d):
    """Today's date, or None if the clock was turned back. Remembers the latest date seen."""
    today = dt.date.today()
    try:
        last = dt.date.fromisoformat(d.get("last_seen", ""))
    except (TypeError, ValueError):
        last = today
    if last > today + dt.timedelta(days=1):
        return None
    seen = max(last, today)
    if d.get("last_seen") != seen.isoformat():
        d["last_seen"] = seen.isoformat()
        _save(d)
    return today


def _evaluate(key, today):
    try:
        expiry, m = parse_key(key)
    except LicenseError as e:
        return e.code, None, 0
    if m and m != machine_code():
        return "machine", expiry, 0
    if expiry is None:                      # lifetime key
        return "ok", None, None
    left = (expiry - today).days
    if left < 0:
        return "expired", expiry, 0
    return "ok", expiry, left


def check():
    """-> (status, expiry, days_left). status: ok | none | bad | machine | expired | clock
    For a lifetime key: ("ok", None, None)."""
    d = _load()
    today = _today_checked(d)
    if today is None:
        return "clock", None, 0
    key = d.get("key")
    if not key:
        return "none", None, 0
    return _evaluate(key, today)


def activate(key):
    """Validate a typed key and, if good, remember it. Same return value as check()."""
    d = _load()
    today = _today_checked(d)
    if today is None:
        return "clock", None, 0
    res = _evaluate(key, today)
    if res[0] == "ok":
        d["key"] = normalize(key)
        _save(d)
    return res
