"""Opt-in test only between this host and a named ephemeral Docker lab peer.
Uses isolated synthetic workspaces. Never enrolls or changes active user profiles.
"""

import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "_tools"))
from unittest.mock import patch

from peer import cli, transport
from peer.engine import Engine, read

DX = [
    "docker",
    "--context",
    "desktop-linux",
    "exec",
    "-u",
    "richy",
    "-w",
    "/home/richy/omarchy",
    "richy-peer-omarchy-lab",
]


def prepare(engine, node, owner, other):
    with engine.lock():
        engine.files.mkdir(parents=True)
        engine.cfg.update(device=uuid4().hex, enabled=True, owner=owner, node=node, only=[other])


def state(engine):
    rec = read(engine.local / "service.json", {})
    return (rec.get("status", "starting"), len(rec.get("peers", [])))


async def run_peer(tmp, side, other):
    owner, node = transport.verified(transport.status())
    e = Engine(tmp / "home", tmp / "local", side)
    prepare(e, node, owner, other)
    if side == "Windows":
        (e.files / "brief.txt").write_text("Green")
        (e.files / "private").write_text("hold this back")
        with e.lock():
            e.exclude("MCPFS/private")
            e.checkpoint(
                "red", dict(goal="Report", done="Green", next="Review", evidence="Synthetic"), ["brief.txt"]
            )
    job = asyncio.create_task(transport.serve(e))
    last = None
    step = 0
    when = 0
    verify = transport.inspect_identity

    def command(*args):
        with patch.object(cli.system, "engine", return_value=e), patch("builtins.print"):
            cli.main(list(args))

    def send(name):
        (e.files / name).write_text("synthetic")

    try:
        for tick in range(440):
            await asyncio.sleep(1)
            if job.done():
                await job
                raise RuntimeError("Service stopped")
            current = state(e)
            if current != last or tick % 30 == 0:
                print(side, tick, current, flush=True)
                last = current
            if side == "Linux":
                if step == 0 and (e.files / "brief.txt").exists():
                    with e.lock():
                        if not e.tasks() or e.tasks()[0]["status"] != "ready":
                            continue
                        assert e.packet("red")["details"]["next"] == "Review"
                    assert (e.files / "brief.txt").read_text() == "Green"
                    assert not (e.files / "private").exists()
                    print("PASS Linux received task and file, exclusion preserved", flush=True)
                    (e.files / "review.txt").write_text("Reviewed")
                    step = 1
                if step == 1 and (e.files / "paused.txt").exists():
                    send("resumed.txt")
                    print("PASS Linux received post-pause item", flush=True)
                    step = 2
                if step == 2 and (e.files / "unlinked.txt").exists():
                    send("rejoined.txt")
                    step = 3
                if step == 3 and (e.files / "held.txt").exists():
                    send("verified.txt")
                    step = 4
                if step == 4 and (e.files / "ack.txt").exists():
                    print("PASS Linux received final acknowledgement", flush=True)
                    return
            else:
                if step == 0 and (e.files / "review.txt").exists():
                    assert (e.files / "review.txt").read_text() == "Reviewed"
                    assert read(e.config)["last_exchange"][other]
                    print("PASS Windows received reply over Syncthing and Tailscale", flush=True)
                    command("pause")
                    step = 1
                elif step == 1 and current == ("Paused", 0):
                    send("paused.txt")
                    when = tick
                    step = 2
                elif step == 2 and tick - when > 12:
                    assert current == ("Paused", 0) and not (e.files / "resumed.txt").exists()
                    command("resume")
                    print("PASS pause, waiting for fresh verification", flush=True)
                    step = 3
                elif step == 3 and (e.files / "resumed.txt").exists():
                    command("unlink", other)
                    print("PASS verified resume and round trip", flush=True)
                    step = 4
                elif step == 4 and not current[1]:
                    assert read(e.config)["revoked"][other]["last_exchange"]
                    send("unlinked.txt")
                    step = 5
                    when = tick
                elif step == 5 and tick - when > 18:
                    assert not current[1] and not (e.files / "rejoined.txt").exists()
                    print("PASS local unlink blocked transfer, explicitly re-enrolling", flush=True)
                    command("reenroll", other)
                    step = 6
                elif step == 6 and (e.files / "rejoined.txt").exists():
                    print("PASS transfer after explicit re-enrollment", flush=True)
                    # Tailscale remains online. Withhold only this worker's
                    # control-plane evidence while its data session is open.
                    transport.inspect_identity = lambda: ("", transport.status())
                    step = 7
                elif step == 7 and current == ("Waiting for a fresh control response", 0):
                    send("held.txt")
                    step = 8
                    when = tick
                elif step == 8 and tick - when > 16:
                    assert not current[1] and not (e.files / "verified.txt").exists()
                    assert transport.verified(transport.status()) == (owner, node)
                    print("PASS active transfer gate closed without control evidence", flush=True)
                    transport.inspect_identity = verify
                    step = 9
                elif step == 9 and (e.files / "verified.txt").exists():
                    print("PASS restored verification and transferred saved edit", flush=True)
                    send("ack.txt")
                    step = 10
                    when = tick
                elif step == 10 and tick - when > 20:
                    return
        raise TimeoutError("No complete handoff before timeout")
    finally:
        transport.inspect_identity = verify
        with e.lock():
            e.cfg["enabled"] = False
        await asyncio.wait_for(job, 30)


def main():
    if sys.argv[1:2] == ["guest"]:
        with tempfile.TemporaryDirectory() as tmp:
            asyncio.run(run_peer(Path(tmp), "Linux", sys.argv[2]))
        return
    w = transport.status()
    t = json.loads(subprocess.check_output(DX + ["tailscale", "status", "--json"]))
    owner, node = transport.verified(w)
    owner2, lab = transport.verified(t)
    if owner != owner2 or t["Self"]["HostName"] != "richy-peer-lab":
        raise ValueError("Wrong temporary test device")
    print("Verified two eligible owners on the same account", flush=True)
    process = subprocess.Popen(DX + ["python", "-B", "tests/peer_tailnet.py", "guest", node])
    with tempfile.TemporaryDirectory(prefix="richy-test-tail-") as tmp:
        try:
            asyncio.run(run_peer(Path(tmp), "Windows", lab))
        finally:
            rc = process.wait(timeout=480)
    if rc:
        raise RuntimeError("Linux peer test failed")


if __name__ == "__main__":
    main()
