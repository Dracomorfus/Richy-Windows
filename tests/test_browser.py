"""Local browser fixtures. Never contact a service or reuse a desktop profile."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from unittest.mock import patch
from test_workflow import Case, ROOT
import browser
import mcp_server
import show_me


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        if self.path == "/private":
            self.send_header("Content-Type", "text/html")
            body = '<input type="password">'
        elif self.path.startswith("/api/"):
            self.send_header("Content-Type", "application/json")
            body = json.dumps(self.server.result)
        else:
            self.send_header("Content-Type", "text/html")
            body = """<button onclick="load()">Load</button><output>waiting</output>
                <script>async function load(){
                await fetch('/api/ignored?token=fixture');
                const reply=await fetch('/api/products');
                document.querySelector('output').textContent=(await reply.json()).item
                }</script>"""
        self.end_headers()
        self.wfile.write(body.encode())


class Browser(Case):
    target = "tool/browser"

    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.result = {"item": "synthetic fixture"}
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = "http://127.0.0.1:" + str(self.server.server_port)

    def test_documented_read_without_heading(self):
        # Exercise the public example's options on a heading-free local page.
        prefix = r".\Richy.cmd browser read https://example.org/"
        examples = set()
        for doc in ("README.md", ".agents/skills/background-browser/SKILL.md"):
            lines = (ROOT / doc).read_text(encoding="utf8").splitlines()
            options = [s.strip()[len(prefix):].split() for s in lines if s.strip().startswith(prefix)]
            self.assertEqual(len(options), 1, doc)
            examples.add(tuple(options[0]))
        for args in sorted(examples):
            with self.subTest(options=args):
                result = json.loads(self.cli("browser", "read", self.url, *args, "--preview"))
                self.assertIn("waiting", result["text"])

    def test_read_timeout_identifies_selector(self):
        from playwright.sync_api import Locator, TimeoutError

        with patch.object(Locator, "inner_text", side_effect=TimeoutError("fixture")):
            with self.assertRaisesRegex(ValueError, "--select"):
                browser.execute("read", self.url, select="h1", preview=True)

    def test_learn_replay_and_drift(self):
        result = json.loads(
            self.cli(
                "browser",
                "learn",
                self.url,
                "--click",
                "Load",
                "--expect",
                "synthetic fixture",
                "--name",
                "products",
            )
        )
        self.assertTrue(result["learned"])
        self.assertEqual(result["schema"], {"item": "str"})
        self.assertNotIn("fixture", browser.recipe("products").read_text())
        self.assertEqual(browser.execute("run", "products")["data"], self.server.result)
        self.server.result = {"changed": True}
        with self.assertRaisesRegex(ValueError, "structure changed"):
            browser.execute("run", "products")
        self.assertTrue(browser.execute("forget", "products"))
        self.assertFalse(browser.execute("list")["recipes"])

    def test_background_read_and_login_handoff(self):
        with patch.object(show_me, "launch") as launch:
            self.assertEqual(
                browser.execute("read", self.url, click="Load", select="output", expect="synthetic fixture")[
                    "text"
                ],
                "synthetic fixture",
            )
            launch.assert_not_called()
            url = self.url + "/private"
            self.assertTrue(browser.execute("read", url)["login_required"])
            launch.assert_called_once_with("url", url)

    def test_reject_unsafe_recipes(self):
        from urllib.parse import urlsplit

        for value in (
            "https://other.org/list",
            "https://sample.org/api?token=x",
            "https://sample.org/secret",
            "https://sample.org/api/123",
        ):
            self.assertFalse(browser.candidate(value, urlsplit("https://sample.org")))
        with self.assertRaises(ValueError):
            browser.schema({"session_id": "omit"})
        with self.assertRaises(ValueError):
            browser.recipe("../other")
        self.assertNotIn("browser", [t["name"] for t in mcp_server.TOOLS])
        self.assertIn("browser", [t["name"] for t in mcp_server.DESKTOP])


class Present(Case):
    target = "tool/show"

    def test_direct_mcp_open_and_latest(self):
        with patch.object(show_me, "launch") as launch:
            url = "https://example.org/login"
            mcp_server.call("show_me", {"target": url})
            launch.assert_called_once_with("url", url)
            mcp_server.call("files_create", dict(path="demo/index.html", text="<p>demo</p>"))
            page = self.data / "MCPFS/demo/index.html"
            self.assertEqual(mcp_server.call("show_me", {})["location"], str(page))
            launch.assert_called_with("file", str(page))
            self.assertEqual(
                mcp_server.call("show_me", dict(kind="find", target="index.html"))["location"], str(page)
            )
            launch.assert_called_with("reveal", str(page))
            with self.assertRaises(ValueError):
                mcp_server.call("show_me", {"target": "../demo.html"})
            with self.assertRaises(ValueError):
                show_me.show(target="https://name:pass@example.org/")
            (self.data / "MCPFS/index.html").touch()
            with self.assertRaisesRegex(ValueError, "Multiple"):
                show_me.show("find", "index.html")

    def test_markdown_timeline_and_chart(self):
        path = self.data / "MCPFS/note.md"
        path.write_text("# Title\n\n<script>alert(1)</script>")
        output = Path(json.loads(self.cli("show", str(path), "--preview"))["location"]).read_text(
            encoding="utf8"
        )
        self.assertIn("<h1>Title</h1>", output)
        self.assertNotIn("<script>alert", output)
        timeline = show_me.show("timeline", steps=["<first>", "second"], preview=True)
        self.assertIn("&lt;first&gt;", Path(timeline["location"]).read_text(encoding="utf8"))
        csv = path.with_suffix(".csv")
        csv.write_text("month,count\nJan,3\nFeb,4\n")
        for style in ("line", "share"):
            self.assertTrue(Path(show_me.show("chart", csv, style=style, preview=True)["location"]).is_file())

    def test_video_frame(self):
        video = self.data / "clip.mp4"
        if shutil.which("ffmpeg"):
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=blue:s=64x64:d=1",
                    "-c:v",
                    "mpeg4",
                    str(video),
                ],
                check=True,
                timeout=20,
            )
            path = show_me.frame(video, "0.2")
            self.assertTrue(path.read_bytes().startswith(b"\x89PNG"))
        else:
            video.touch()
            with patch.object(show_me.subprocess, "run", side_effect=FileNotFoundError) as ffmpeg:
                with self.assertRaises(FileNotFoundError):
                    show_me.frame(video, "0.2")
                self.assertIn("-protocol_whitelist", ffmpeg.call_args.args[0])
        with self.assertRaises(ValueError):
            show_me.frame(video, "-i")
