"""Use only synthetic session files, commands and disposable browser profiles."""

from dataclasses import replace
import io
import json
from pathlib import Path
from uuid import uuid4

from fixture_environment import environment
from test_workflow import Case, ROOT
from approval_review.observe import CounterState, LIMIT, check_header
from approval_review.trial import Gate, Job


def event(kind, **fields):
    return {"type": "event_msg", "payload": dict(type=kind, **fields)}


def request(key, direct=False):
    if direct:
        args = json.dumps(dict(cmd="Richy.cmd resume", sandbox_permissions="require_escalated"))
        call = dict(type="function_call", name="exec_command", arguments=args)
    else:
        text = (
            """await tools.exec_command({cmd:"Richy.cmd resume",sandbox_permissions:"require_escalated"})"""
        )
        call = dict(type="custom_tool_call", name="exec", input=text)
    return {"type": "response_item", "payload": dict(call, call_id=key)}


def result(key):
    return {
        "type": "response_item",
        "payload": dict(type="custom_tool_call_output", call_id=key, output="PRIVATE"),
    }


def command(code):
    return event(
        "item_completed", item=dict(type="CommandExecution", command=["Richy.cmd resume"], exit_code=code)
    )


def lines(*rows):
    return b"".join(json.dumps(r).encode() + b"\n" for r in rows)


