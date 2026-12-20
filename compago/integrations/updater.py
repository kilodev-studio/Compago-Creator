"""Updates inside the app, so a new version does not have to be installed by hand.

How it works:
- Every release publishes a small file `latest.json` next to the Setup (tools/make_setup.py
  writes it): version, Setup file name, its SHA-256, size and the CHANGELOG line.
- Compago reads that file (on start in the background, or with "Nach Updates suchen"),
  compares the version, downloads the Setup into a temp folder, checks the SHA-256 and starts it
  silently. The Setup has a fixed AppId, so it replaces the program in place; the user's data in
  %APPDATA%\\Compago is never touched. Afterwards Compago starts again by itself.
- Only https addresses (or this PC, for tests) are accepted; a file whose checksum does not
  match is deleted and never started.
- The checksum alone only proves the download is complete, not who made it: whoever could
  upload a Setup could upload a matching latest.json too. So every feed is signed (Ed25519) on
  the developer's PC with a key that never leaves it, the signature sits next to the feed
  (latest.json.sig) and Compago checks it against the public keys in compago.UPDATE_KEYS before
  it trusts a single field of the feed.
- Linux: the release also carries `latest-linux.json` and the AppImage. Compago downloads
  the new AppImage, checks it the same way, puts it in place of the running one ($APPIMAGE) and
  starts it. Data in ~/.local/share/Compago is never touched.
No Qt here (runs in a worker thread).
"""

import base64
import binascii
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlparse

from .. import UPDATE_FEED, UPDATE_FEED_LINUX, UPDATE_KEYS, __version__
from ..i18n import tr
from ..storage import settings_store

AUTO_KEY = "update_auto_check"           # look on start (default on)
SKIP_KEY = "update_skipped"              # a version the user said "not now" to (no reminder for it)
# no window, own process group, outlives Compago. Not DETACHED_PROCESS: PowerShell without a console
# quits at once
LAUNCH_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
VERSION = re.compile(r"^\d+\.\d+\.\d+$")
SILENT = ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]


class UpdateError(Exception):
    """A readable reason (shown in Settings)."""


def parse(version):
    return tuple(int(x) for x in version.split("."))


def newer(candidate, current=__version__):
    return parse(candidate) > parse(current)


def linux():
    return sys.platform.startswith("linux")


def feed_url():
    """The feed to read. COMPAGO_UPDATE_FEED (tests, staging) only counts when Compago runs from
    the source; the installed app always reads the real feed."""
    override = None if getattr(sys, "frozen", False) else os.environ.get("COMPAGO_UPDATE_FEED")
    return override or (UPDATE_FEED_LINUX if linux() else UPDATE_FEED)


def auto_check(db_path=None):
    return bool(settings_store.get(AUTO_KEY, True, db_path))


def set_auto_check(on, db_path=None):
    settings_store.set(AUTO_KEY, bool(on), db_path)


def _allowed(url):
    u = urlparse(url)
    if u.scheme == "https":
        return True
    local = u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost")
    return local and not getattr(sys, "frozen", False)          # plain http only for tests from source


def signature_url(feed):
    """Where the signature of a feed lies: right next to it (…/latest.json.sig)."""
    path = urlparse(feed).path
    return urljoin(feed, os.path.basename(path) + ".sig")


