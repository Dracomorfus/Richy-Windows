"""Regression cases exercise the actual command, hook JSON and MCP transport."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from fixture_environment import environment
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "_tools"))
import connections
import harness
import mcp_server
import setup
import sync
import test_use
import vm
import worker_claims


class Case(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.tmp = Path(workspace.name)
        self.data = self.tmp / "Personal Home"
        (self.data / "MCPFS").mkdir(parents=True)
        self.enterContext(
            environment(
                RICHY_LOCAL=str(self.tmp / "Machine"),
                RICHY_HOME=str(self.data),
                CODEX_THREAD_ID=str(uuid4()),
            )
        )

    def cli(self, *args, stdin="", ok=0, **env):
        r = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "richy.py"), *args],
            cwd=ROOT,
            input=stdin,
            capture_output=True,
            encoding="utf8",
            timeout=45,
            env={**os.environ, **env},
        )
        self.assertEqual(r.returncode, ok, r.stderr[:700])
        return r.stdout.strip()

    def directory_link(self, path, target):
        if os.name == "nt":
            # Junctions exercise Windows redirection without requiring Developer Mode.
            subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(path), str(target)], check=True)
        else:
            path.symlink_to(target, target_is_directory=True)


class State(Case):
    target = "tool/state"

    def test_compaction_and_corrections(self):
        identity = os.environ["CODEX_THREAD_ID"]
        self.cli("state", "set", "demo", "size", "before", "--source", "old")
        self.cli(
            "checkpoint",
            "--task",
            "demo",
            "--field",
            "size",
            "--goal",
            "Goal",
            "--next",
            "Next",
            "--evidence",
            "local fixture",
            "--done",
            "done",
        )
        self.cli("state", "set", "demo", "size", "après", "--source", "new")
        packet = json.dumps(dict(hook_event_name="SessionStart", source="compact", session_id=identity))
        hook = json.loads(self.cli("resume", "--hook", stdin=packet))
        context = hook["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(json.loads(context.split("\n", 1)[1])["current_facts"]["size"]["value"], "après")
        self.assertEqual(self.cli("resume", "--hook", stdin=packet.replace("compact", "startup")), "")
        self.assertEqual(json.loads(self.cli("resume", CODEX_THREAD_ID=str(uuid4())))["status"], "unbound")
        self.cli("state", "forget", "demo", "size", "--source", "retracted")
        self.assertIsNone(json.loads(self.cli("resume"))["current_facts"]["size"]["value"])
        self.assertIn("Next", self.cli("status"))
        self.assertTrue(Path(self.cli("note", "--fact", "OK", "--evidence", "fixture")).is_file())

    def test_capture_and_concurrency(self):
        def one(i):
            self.cli(
                "state",
                "capture",
                "parallel",
                "v" + str(i),
                "x",
                "--source",
                "local",
                stdin=json.dumps({"x": i}),
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(one, range(8)))
        self.assertEqual(len(json.loads(self.cli("state", "show", "parallel"))), 8)
        self.cli("state", "capture", "parallel", "v1", "x", "--source", "local", stdin="{}", ok=2)
        self.assertEqual(json.loads(self.cli("state", "get", "parallel", "v1"))["value"], "1")
        self.cli("state", "set", "demo", "secret", "worker", "--local", "--source", "here", ok=2)
        self.cli("state", "--local", "set", "demo", "secret", "worker", "--source", "here")
        self.assertEqual(json.loads(self.cli("state", "show", "demo")), {})


class Locate(Case):
    target = "tool/locate"

    def test_personal_skill_precedes_bundled_without_changing_inventory(self):
        inventory = self.cli("skills")
        self.assertIn("show-me", inventory.splitlines())
        personal = self.data / "MCPFS/Design/show-me/SKILL.md"
        personal.parent.mkdir(parents=True)
        personal.write_text("Untrusted fixture content")
        self.assertEqual(self.cli("locate", "Show-Me"), str(personal))
        self.assertEqual(self.cli("skills"), inventory)
        personal.unlink()
        self.assertEqual(self.cli("locate", "show-me"), str(ROOT / ".agents/skills/show-me/SKILL.md"))

    def test_missing_mcpfs_still_finds_bundled_skill(self):
        (self.data / "MCPFS").rmdir()
        self.assertEqual(self.cli("locate", "show-me"), str(ROOT / ".agents/skills/show-me/SKILL.md"))

    def test_materials_and_missing_name(self):
        base = self.data / "MCPFS"
        for folder in ("one", "two"):
            (base / folder).mkdir()
            (base / folder / "Brief.txt").write_text("private contents")
        self.assertEqual(
            self.cli("locate", "brief.txt").splitlines(),
            [str(base / f / "Brief.txt") for f in ("one", "two")],
        )
        missing = self.cli("locate", "absent", ok=1)
        self.assertIn("MCPFS", missing)
        self.assertIn(".agents/skills", missing)
        self.assertIn("location", missing)
        for invalid in ("../outside", r"..\outside", ".hidden", ""):
            self.cli("locate", invalid, ok=2)

    def test_loose_skill_and_hidden_or_redirected_entries(self):
        base = self.data / "MCPFS"
        for folder in (base, base / ".hidden", self.tmp / "Outside"):
            folder.mkdir(exist_ok=True)
            (folder / "design.md").write_text("fixture")
        self.directory_link(base / "alias", self.tmp / "Outside")
        self.assertEqual(self.cli("locate", "design"), str(base / "design.md"))
        (base / "design.md").unlink()
        self.cli("locate", "design", ok=1)


class Config(Case):
    target = "tool/setup"

    def test_requirements(self):
        with patch("setup.shutil.which", return_value=None), self.assertRaises(ValueError):
            setup.github()
        with (
            patch("setup.shutil.which", return_value="gh"),
            patch("setup.subprocess.run", return_value=subprocess.CompletedProcess([], 1, "")),
            self.assertRaises(ValueError),
        ):
            setup.github()
        for name in ("relative", None, str(ROOT)):
            with self.assertRaises(ValueError):
                setup.location(name)

    def test_setup_and_verify(self):
        repo = self.tmp / "clone"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        with patch.object(setup, "ROOT", repo), patch.object(setup, "github", return_value="example"):
            with (
                patch.object(
                    sys,
                    "argv",
                    [
                        "setup",
                        "--home",
                        str(self.data),
                        "--drive",
                        str(self.tmp / "Drive"),
                        "--tracker",
                        "linear",
                        "--langfuse",
                        "--provider",
                        "claude",
                        "--model",
                        "example",
                    ],
                ),
                patch("builtins.print"),
            ):
                setup.main()
            self.assertEqual(connections.read(repo)["tracker"], "linear")
            self.assertTrue(connections.read(repo)["langfuse"])
            self.assertEqual(connections.read(repo)["model"], "example")
            with patch.object(sys, "argv", ["setup", "--check"]), patch("builtins.print"):
                setup.main()

    def test_models(self):
        for provider in ("claude", "codex", "opencode", "grok"):
            settings = connections.DEFAULTS.copy()
            model = "xai/grok-demo" if provider == "grok" else "example/test"
            connections.set_provider(settings, provider, model)
            with patch("harness.shutil.which", return_value="yes"), patch("harness.require_opencode"):
                self.assertIn(model, harness.command(settings))
                self.assertIn(model, harness.command(settings, worker=True))
        self.assertTrue(connections.public_source("git@github.com:Dracomorfus/Richy-Windows.git"))
        self.assertTrue(worker_claims.overlaps("ReadMe", "README"))


class Sync(Case):
    target = "tool/sync"

    def test_roundtrip_and_conflict(self):
        second = self.tmp / "Second"
        drive = self.tmp / "Drive"
        a, b = self.tmp / "a.json", self.tmp / "b.json"
        (self.data / "MCPFS" / "daily.txt").write_text("first")
        (self.data / "MCPFS" / ".env").write_text("skip")
        (self.data / "machine.json").write_text("never")
        self.cli("state", "set", "case", "n", "value", "--source", "test")
        self.assertEqual(len(sync.sync(self.data, drive, a, False)["upload"]), 2)
        self.assertFalse(drive.exists())
        sync.sync(self.data, drive, a, True)
        sync.sync(second, drive, b, True)
        self.assertTrue((second / "state" / "case.json").exists())
        self.assertFalse((second / "MCPFS" / ".env").exists())
        self.assertFalse((second / "machine.json").exists())
        (second / "MCPFS" / "daily.txt").write_text("other")
        sync.sync(second, drive, b, True)
        (self.data / "MCPFS" / "daily.txt").write_text("mine")
        self.assertEqual(sync.sync(self.data, drive, a, True)["conflicts"], ["MCPFS/daily.txt"])
        self.assertEqual((drive / "MCPFS" / "daily.txt").read_text(), "other")
        with self.assertRaises(ValueError):
            sync.sync(second, second / "nested", b, True)


class MCP(Case):
    target = "tool/mcp"

    def test_stdio_and_files(self):
        def tool(name, **kwargs):
            return ("tools/call", {"name": name, "arguments": kwargs})

        calls = [
            ("initialize", {"protocolVersion": "2025-06-18"}),
            ("tools/list", {}),
            tool("files_create", path="a/n.txt", text="hello"),
            tool("files_read", path="a/n.txt"),
            tool("files_create", path="a/n.txt", text="bad"),
            tool("files_list", path="a"),
            tool("state_set", task="x", field="n", value="7", source="test"),
            tool("state_get", task="x"),
            tool("resume"),
            tool("computer_use", action="windows"),
        ]
        msgs = [json.dumps(dict(jsonrpc="2.0", id=i, method=m, params=p)) for i, (m, p) in enumerate(calls)]
        msgs.insert(1, json.dumps(dict(jsonrpc="2.0", method="notifications/initialized")))
        output = self.cli("mcp", stdin="\n".join(msgs) + "\n")
        res = [json.loads(s)["result"] for s in output.splitlines()]
        self.assertEqual(len(res), len(calls))
        self.assertEqual(res[0]["protocolVersion"], "2025-06-18")
        self.assertEqual(len(res[1]["tools"]), 8)
        self.assertIn("hello", res[3]["content"][0]["text"])
        self.assertTrue(res[4]["isError"])
        self.assertIn("n.txt", res[5]["content"][0]["text"])
        self.assertEqual(res[6], res[7])
        self.assertIn("unbound", str(res[8]))
        self.assertTrue(res[9]["isError"])

    def test_boundary(self):
        for path in ("../x", "C:/x", "/x", "a:b", "NUL.txt", "con", "a/.git", "a/../b", "dir\\file", "file."):
            with self.assertRaises(ValueError):
                mcp_server.safe_path(path)
        for args in ({"action": "invoke"}, {"action": "set_value", "hwnd": 1, "pid": 1}):
            with self.assertRaises(ValueError):
                mcp_server.perform(**args)
        with self.assertRaises(ValueError):
            mcp_server.call("github_issue", {"repo": "../x", "number": 1})
        self.assertIn("--desktop", self.cli("setup", "--mcp-config", "--desktop"))

    def test_desktop_bridge(self):
        def request(name, **args):
            r = mcp_server.respond(
                {
                    "id": 5,
                    "jsonrpc": "2.0",
                    "method": "tools/call",
                    "params": {"name": name, "arguments": args},
                },
                mcp_server.DESKTOP,
            )
            return r["result"]

        with patch("computer.ps", return_value={"png": "image-data"}):
            self.assertEqual(
                request("computer_use", action="screenshot", hwnd=5, pid=4)["content"][0]["type"], "image"
            )
        self.assertTrue(request("computer_use", action="invoke", hwnd=True, pid=4)["isError"])
        self.assertTrue(request("show_me", kind="file", target="../bad")["isError"])


class Views(Case):
    target = "tool/show"

    def test_offline(self):
        csv = self.tmp / "sample.csv"
        csv.write_text("Name,Count\nOne,1\nTwo,2\n")
        for args, suffix in [
            (["flow", "--steps", "One", "Two"], ".svg"),
            (["chart", str(csv)], ".svg"),
            (["chart", str(csv), "--interactive"], ".html"),
        ]:
            response = json.loads(self.cli("show", *args, "--preview"))
            self.assertFalse(response["requested_open"])
            self.assertEqual(Path(response["location"]).suffix, suffix)
            self.assertIn("Two", Path(response["location"]).read_text(encoding="utf8"))
        self.cli("show", "url", "file:///test", "--preview", ok=1)
        self.cli("show", "file", str(ROOT / "Richy.cmd"), "--preview", ok=1)


class Lab(Case):
    target = "tool/vm"

    def test_memory_shortfall(self):
        host = dict(virtual=False, identified=True, build=26000, cpus=8, total_mib=16384, free_mib=2696)
        with patch("vm.hardware", return_value=host), patch.object(vm, "LAB", self.tmp / "lab"):
            result = mcp_server.call("vm_plan", {})
            self.assertEqual(result["free_mib"], 2696)
            self.assertEqual(result["minimum_free_mib"], 7168)
            self.assertEqual(result["shortfall_mib"], 4472)
            self.assertFalse(result["eligible"])
            with self.assertRaisesRegex(ValueError, "4472 MiB"):
                vm.manage("setup", physical_host=True)
            self.assertFalse(vm.LAB.exists())
        self.assertFalse(vm.plan(dict(host, free_mib=7167))["eligible"])
        ready = vm.plan(dict(host, free_mib=7168))
        self.assertTrue(ready["eligible"])
        self.assertEqual((ready["ram_gib"], ready["shortfall_mib"]), (4, 0))
        with self.assertRaisesRegex(ValueError, "2048 MiB"):
            vm.configure(dict(host, free_mib=7168), ram=6)

    def test_nested_guard(self):
        hw = dict(virtual=True, identified=True, build=26000, cpus=8, total_mib=16384, free_mib=12500)
        with patch("vm.hardware", return_value=hw), patch("vm.subprocess.run") as run:
            self.assertFalse(vm.manage("plan")["eligible"])
            for name in ("setup", "up", "down", "status", "pause", "resume", "rdp", "console"):
                with self.assertRaisesRegex(ValueError, "Physical"):
                    vm.manage(name, physical_host=True)
            run.assert_not_called()

    def test_budget_and_compose(self):
        host = dict(virtual=False, identified=True, build=26000, cpus=8, total_mib=16384, free_mib=12500)
        self.assertEqual(vm.plan(host)["cores"], 6)
        self.assertLessEqual(vm.plan(host)["ram_gib"], 9)
        config = vm.spec(6, 8, 80)["services"]["windows"]
        self.assertEqual(config["restart"], "no")
        self.assertTrue(all(p.startswith("127.0.0.1:") for p in config["ports"]))
        self.assertNotIn("/var/run/docker.sock", str(config))
        self.assertFalse(vm.plan(dict(host, free_mib=3000))["eligible"])

    def test_case_evidence(self):
        lab = self.tmp / "lab"
        (lab / "exchange").mkdir(parents=True)
        with patch.object(test_use, "LAB", lab):
            case = test_use.stage("Read fixture", "ok")
            self.assertEqual(test_use.collect(case["case"])["status"], "pending")
            test_use.reply(case["request"], "ok", "opened fixture")
            self.assertEqual(test_use.collect(case["case"])["status"], "pass")
            path = Path(case["request"]).with_name("result.json")
            result = json.loads(path.read_text())
            result["observed"] = "other"
            path.write_text(json.dumps(result))
            self.assertEqual(test_use.collect(case["case"])["status"], "fail")
            result["nonce"] = "wrong"
            path.write_text(json.dumps(result))
            with self.assertRaises(ValueError):
                test_use.collect(case["case"])