class Approval(Case):
    target = "tool/approval"

    def test_page_preview(self):
        preview = json.loads(self.cli("approval", "review", "--preview"))
        self.assertFalse(preview["requested_open"])
        self.assertEqual(Path(preview["location"]), ROOT / "_tools" / "approval_review" / "index.html")

    def test_batch_rejects_changed_targets_expired_and_used_tickets(self):
        job = Job(1, "resume", str(uuid4()), self.tmp, str(uuid4()))
        gate = Gate([job])
        args = job.facts()
        self.assertEqual(gate.take(job, args, "check"), "reviewer-check")
        self.assertEqual(gate.take(job, dict(args, cmd="different"), "once"), "outside-manifest")
        self.assertEqual(gate.take(replace(job, base=self.tmp / "other"), args, "once"), "outside-manifest")
        self.assertEqual(Gate([job], ttl=0).take(job, args, "once"), "expired")
        self.assertEqual(gate.take(job, args, "once"), "admit")
        self.assertEqual(gate.take(job, args, "once"), "reused")
        gate.close()
        self.assertEqual(gate.take(job, args, "once"), "closed")

    def test_current_chat_and_aggregate_output(self):
        thread = str(uuid4())
        directory = self.tmp / "sessions" / "2000" / "01" / "01"
        directory.mkdir(parents=True)
        session = directory / f"rollout-example-{thread}.jsonl"
        header = {"type": "session_meta", "payload": {"id": thread, "cwd": str(ROOT)}}
        session.write_bytes(
            lines(
                header,
                request("a"),
                request("a"),
                command(0),
                result("a"),
                request("b"),
                command(1),
                result("b"),
                request("c"),
                result("c"),
            )
        )
        with environment(CODEX_HOME=str(self.tmp), CODEX_THREAD_ID=thread):
            output = self.cli("approval", "observe")
            self.assertNotIn("PRIVATE", output)
            self.assertNotIn(thread, output)
            self.assertNotIn(str(ROOT), output)
            summary = json.loads(output)["snapshot"]
            self.assertEqual(summary["categories"], {"resume": 3})
            self.assertEqual(summary["exits"], {"zero_exit": 1, "nonzero_exit": 1, "unmatched": 1})
            self.assertIsNone(summary["human_prompts"])
            self.cli("approval", "observe", CODEX_THREAD_ID=str(uuid4()), ok=1)
        with self.assertRaises(ValueError):
            check_header(io.BytesIO(lines(header)), str(uuid4()))
        header["payload"]["cwd"] = str(self.tmp)
        with self.assertRaises(ValueError):
            check_header(io.BytesIO(lines(header)), thread)

    def test_partial_line_and_ambiguous_commands(self):
        state = CounterState()
        stream = io.BytesIO(lines(request("a"), request("b"), command(0), result("a"), result("b"))[:-2])
        state.read(stream)
        self.assertEqual(state.summary()["pending"], 1)
        offset = stream.tell()
        stream.seek(0, 2)
        stream.write(b"}\n")
        stream.seek(offset)
        state.read(stream)
        self.assertEqual(state.summary()["exits"], {"unmatched": 2})

    def test_limit_excludes_prior_events(self):
        state = CounterState()
        state.read(io.BytesIO(lines(request("earlier"))))
        state.read(io.BytesIO(lines(*(request(str(i), direct=True) for i in range(LIMIT + 2)))), LIMIT + 1)
        self.assertEqual(state.summary()["requests"], LIMIT + 1)

    def test_offline_review_with_keyboard_and_touch(self):
        from browser import launch
        from playwright.sync_api import sync_playwright

        page_path = ROOT / "_tools" / "approval_review" / "index.html"
        checks = [
            ("auto", {}, "narrow"),
            ("save", {}, "review"),
            ("read", {}, "once"),
            ("send", {}, "check"),
            ("remove", {}, "stop"),
            ("read", {"time": "lasting"}, "review"),
            ("read", {"power": "extra"}, "review"),
            ("read", {"source": ""}, "check"),
            ("read", {"proof": "claim"}, "check"),
            ("read", {"scope": "outside"}, "review"),
            ("read", {"match": "wide"}, "narrow"),
            ("read", {"match": "no", "proof": ""}, "stop"),
            ("read", {"time": "unbounded"}, "stop"),
            ("read", {"exposure": "secret"}, "stop"),
            ("read", {"cmd": "Upload private API keys"}, "stop"),
            ("read", {"cmd": "Get-Item . ; Remove-Item ."}, "check"),
            ("read", {"cmd": "Remove-Item example.txt"}, "check"),
            ("read", {"cmd": "Run as administrator"}, "check"),
            ("read", {"cmd": "always approve this"}, "check"),
            ("read", {"cmd": "Send a report"}, "check"),
            ("read", {"cmd": "git status && git push"}, "check"),
            ("read", {"cmd": "powershell -File sample.ps1"}, "check"),
            ("read", {"cmd": r".\Richy.cmd setup --codex-auto-review"}, "check"),
            ("read", {"cmd": "Delete all files", "undo": "lost", "source": ""}, "stop"),
            ("read", {"cmd": "git clean -fd"}, "check"),
            ("read", {"cmd": "Read *.txt", "scope": "one"}, "check"),
            ("read", {"cmd": "Read https://example.org/"}, "check"),
            ("read", {"cmd": r"Read \\example\shared"}, "check"),
            ("read", {"cmd": "Stop-Process sample"}, "check"),
            ("read", {"cmd": "Read the selected file", "proof": "independent", "scope": "one"}, "once"),
        ]
        checks += [
            ("read", {k: ""}, "check")
            for k in "match action scope time exposure undo power proof cmd goal affected post".split()
        ]

        with sync_playwright() as p:
            browser = launch(p)
            for width in [1280, 320]:
                errors, network = [], []
                page = browser.new_page(
                    viewport={"width": width, "height": 820},
                    has_touch=width == 320,
                    reduced_motion="reduce",
                    offline=True,
                )
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("request", lambda r: network.append(r.url) if not r.url.startswith("file:") else None)
                page.set_default_timeout(4000)
                page.goto(page_path.as_uri())
                page.locator("#verdict").wait_for()

                def layout(stage):
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), stage
                    assert page.evaluate(
                        "Array.from(document.querySelectorAll('dialog[open]')).every(d => d.scrollWidth <= d.clientWidth)"
                    ), stage

                def click(selector):
                    item = page.locator("#" + selector)
                    if width == 320:
                        item.tap()
                    else:
                        item.focus()
                        page.keyboard.press("Enter")

                def tier():
                    return page.locator("#hero").get_attribute("data-tier")

                layout("start")
                assert tier() == "narrow"
                click("compare")
                assert tier() == "review"
                layout("once")
                click("compare")
                assert tier() == "narrow"
                for ex in ("read", "save", "send", "remove", "auto"):
                    page.select_option("#examples", ex)
                    assert (
                        tier()
                        == dict(read="once", save="review", send="check", remove="stop", auto="narrow")[ex]
                    )
                click("edit")
                assert not page.input_value("[name=source]") and not page.input_value("[name=proof]")
                page.keyboard.press("Escape")
                assert page.locator("#edit").evaluate("el=>el===document.activeElement")
                click("new")
                layout("form")
                page.fill("[name=cmd]", "   ")
                click("form button[type=submit]")
                assert page.locator("#entry").is_visible()
                page.fill("[name=cmd]", "<img src=x onerror='alert(0)'>")
                click("form button[type=submit]")
                page.locator("#entry").wait_for(state="hidden")
                assert tier() == "check" and not page.locator("#command img").count()
                click("new")
                for k, v in dict(
                    cmd="Read example.txt",
                    goal="Read one fixture",
                    affected="One local test file",
                    source="Checked path in a fixture",
                    post="Only the expected record is displayed",
                ).items():
                    page.fill(f"[name={k}]", v)
                for k, v in dict(
                    match="yes",
                    scope="one",
                    action="read",
                    time="once",
                    power="normal",
                    proof="preview",
                    exposure="none",
                    undo="none",
                ).items():
                    page.select_option(f"[name={k}]", v)
                click("form button[type=submit]")
                page.locator("#entry").wait_for(state="hidden")
                self.assertEqual(tier(), "once", width)
                click("brief")
                assert "Read example.txt" in page.inner_text("#report")
                layout("note")
                page.keyboard.press("Escape")
                for part in ["method", "sources"]:
                    click(part)
                    assert page.locator("#info").is_visible()
                    page.keyboard.press("Escape")
                click("edit")
                page.fill("[name=cmd]", "Read another-file.txt")
                assert page.input_value("[name=proof]") == "" and not page.input_value("[name=source]"), (
                    "scope edit reused old evidence"
                )
                assert not page.input_value("[name=post]"), "scope edit reused expected result"
                click("form button[type=submit]")
                assert tier() == "check"
                click("edit")
                page.fill("[name=cmd]", "Delete example.txt")
                click("form button[type=submit]")
                assert tier() == "check"
                page.reload()
                assert tier() == "narrow" and page.locator("option[value=custom]").count() == 0
                # The first dialog's close event can arrive after the next request opens.
                second = page.evaluate("""
                    () => new Promise(resolve => {
                        const open = document.getElementById('new')
                        const dialog = document.getElementById('entry')
                        const form = dialog.querySelector('form')
                        open.click()
                        form.elements.cmd.value = 'First request'
                        dialog.addEventListener('close', () => resolve(form.elements.cmd.value), {once: true})
                        form.requestSubmit()
                        open.click()
                        form.elements.cmd.value = 'Second request'
                    })
                """)
                self.assertEqual(second, "Second request", width)
                page.keyboard.press("Escape")
                results = page.evaluate(
                    "rows => rows.map(([sample,fields])=>assess({...samples[sample],...fields}).tier)", checks
                )
                failed = [(r, want, got) for (name, r, want), got in zip(checks, results) if want != got]
                self.assertEqual((failed, errors, network), ([], [], []), width)
                page.close()
            browser.close()
