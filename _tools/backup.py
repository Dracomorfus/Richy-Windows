"""Opt-in encrypted snapshots and conflict-aware Google Workspace sync."""

import argparse
import base64
from datetime import datetime, UTC
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import zlib

import connections
from native import ROOT, home, local, atomic, save, fcntl, config
from sync import index, FOLDERS, sync
from vaults import Drive, Github, NAME, LIMIT, authorize, protect

MAGIC = b"RichyWin01"
PREFS = ("provider", "model", "slots")


def passphrase(confirm=False):
    if not sys.stdin.isatty():
        raise ValueError("Enter a passphrase in an interactive terminal.")
    password = getpass.getpass("Backup passphrase (12+ characters) > ")
    if len(password) < 12 or (confirm and password != getpass.getpass("Repeat passphrase > ")):
        raise ValueError("Passphrases must match and have at least 12 characters.")
    return password.encode()


def key(password, salt):
    return hashlib.scrypt(password, salt=salt, n=2**15, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)


def seal(payload, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    raw = json.dumps(payload, sort_keys=True).encode()
    if len(raw) > LIMIT:
        raise ValueError("Snapshot exceeds 32 MiB before compression. Reduce workspace size.")
    return MAGIC + salt + nonce + AESGCM(key(password, salt)).encrypt(nonce, zlib.compress(raw), MAGIC)


def unseal(data, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag

    if not data.startswith(MAGIC) or not 54 <= len(data) <= LIMIT + 65536:
        raise ValueError("Invalid snapshot")
    body = data[len(MAGIC) :]
    try:
        compressed = AESGCM(key(password, body[:16])).decrypt(body[16:28], body[28:], MAGIC)
    except InvalidTag as e:
        raise ValueError("Wrong passphrase or damaged snapshot.") from e
    decoder = zlib.decompressobj()
    raw = decoder.decompress(compressed, LIMIT + 1)
    if len(raw) > LIMIT or not decoder.eof:
        raise ValueError("Invalid snapshot size.")
    return json.loads(raw)


def capture(root):
    manifest = index(root)
    if sum((root / path).stat().st_size for path in manifest) > 23 * 1024 * 1024:
        raise ValueError("Keep the selected workspace under 23 MiB.")
    files = {}
    for name, digest in manifest.items():
        data = (root / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Workspace changed. Retry.")
        files[name] = base64.b64encode(data).decode()
    return files


def extract(files, folder):
    if folder.exists():
        raise ValueError("Choose a new, empty destination path.")
    checked = {}
    unique = set()
    for name, value in files.items():
        pieces = name.split("/")
        if (
            not any(name.startswith(f + "/") for f in FOLDERS)
            or any(
                not part
                or part.startswith(".")
                or part.endswith((" ", "."))
                or any(c in '<>:"|?*\\' or ord(c) < 32 for c in part)
                or re.fullmatch(
                    r"(?i)(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])", part.split(".")[0].rstrip()
                )
                for part in pieces
            )
            or name.casefold() in unique
        ):
            raise ValueError("Invalid or duplicate snapshot path.")
        unique.add(name.casefold())
        checked[name] = base64.b64decode(value, validate=True)
    folder.mkdir(parents=True)
    for name, data in checked.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)


def names(store):
    return list(store.entries())


def publish(store, password, files, settings, history):
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    name = stamp + "-" + secrets.token_hex(8) + ".richy"
    payload = {
        "files": files,
        "preferences": {k: settings[k] for k in PREFS if k in settings},
        "previous": history[-1] if history else None,
    }
    data = seal(payload, password)
    if names(store) != history:
        raise ValueError("Vault changed while preparing this snapshot.")
    store.upload(name, data)
    if store.download(name) != data:
        raise ValueError("Remote snapshot verification failed.")
    return name


def read(store, password, name):
    if not NAME.fullmatch(name) or name not in store.entries():
        raise ValueError("Unknown snapshot")
    return unseal(store.download(name), password)


def restore(store, password, name, into):
    payload = read(store, password, name)
    target = Path(into).expanduser().absolute()
    if (
        target.exists()
        or target.is_symlink()
        or target.resolve().is_relative_to(home())
        or target.resolve().is_relative_to(ROOT)
    ):
        raise ValueError("Restore to a fresh folder outside the repository and live data home.")
    prefs = {k: v for k, v in payload["preferences"].items() if k in PREFS}
    connections.validate({**connections.DEFAULTS, **prefs})
    extract(payload["files"], target)
    for sub in FOLDERS:
        (target / sub).mkdir(parents=True, exist_ok=True)
    if capture(target) != payload["files"]:
        raise ValueError("Restore verification failed.")
    return {"restored": str(target), "preferences": prefs, "files": len(payload["files"])}


def exchange(store, password, apply):
    if not store.identity.startswith("workspace:"):
        raise ValueError("Sync requires Google Workspace.")
    token = hashlib.sha256((store.identity + "|" + str(home())).encode()).hexdigest()
    ledger = local() / ("drive-" + token + ".json")
    history = names(store)
    data = read(store, password, history[-1]) if history else {"files": {}}
    if history and data.get("previous") != (history[-2] if len(history) > 1 else None):
        raise ValueError("Divergent snapshot history. Review snapshots before syncing.")
    if not history and ledger.exists():
        raise ValueError("Remote history unavailable. No files changed.")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        remote = root / "remote"
        extract(data["files"], remote)
        staged = root / "sync.json"
        if ledger.exists():
            atomic(staged, ledger.read_bytes())
        plan = sync(home(), remote, staged, False)
        if not apply or plan["conflicts"]:
            return plan
        if names(store) != history:
            raise ValueError("Drive changed. Retry sync.")
        plan = sync(home(), remote, staged, True)
        if not plan["applied"]:
            return plan
        if plan["upload"]:
            plan["snapshot"] = publish(store, password, capture(remote), connections.read(ROOT), history)
        if not history and not plan["upload"]:
            return plan
        atomic(ledger, staged.read_bytes())
        return plan


def main(args):
    folder = local() / "vaults"
    folder.mkdir(parents=True, exist_ok=True)
    github_file = folder / "github.json"
    auth = folder / "workspace.dpapi"
    remembered = folder / "auto.dpapi"
    with (folder / "operation.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "status":
            return {
                "github": github_file.is_file(),
                "workspace": auth.is_file(),
                "auto": remembered.is_file(),
            }
        if args.action == "connect":
            if args.store == "github":
                if not args.repo:
                    raise ValueError("Specify --repo richy-backup-NAME")
                vault = Github(args.repo, args.create)
                save(github_file, {"repo": args.repo, "identity": vault.identity})
            else:
                if (
                    not args.client
                    or not args.domain
                    or not re.fullmatch(r"[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", args.domain)
                ):
                    raise ValueError("Supply --client DESKTOP_OAUTH_JSON and --domain example.org")
                account = authorize(args.client, args.domain)
                vault = Drive.open(account)
                remembered.unlink(missing_ok=True)
                protect(auth, json.dumps(account).encode())
            return {"connected": args.store}
        if args.action == "disconnect":
            if args.store == "workspace":
                remembered.unlink(missing_ok=True)
            (github_file if args.store == "github" else auth).unlink(missing_ok=True)
            return {"disconnected": args.store, "remote_deleted": False}
        if args.action == "auto" and args.mode == "off":
            remembered.unlink(missing_ok=True)
            return {"automatic": False}
        if args.store == "github":
            profile = json.loads(github_file.read_text())
            vault = Github(profile["repo"])
            if profile["identity"] != vault.identity:
                raise ValueError("Backup repository changed.")
        else:
            vault = Drive.open(json.loads(protect(auth, None)))
        if args.action == "list":
            return {"snapshots": sorted(names(vault), reverse=True)}
        if args.action == "sync" and args.background:
            binding = json.loads(protect(remembered, None))
            if binding["home"] != str(home()) or binding["identity"] != vault.identity:
                raise ValueError("Workspace binding changed. Re-enable sync for this home.")
            password = base64.b64decode(binding["secret"])
        else:
            password = passphrase(args.action in ("save", "auto", "sync"))
        if args.action == "restore":
            result = restore(vault, password, args.name, args.into)
            if args.activate:
                if os.environ.get("RICHY_HOME"):
                    raise ValueError(
                        "The copy was restored. Unset the temporary RICHY_HOME override before switching homes."
                    )
                if not config().get("github"):
                    raise ValueError("Run setup before activating.")
                settings = connections.read(ROOT)
                for k in PREFS:
                    settings.pop(k, None)
                settings.update(result["preferences"])
                connections.save(ROOT, settings)
                remembered.unlink(missing_ok=True)
                machine = config()
                machine.pop("drive", None)
                save(local() / "machine.json", dict(machine, home=result["restored"]))
                result["active"] = True
            return result
        if args.action == "save":
            history = names(vault)
            if history:
                read(vault, password, history[-1])
            return {
                "snapshot": publish(vault, password, capture(home()), connections.read(ROOT), history),
                "verified": True,
            }
        if args.action == "auto":
            plan = exchange(vault, password, False)
            if plan["conflicts"]:
                return plan
            protect(
                remembered,
                json.dumps(
                    dict(
                        home=str(home()), identity=vault.identity, secret=base64.b64encode(password).decode()
                    )
                ).encode(),
            )
            return {"automatic": True, "plan": plan}
        return exchange(vault, password, args.apply)


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    commands.add_parser("status")
    for action in ("connect", "disconnect", "save", "list", "restore"):
        sub = commands.add_parser(action)
        sub.add_argument("store", choices=["github", "workspace"])
        if action == "connect":
            sub.add_argument("--repo")
            sub.add_argument("--create", action="store_true")
            sub.add_argument("--client")
            sub.add_argument("--domain")
        if action == "restore":
            sub.add_argument("name")
            sub.add_argument("--into", required=True)
            sub.add_argument("--activate", action="store_true")
    auto = commands.add_parser("auto")
    auto.add_argument("mode", choices=["on", "off"])
    auto.set_defaults(store="workspace")
    run = commands.add_parser("sync")
    run.set_defaults(store="workspace")
    run.add_argument("--apply", action="store_true")
    run.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    try:
        result = main(args)
        print(json.dumps(result, indent=2))
        return 1 if result.get("conflicts") else 0
    except ImportError:
        sys.exit("Install optional packages with Setup.cmd --install --workspace.")
    except ValueError as exc:
        if type(exc) is ValueError:
            sys.exit(str(exc))
        sys.exit("Backup data or provider response was invalid.")
    except Exception as exc:
        sys.exit(
            "Vault unavailable (" + type(exc).__name__ + "). Check connection, libraries and permissions."
        )


if __name__ == "__main__":
    sys.exit(cli())