def verify(data, signature, keys=None):
    """True when `signature` (base64 text) is an Ed25519 signature of the bytes `data` by one of
    `keys` (base64 public keys, default compago.UPDATE_KEYS)."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        sig = base64.b64decode(signature.strip(), validate=True)
    except (binascii.Error, ValueError, AttributeError):
        return False
    for key in (UPDATE_KEYS if keys is None else keys):
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(key)).verify(sig, data)
            return True
        except (InvalidSignature, ValueError, binascii.Error):
            continue
    return False


def _open(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": f"Compago/{__version__}"})
    return urllib.request.urlopen(req, timeout=timeout)            # noqa: S310 (scheme checked by _allowed)


def check(url=None, opener=_open, keys=None):
    """The newer release as a dict, or None when this version is the newest. Raises UpdateError."""
    url = url or feed_url()
    if not url:
        raise UpdateError(tr("Für diese Version ist noch keine Update-Quelle eingerichtet."))
    if not _allowed(url):
        raise UpdateError(tr("Die Update-Adresse ist nicht sicher (nur https)."))
    try:
        with opener(url) as answer:
            raw = answer.read(64 * 1024)
    except OSError:
        raise UpdateError(tr("Keine Verbindung zum Update-Server. Ist das Internet an?")) from None
    try:
        with opener(signature_url(url)) as answer:
            signature = answer.read(1024).decode("ascii", "replace")
    except OSError:
        signature = ""
    if not verify(raw, signature, keys):
        raise UpdateError(tr("Das Update ist nicht von Compago signiert und wird nicht installiert. "
                             "Versuch es später noch einmal."))
    try:
        info = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise UpdateError(tr("Die Update-Information ist beschädigt.")) from None
    if not isinstance(info, dict):
        raise UpdateError(tr("Die Update-Information ist beschädigt."))
    version = str(info.get("version", ""))
    sha = str(info.get("sha256", "")).lower()
    if not VERSION.match(version) or not re.fullmatch(r"[0-9a-f]{64}", sha) or not info.get("file"):
        raise UpdateError(tr("Die Update-Information ist beschädigt."))
    if not newer(version):
        return None
    setup = urljoin(url, str(info["file"]))
    if not _allowed(setup):
        raise UpdateError(tr("Die Update-Adresse ist nicht sicher (nur https)."))
    name = os.path.basename(urlparse(setup).path)
    return {"version": version, "url": setup, "file": name, "sha256": sha, "size": int(info.get("size") or 0),
            "notes": _notes(info)}


def _notes(info):
    """The update note in the language Compago is set to (German, or the old single
    text, when the feed has none in that language)."""
    from ..i18n import language
    texts = info.get("notes_i18n")
    text = texts.get(language()) if isinstance(texts, dict) else None
    if not text and isinstance(texts, dict):
        text = texts.get("de")
    return str(text or info.get("notes") or "")[:2000]


def download(release, folder=None, progress=None, opener=_open):
    """Fetch the Setup and check its SHA-256; returns its path. Raises UpdateError."""
    folder = Path(folder or tempfile.mkdtemp(prefix="compago-update-"))
    name = release.get("file") or ""
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", name) or sys.platform == "win32":
        name = (f"Compago-Creator-Setup-v{release['version']}.exe" if sys.platform == "win32"
                else f"Compago-Creator-v{release['version']}.AppImage")
    target = folder / name
    digest, done = hashlib.sha256(), 0
    try:
        with opener(release["url"], timeout=60) as answer, open(target, "wb") as out:
            total = release.get("size") or int(answer.headers.get("Content-Length") or 0)
            while True:
                chunk = answer.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if progress and total:
                    progress(min(done / total, 1.0))
    except OSError:
        target.unlink(missing_ok=True)
        raise UpdateError(tr("Der Download ist abgebrochen. Bitte noch einmal versuchen.")) from None
    if digest.hexdigest() != release["sha256"]:
        target.unlink(missing_ok=True)
        raise UpdateError(tr("Die heruntergeladene Datei ist nicht die erwartete. Sie wurde gelöscht."))
    return target


def appimage():
    """The running AppImage file (Linux), or None."""
    path = os.environ.get("APPIMAGE")
    return path if path and os.path.isfile(path) else None


def installed():
    """True when this is the installed app (Compago.exe from the Setup, or the Linux AppImage),
    not a run from source."""
    if not getattr(sys, "frozen", False):
        return False
    return sys.platform == "win32" or (linux() and appimage() is not None)


def replace_appimage(new_file, target=None):
    """Put the downloaded AppImage in place of the running one (Linux). Returns the target path.

    Copied next to the target first and then renamed over it, so a full disk or a crash never
    leaves half a file. The running Compago keeps its own copy open until it quits."""
    target = Path(target or appimage() or "")
    if not str(target) or not target.is_file():
        raise UpdateError(tr("Compago läuft nicht als AppImage – bitte die neue Version von GitHub laden."))
    tmp = target.with_name(f".{target.name}.update")
    try:
        with open(new_file, "rb") as src, open(tmp, "wb") as out:
            while chunk := src.read(1024 * 1024):
                out.write(chunk)
        os.chmod(tmp, 0o755)
        os.replace(tmp, target)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise UpdateError(tr("Die neue Version konnte nicht gespeichert werden. Liegt die AppImage in einem "
                             "Ordner, in den du schreiben darfst?")) from None
    Path(new_file).unlink(missing_ok=True)
    return target


def _ps(text):
    return "'" + str(text).replace("'", "''") + "'"


def install_command(setup_path, app_exe=None):
    """The command that updates in place and starts Compago again afterwards.

    A hidden PowerShell waits for the Setup and then starts Compago.exe itself. (First tried with a
    [Run] entry in the Setup: there the Setup stayed open 1.5–4 minutes after installing, because
    Windows checks the new Compago.exe a while before it starts – seen in a real test.)"""
    app_exe = app_exe or sys.executable
    args = ",".join(_ps(a) for a in SILENT)
    script = (f"Start-Process -Wait -FilePath {_ps(setup_path)} -ArgumentList {args}; "
              f"Start-Process -FilePath {_ps(app_exe)}")
    return ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
            "-Command", script]


__all__ = ["UpdateError", "AUTO_KEY", "SKIP_KEY", "parse", "newer", "feed_url", "auto_check", "set_auto_check",
           "check", "verify", "signature_url", "download", "installed", "install_command", "appimage", "replace_appimage", "linux"]
