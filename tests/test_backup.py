"""Only synthetic files and in-memory stores are used here."""

import json
import os
from fixture_environment import environment
from unittest.mock import patch, Mock
from test_workflow import Case
import backup
import vaults


class Store:
    identity = "workspace:example"

    def __init__(self):
        self.data = {}

    def entries(self):
        return self.data

    def download(self, name):
        return self.data[name]

    def upload(self, name, data):
        self.data[name] = data


class Backups(Case):
    target = "tool/backup"

    def setUp(self):
        super().setUp()
        self.password = b"synthetic-fixture"
        self.store = Store()
        self.path = self.data / "MCPFS/example.txt"
        self.path.write_text("sample content")
        self.enterContext(
            patch.object(
                backup.connections,
                "read",
                return_value={"provider": "claude", "tracker": "none", "langfuse": False},
            )
        )

    def test_disabled_by_default(self):
        self.assertEqual(
            json.loads(self.cli("backup", "status")), dict(github=False, workspace=False, auto=False)
        )
        self.store.identity = "github:fixture"
        with self.assertRaises(ValueError):
            backup.exchange(self.store, self.password, True)

    def test_private_repo_only(self):
        meta = dict(
            full_name="sample/richy-backup-test",
            description=vaults.MARKER,
            id=1,
            private=True,
            default_branch="main",
        )
        with (
            patch.object(vaults, "github", return_value="sample"),
            patch.object(vaults, "api", return_value=meta) as api,
        ):
            with self.assertRaises(ValueError):
                vaults.Github("Richy-Windows", True)
            api.assert_not_called()
            vaults.Github("richy-backup-test", True)
            self.assertTrue(api.call_args_list[0].args[1]["private"])
            for changed in (
                dict(private=False),
                dict(description="Other purpose"),
                dict(fork=True),
                dict(full_name="other/richy-backup-test"),
            ):
                api.return_value = {**meta, **changed}
                with self.assertRaises(ValueError):
                    vaults.Github("richy-backup-test")

    def test_verified_restore_to_new_folder(self):
        for extra in (".env", "example.pem", "credentials.json", "example.tmp"):
            (self.path.parent / extra).write_text("omit")
        name = backup.publish(
            self.store, self.password, backup.capture(self.data), {"provider": "claude", "token": "omit"}, []
        )
        raw = self.store.data[name]
        self.assertNotIn(b"sample content", raw)
        self.assertNotIn(b"example.txt", raw)
        destination = self.tmp / "restored"
        with self.assertRaises(ValueError):
            backup.restore(self.store, b"wrong", name, destination)
        self.assertFalse(destination.exists())
        info = backup.restore(self.store, self.password, name, destination)
        self.assertEqual(info["preferences"], {"provider": "claude"})
        self.assertEqual(info["files"], 1)
        self.assertEqual((destination / "MCPFS/example.txt").read_text(), "sample content")
        for path in (destination, self.data / "nested"):
            with self.assertRaises(ValueError):
                backup.restore(self.store, self.password, name, path)
        self.store.data[name] = raw[:-1] + bytes([raw[-1] ^ 1])
        with self.assertRaises(ValueError):
            backup.read(self.store, self.password, name)

    def test_unsafe_paths(self):
        for path in (
            "MCPFS/../escape",
            "MCPFS/CON.txt",
            "MCPFS/file:stream",
            "state/a\\b",
            "memory/other",
            "../other",
        ):
            with self.assertRaises(ValueError):
                backup.extract({path: ""}, self.tmp / "bad")
            self.assertFalse((self.tmp / "bad").exists())

    def test_two_machines_and_conflicts(self):
        def sync(apply=True):
            return backup.exchange(self.store, self.password, apply)

        self.assertFalse(sync(False)["applied"])
        self.assertFalse(self.store.data)
        self.assertTrue(sync()["snapshot"])
        other = self.tmp / "second"
        with environment(RICHY_HOME=str(other)):
            self.assertEqual(sync()["download"], ["MCPFS/example.txt"])
            (other / "MCPFS/example.txt").write_text("new")
            self.assertTrue(sync()["snapshot"])
        self.assertTrue(sync()["download"])
        self.assertEqual(self.path.read_text(), "new")
        self.path.write_text("left")
        with environment(RICHY_HOME=str(other)):
            (other / "MCPFS/example.txt").write_text("right")
            sync()
        self.assertEqual(sync()["conflicts"], ["MCPFS/example.txt"])
        self.assertEqual(self.path.read_text(), "left")
        self.store.data.clear()
        with self.assertRaises(ValueError):
            sync()

    def test_bound_workspace_only(self):
        response = Mock()
        session = Mock()
        session.get.return_value = response
        import sys

        modules = {
            "google.oauth2.credentials": Mock(),
            "google.auth.transport.requests": Mock(AuthorizedSession=Mock(return_value=session)),
        }
        with patch.dict(sys.modules, modules):
            for claims in (
                {"sub": "abc"},
                {"sub": "abc", "hd": "wrong.org"},
                {"sub": "other", "hd": "example.org"},
            ):
                response.json.return_value = claims
                with self.assertRaises(ValueError):
                    vaults.Drive.open(dict(credentials={}, domain="example.org", subject="abc"))
            response.json.return_value = dict(sub="abc", hd="example.org")
            self.assertEqual(
                vaults.Drive.open(dict(credentials={}, domain="example.org", subject="abc")).identity,
                "workspace:abc",
            )

    def test_workspace_auto_is_bound_and_revocable(self):
        from argparse import Namespace

        def protect(path, raw):
            if raw is None:
                return path.read_bytes()
            path.write_bytes(raw)

        def run(action, **values):
            return backup.main(Namespace(action=action, store="workspace", **values))

        with (
            patch.object(backup, "protect", side_effect=protect),
            patch.object(backup, "authorize", return_value={}),
            patch.object(backup.Drive, "open", return_value=self.store),
            patch.object(backup, "passphrase", return_value=self.password),
        ):
            run("connect", client="example", domain="example.org")
            self.assertFalse(run("status")["auto"])
            self.assertTrue(run("auto", mode="on")["automatic"])
            self.assertFalse(self.store.data)
            self.assertTrue(run("sync", apply=True, background=True)["applied"])
            self.store.identity = "workspace:other"
            with self.assertRaisesRegex(ValueError, "binding changed"):
                run("sync", apply=True, background=True)
            self.assertFalse(run("auto", mode="off")["automatic"])
            self.assertFalse(run("disconnect")["remote_deleted"])
            self.assertEqual(len(self.store.data), 1)

    def test_launch_and_exit_only_when_enabled(self):
        import harness

        with (
            patch.object(harness.subprocess, "run", return_value=Mock(returncode=0)) as run,
            patch.object(harness.subprocess, "call", return_value=0),
        ):
            harness.run_session(["example"], {})
            run.assert_not_called()
            flag = backup.local() / "vaults/auto.dpapi"
            flag.parent.mkdir(parents=True)
            flag.touch()
            harness.run_session(["example"], {})
            self.assertEqual(run.call_count, 2)
            for call in run.call_args_list:
                self.assertEqual(call.args[0][-3:], ["sync", "--apply", "--background"])

    def test_github_save_list_activate(self):
        from argparse import Namespace

        self.store.identity = "github:1"

        def run(action, **values):
            return backup.main(Namespace(action=action, store="github", **values))

        backup.save(backup.local() / "machine.json", dict(home=str(self.data), github="fixture"))
        with (
            patch.object(backup, "Github", return_value=self.store),
            patch.object(backup, "passphrase", return_value=self.password),
            patch.object(backup.connections, "save") as prefs,
        ):
            run("connect", repo="richy-backup-test", create=True)
            result = run("save")
            self.assertTrue(result["verified"])
            self.assertEqual(run("list")["snapshots"], [result["snapshot"]])
            into = self.tmp / "restored"
            os.environ.pop("RICHY_HOME")
            self.assertTrue(run("restore", name=result["snapshot"], into=str(into), activate=True)["active"])
            self.assertEqual(backup.home(), into.resolve())
            self.assertEqual(self.path.read_text(), "sample content")
            prefs.assert_called_once()
            run("disconnect")
            self.assertFalse(run("status")["github"])

    def test_guided_backup_requires_opt_in(self):
        import sys, setup

        self.enterContext(patch.object(sys, "argv", ["setup", "--guide", "--home", str(self.data)]))
        self.enterContext(patch.object(sys.stdin, "isatty", return_value=True))
        self.enterContext(patch.object(setup, "github", return_value="fixture"))
        self.enterContext(patch.object(setup, "locate", return_value="fixture"))
        self.enterContext(patch.object(backup.connections, "save"))
        self.enterContext(patch("builtins.print"))
        with patch.object(setup.subprocess, "run") as cmd:
            with patch("builtins.input", side_effect=["", "", "", "", ""]) as prompts:
                setup.main()
            self.assertIn("Richy's name", prompts.call_args_list[0].args[0])
            self.assertEqual(setup.config()["name"], "Richy")
            cmd.assert_not_called()
            with patch("builtins.input", side_effect=["", "", "", "github", "", "richy-backup-fixture", "y"]):
                setup.main()
            cmd.assert_called_once()
            self.assertEqual(
                cmd.call_args.args[0][-6:],
                ["backup", "connect", "github", "--repo", "richy-backup-fixture", "--create"],
            )

    def test_encrypted_drive_transport(self):
        session = Mock()
        adapter = vaults.Drive(session, "example")
        name = "20260405T071000Z-0123456789abcdef.richy"
        data = backup.seal({"files": backup.capture(self.data)}, self.password)
        session.post.return_value.json.return_value = {"name": name}
        adapter.upload(name, data)
        kwargs = session.post.call_args.kwargs
        self.assertIn(data, kwargs["data"])
        self.assertNotIn(b"sample content", kwargs["data"])
        self.assertEqual(kwargs["params"], {"uploadType": "multipart"})
        listing = Mock()
        listing.json.return_value = {"files": [{"name": name, "id": "sample-id"}]}
        session.get.side_effect = [listing, Mock(content=data)]
        self.assertEqual(adapter.download(name), data)
        self.assertEqual(session.get.call_args.args[0], vaults.DRIVE + "/sample-id")
