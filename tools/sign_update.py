"""Sign the update feeds, so an installed Compago only takes updates that really come from us.

    python tools/sign_update.py keygen                 make the signing key (once, on the release PC)
    python tools/sign_update.py sign dist/latest.json  -> dist/latest.json.sig
    python tools/sign_update.py verify dist/latest.json
    python tools/sign_update.py release v0.70.0-beta   sign the feeds of a GitHub release (needs gh)

The private key lives outside the repository, by default in ~/.compago-signing/update-key.pem
(COMPAGO_SIGNING_KEY points elsewhere). Whoever has that file can ship updates to every
Compago, so keep a copy somewhere safe and offline, and never commit, upload or paste it.
If it is lost, no new version can update itself any more: people would have to install
the next Setup by hand once, with a new key in compago.UPDATE_KEYS.

The public key is printed by `keygen` and goes into compago/__init__.py (UPDATE_KEYS).
"""

import argparse
import base64
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_KEY = Path.home() / ".compago-signing" / "update-key.pem"
FEEDS = ("latest.json", "latest-linux.json")


def key_path(path=None):
    return Path(path or os.environ.get("COMPAGO_SIGNING_KEY") or DEFAULT_KEY).expanduser().resolve()


def _inside_repo(path):
    try:
        path.relative_to(ROOT)
        return True
    except ValueError:
        return False


def public_key_text(private):
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    return base64.b64encode(private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()


def keygen(path=None):
    """Make a new private key file; returns the public key (base64). Never overwrites a key."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    path = key_path(path)
    if _inside_repo(path):
        raise SystemExit(f"{path} liegt im Repository. Der private Schlüssel gehört nie hierher.")
    if path.exists():
        raise SystemExit(f"{path} gibt es schon. Ein vorhandener Schlüssel wird nie überschrieben.")
    path.parent.mkdir(parents=True, exist_ok=True)
    private = Ed25519PrivateKey.generate()
    pem = private.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(pem)
    return public_key_text(private)


def load(path=None):
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    path = key_path(path)
    if not path.is_file():
        raise SystemExit(f"Kein Signierschlüssel unter {path}. Erst `python tools/sign_update.py keygen`, "
                         "oder COMPAGO_SIGNING_KEY auf die Datei zeigen lassen.")
    return load_pem_private_key(path.read_bytes(), password=None)


def sign(feed, key=None):
    """Write FEED.sig next to the feed: the base64 Ed25519 signature of its exact bytes."""
    from compago import UPDATE_KEYS
    private = load(key)
    if public_key_text(private) not in UPDATE_KEYS:
        raise SystemExit("Dieser Schlüssel passt zu keinem Eintrag in compago.UPDATE_KEYS. Die App würde "
                         "die Signatur ablehnen.")
    feed = Path(feed)
    out = feed.with_name(feed.name + ".sig")
    out.write_text(base64.b64encode(private.sign(feed.read_bytes())).decode() + "\n", encoding="ascii")
    return out


def verify(feed):
    from compago.integrations import updater
    feed = Path(feed)
    sig = feed.with_name(feed.name + ".sig")
    return sig.is_file() and updater.verify(feed.read_bytes(), sig.read_text(encoding="ascii"))


def require_keys():
    """Stop a build whose app could never verify an update (no public key set yet)."""
    from compago import UPDATE_KEYS
    if not UPDATE_KEYS:
        raise SystemExit("compago.UPDATE_KEYS ist leer. Ohne öffentlichen Schlüssel könnte sich diese Version "
                         "nie mehr selbst aktualisieren. Erst `python tools/sign_update.py keygen`.")


def release(tag, key=None):
    """Download the feeds of a GitHub release, sign them and upload the signatures (gh CLI)."""
    with tempfile.TemporaryDirectory(prefix="compago-sign-") as folder:
        signed = []
        for name in FEEDS:
            got = subprocess.run(["gh", "release", "download", tag, "-p", name, "-D", folder, "--clobber"],
                                 capture_output=True, text=True, cwd=ROOT)
            if got.returncode != 0:
                print(f"{name}: nicht im Release {tag}, übersprungen")
                continue
            signed.append(str(sign(Path(folder) / name, key)))
        if not signed:
            raise SystemExit(f"Im Release {tag} liegt kein Feed.")
        subprocess.run(["gh", "release", "upload", tag, *signed, "--clobber"], check=True, cwd=ROOT)
        return signed


def main(argv=None):
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("keygen", "sign", "verify", "release"):
        cmd = sub.add_parser(name)
        if name in ("sign", "verify"):
            cmd.add_argument("feed")
        if name == "release":
            cmd.add_argument("tag")
        if name != "verify":
            cmd.add_argument("--key", help="private key file (default ~/.compago-signing/update-key.pem)")
    args = parser.parse_args(argv)
    if args.command == "keygen":
        public = keygen(args.key)
        print(f"Privater Schlüssel: {key_path(args.key)}  (sicher aufheben, nie teilen)")
        print("Öffentlicher Schlüssel für compago/__init__.py, UPDATE_KEYS:")
        print(f'UPDATE_KEYS = ("{public}",)')
    elif args.command == "sign":
        print(sign(args.feed, args.key))
    elif args.command == "verify":
        ok = verify(args.feed)
        print("Signatur gültig" if ok else "Signatur fehlt oder ist ungültig")
        return 0 if ok else 1
    else:
        for path in release(args.tag, args.key):
            print(f"hochgeladen: {Path(path).name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
