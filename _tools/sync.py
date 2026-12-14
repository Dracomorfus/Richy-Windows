"""Opt-in two-way sync through a folder managed by Google Drive for desktop."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys
from native import atomic, config, fcntl, home, local, save
from setup import location

FOLDERS = ("MCPFS", "state", "03_handoff/records", "memory/entries")


def ordinary(path):
    if path.is_symlink() or (
        path.exists() and getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("Refusing a link or reparse point in the sync tree")


def index(root):
    files = {}

    def visit(folder):
        ordinary(folder)
        if not folder.exists():
            return
        for p in folder.iterdir():
            ordinary(p)
            if (
                p.name.startswith(".")
                or p.name.lower().startswith(
                    ("client_secret", "credentials.", "secrets.", "token.", "cookies.")
                )
                or p.suffix.lower()
                in {
                    ".dpapi",
                    ".p12",
                    ".kdbx",
                    ".lock",
                    ".tmp",
                    ".key",
                    ".pem",
                    ".pfx",
                    ".env",
                }
            ):
                continue
            if p.is_dir():
                visit(p)
            elif p.is_file():
                if p.stat().st_size > 64 * 1024 * 1024:
                    raise ValueError("Use files up to 64 MiB in the synced workspace")
                files[p.relative_to(root).as_posix()] = sha256(p.read_bytes()).hexdigest()

    for name in FOLDERS:
        for part in Path(name).parents:
            ordinary(root / part)
        visit(root / name)
    return files


def sync(source, drive, ledger, apply):
    if source == drive or source in drive.parents or drive in source.parents:
        raise ValueError("Sync locations overlap")
    previous = json.loads(ledger.read_text()) if ledger.exists() else {}
    left, right = index(source), index(drive)
    plan = {"upload": [], "download": [], "conflicts": [], "applied": False}
    for name in sorted(left.keys() | right.keys()):
        a, b, old = left.get(name), right.get(name), previous.get(name)
        if a == b:
            continue
        # Never propagate deletes or silently restore a deleted file.
        if b == old and a:
            plan["upload"].append(name)
        elif a == old and b:
            plan["download"].append(name)
        else:
            plan["conflicts"].append(name)
    if apply and not plan["conflicts"]:
        for action, src, dst, src_index, dst_index in (
            ("upload", source, drive, left, right),
            ("download", drive, source, right, left),
        ):
            for name in plan[action]:
                target = dst / name
                data = (src / name).read_bytes()
                current = sha256(target.read_bytes()).hexdigest() if target.exists() else None
                if current != dst_index.get(name) or sha256(data).hexdigest() != src_index[name]:
                    raise ValueError("A file changed during sync. Review and retry.")
                atomic(target, data)
        final = index(source)
        if final != index(drive):
            raise ValueError("Sync changed during verification. Retry.")
        save(ledger, final)
        plan["applied"] = True
    return plan


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    try:
        drive = location(config().get("drive"))
        if not drive.parent.is_dir():
            raise ValueError("Drive is not mounted.")
        key = sha256(os.fsencode(str(home()) + "|" + str(drive))).hexdigest()[:20]
        with (local() / "sync.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = sync(home(), drive, local() / ("sync-" + key + ".json"), args.apply)
        print(json.dumps(result, indent=2))
        sys.exit(1 if result["conflicts"] else 0)
    except (ValueError, OSError) as e:
        sys.exit(str(e))
