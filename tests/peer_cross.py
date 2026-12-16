"""Optional CLI interoperability test. Use staged synthetic events via Docker's stdio.
No network pairing or real user data. Requires a prepared local Omarchy container.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "_tools"))
from peer import platform
from peer.engine import atomic, wire

DOCKER = [
    "docker",
    "--context",
    "desktop-linux",
    "exec",
    "-i",
    "-u",
    "richy",
    "-w",
    "/home/richy/omarchy",
    "richy-peer-omarchy-lab",
]


def run(args, stdin=None):
    return subprocess.run(
        args, input=stdin, text=True, capture_output=True, check=True, timeout=35, encoding="utf8"
    ).stdout


def main(folder):
    os.environ.update(
        RICHY_HOME=str(folder / "win"),
        RICHY_LOCAL=str(folder / "local"),
        PYTHONDONTWRITEBYTECODE="1",
        CODEX_THREAD_ID=str(uuid4()),
    )
    e = platform.engine()
    e.files.mkdir(parents=True)
    with e.lock():
        e.cfg.update(enabled=True, device=uuid4().hex)
    (e.files / "brief.txt").write_text("Green", encoding="utf8")
    cmd = platform.cli()
    run(cmd + ["state", "set", "red", "theme", "green", "--source", "synthetic"])
    run(
        cmd
        + [
            "checkpoint",
            "--task",
            "red",
            "--goal",
            "Report",
            "--done",
            "changed",
            "--next",
            "Review the revised brief",
            "--evidence",
            "synthetic",
            "--file",
            "brief.txt",
        ]
    )
    data = {f.name: json.loads(f.read_bytes()) for f in (e.local / "send/Shared").glob("*.json")}
    linux = r"""
import json,sys,os,tempfile,shutil,subprocess
from pathlib import Path
from uuid import uuid4
with tempfile.TemporaryDirectory(prefix="omarchy-cross-") as tmp:
    p=Path(tmp)
    (p/"_tools").mkdir()
    shutil.copy2("richy",p/"richy")
    shutil.copy2("_tools/task_state.py",p/"_tools")
    shutil.copytree("_tools/peer",p/"_tools/peer")
    os.chdir(p)
    os.environ.update(CODEX_THREAD_ID=str(uuid4()),PYTHONDONTWRITEBYTECODE="1")
    def call(*args):
        return subprocess.run(["./richy",*args],check=True,capture_output=True,text=True).stdout
    base=p/".richy-runtime/peer"
    incoming=base/"receive/test"
    incoming.mkdir(parents=True)
    def wire(o):
        return json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(",",":"))
    (base/"settings.json").write_text(wire(dict(device=uuid4().hex,enabled=True,exclude=[],revoked={})))
    for name,event in json.load(sys.stdin).items():
        assert Path(name).name==name
        (incoming/name).write_text(wire(event))
    call("peer","scan")
    assert json.loads(call("resume"))["status"]=="unbound"
    result=json.loads(call("peer","continue","red"))
    assert result["details"]["next"]=="Review the revised brief"
    assert result["current_facts"]["theme"]["value"]=="green"
    assert (p/"MCPFS/brief.txt").read_text()=="Green"
    assert json.loads(call("resume"))["task"]=="red"
    call("state","forget","red","theme","--source","synthetic withdrawn")
    (p/"MCPFS/brief.txt").write_text("Reviewed")
    call("checkpoint","--task","red","--goal","Report","--done","reviewed",
         "--next","Archive","--evidence","synthetic","--file","brief.txt")
    print(wire({f.name:json.loads(f.read_text()) for f in (base/"send/Shared").glob("*.json")}))
"""
    import hashlib

    for name, event in json.loads(run(DOCKER + ["python", "-B", "-c", linux], json.dumps(data))).items():
        assert name == hashlib.sha256(wire(event)).hexdigest() + ".json"
        atomic(e.local / "receive/linux" / name, wire(event))
    run(cmd + ["peer", "scan"])
    os.environ["CODEX_THREAD_ID"] = str(uuid4())
    back = json.loads(run(cmd + ["peer", "continue", "red"]))
    assert back["details"]["next"] == "Archive" and "theme" not in back["current_facts"]
    assert (e.files / "brief.txt").read_text() == "Reviewed"
    assert json.loads(run(cmd + ["resume"]))["task"] == "red"
    print(
        "PASS Windows -> Omarchy -> Windows, fresh chat binding, handoff, withdrawal, edited file (Docker stdio)"
    )


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory(prefix="win-peer-cross-") as tmp:
            main(Path(tmp))
    except subprocess.CalledProcessError as err:
        print(err.stderr[-1200:], file=sys.stderr)
        sys.exit(1)
