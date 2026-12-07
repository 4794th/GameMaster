"""Read-only questions a front end asks the Mac: which iPhones are connected, which Apple teams can sign, how much
disk is free. Nothing here changes anything."""
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from . import cleanup
from .detect import InputKind, detect

Runner = Callable[..., tuple[int, str]]

_IDENTITY = re.compile(r'"((?:Apple Development|iPhone Developer): [^"]+)"')
_PEM = re.compile(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", re.S)
_TEAM_ID = re.compile(r"[A-Z0-9]{10}")


def default_run(argv: list[str], input: str | None = None) -> tuple[int, str]:
    try:
        p = subprocess.run(argv, input=input, capture_output=True, text=True)
    except OSError:
        return 127, ""
    return p.returncode, p.stdout


def _reachable_udids(run: Runner) -> set[str]:
    """Phones libimobiledevice can reach right now: plugged in by cable (-l) or on the network (-n)."""
    found: set[str] = set()
    for flag in ("-l", "-n"):
        code, out = run(["idevice_id", flag])
        if code == 0:
            found |= {line.split()[0] for line in out.splitlines() if line.strip()}
    return found


def _table_states(run: Runner) -> dict[str, str]:
    """devicectl's own text table: udid -> its State word ("available", "connected", "unavailable", ...)."""
    code, out = run(["xcrun", "devicectl", "list", "devices"])
    states = {}
    if code == 0:
        for line in out.splitlines():
            m = re.search(r"([0-9A-Za-z-]{8,})\s*\(UDID\)\s+(\S+)", line)
            if m:
                states[m.group(1)] = m.group(2).lower()
    return states


def devices(run: Runner = default_run) -> list[dict]:
    """Physical iPhones and iPads Xcode knows about.

    `connected` means the phone can be reached now. devicectl's own `tunnelState` is NOT that: it reads "disconnected"
    for a phone that is plugged in and paired, because the tunnel only opens when a command needs it. So the phone
    counts as connected when libimobiledevice lists it (cable or network) or devicectl's table calls it available."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "devices.json"
        code, _ = run(["xcrun", "devicectl", "list", "devices", "--json-output", str(out)])
        if code != 0 or not out.exists():
            return []
        try:
            raw = json.loads(out.read_text())["result"]["devices"]
        except (ValueError, KeyError):
            return []
    reachable = _reachable_udids(run)
    states = _table_states(run)
    found = []
    for dev in raw:
        hw, props, conn = (dev.get(k, {}) for k in ("hardwareProperties", "deviceProperties", "connectionProperties"))
        if hw.get("reality") != "physical" or hw.get("platform") != "iOS" or not hw.get("udid"):
            continue
        udid = hw["udid"]
        connected = (udid in reachable or states.get(udid) in ("available", "connected")
                     or conn.get("tunnelState") == "connected")
        found.append({"udid": udid, "name": props.get("name", ""), "model": hw.get("marketingName", ""),
                      "os": props.get("osVersionNumber", ""), "connected": connected,
                      "paired": conn.get("pairingState") == "paired"})
    return found


def _subject_fields(subject: str) -> dict[str, str]:
    fields = {}
    for part in re.split(r"(?<!\\),", subject.replace("subject=", "", 1).strip()):
        key, sep, value = part.partition("=")
        if sep:
            fields[key.strip()] = value.replace("\\,", ",").strip()
    return fields


def teams(run: Runner = default_run) -> list[dict]:
    """Apple team ids found in the Apple Development certificates in the keychain (the id is the certificate's OU)."""
    code, text = run(["security", "find-identity", "-v", "-p", "codesigning"])
    if code != 0:
        return []
    found: dict[str, str] = {}
    for name in dict.fromkeys(_IDENTITY.findall(text)):
        code, pem = run(["security", "find-certificate", "-a", "-p", "-c", name])
        if code != 0:
            continue
        for block in _PEM.findall(pem):
            rc, subject = run(["openssl", "x509", "-noout", "-subject", "-nameopt", "RFC2253"], input=block)
            if rc != 0:
                continue
            fields = _subject_fields(subject)
            team = fields.get("OU", "")
            if _TEAM_ID.fullmatch(team) and team not in found:
                found[team] = fields.get("O", "")
    return [{"id": i, "name": n} for i, n in found.items()]


def porter_games_dir(environment: dict | None = None) -> Path:
    """Where mac-game-porter keeps the games it unpacked (PORTER_HOME moves it)."""
    return cleanup.porter_home(environment) / "games"


def earlier_unpacks(games: Path | None = None) -> list[dict]:
    """Unpacked games already on this Mac that GameMaster can build, so a repack need not be unpacked again."""
    games = Path(games) if games else porter_games_dir()
    if not games.is_dir():
        return []
    found = []
    for folder in sorted(p for p in games.iterdir() if p.is_dir() and not p.name.startswith(".")):
        kind = detect(folder)
        if kind in (InputKind.SWITCH1, InputKind.SWITCH2, InputKind.DUMP, InputKind.WINDOWS):
            found.append({"name": folder.name, "path": str(folder), "kind": kind.value,
                          "bytes": cleanup.folder_size(folder)})
    return found


def disk(path: Path) -> dict:
    """Free and total bytes of the volume `path` is (or would be) on."""
    probe = Path(path)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    usage = shutil.disk_usage(probe)
    return {"path": str(path), "free_bytes": usage.free, "total_bytes": usage.total}
