"""Publish one shared claims report using the local Codex Linear connection."""

import json
import os

from codex_stdio import CodexSession


MARKER = "<!-- richy-worker-claims -->"
HEADING = "## Richy worker claims"


class LinearSession(CodexSession):
    timeout = 30
    experimental = True

    def __enter__(self):
        super().__enter__()
        try:
            thread = self.request(
                "thread/start",
                {"ephemeral": True, "sandbox": "read-only", "cwd": os.getcwd(), "approvalPolicy": "never"},
            )
            self.thread = thread["thread"]["id"]
            return self
        except BaseException:
            self.close()
            raise

    def call(self, tool, **arguments):
        response = self.request(
            "mcpServer/tool/call",
            {
                "threadId": self.thread,
                "server": "codex_apps",
                "tool": f"linear.{tool}",
                "arguments": arguments,
            },
        )
        if response.get("isError"):
            raise RuntimeError(f"Linear {tool} failed. Check the issue and the connected account.")
        for part in response.get("content", []):
            if part.get("type") == "text":
                return json.loads(part["text"])
        raise RuntimeError(f"Linear {tool} returned no result.")


def report_text(text, marker=MARKER):
    # Linear may omit the HTML marker when converting Markdown back from rich text.
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip() != marker).strip()


def sync(issue, body, *, heading=HEADING, marker=MARKER):
    """Create or refresh the connected user's top-level Richy report on an issue."""
    if marker not in body.splitlines() or heading not in body.splitlines():
        raise ValueError("Expected a Richy report with its heading and marker.")
    with LinearSession() as linear:
        author = linear.call("get_user", query="me")["id"]
        cursor = None
        while True:
            args = {"issueId": issue, "limit": 100}
            if cursor is not None:
                args["cursor"] = cursor
            page = linear.call("list_comments", **args)
            for comment in page["comments"]:
                if comment.get("parentId") or (comment.get("author") or {}).get("id") != author:
                    continue
                lines = comment["body"].splitlines()
                if marker not in lines and comment["body"].lstrip().splitlines()[:1] != [heading]:
                    continue
                if report_text(comment["body"], marker) != report_text(body, marker):
                    return linear.call("save_comment", id=comment["id"], body=body)["id"]
                return comment["id"]
            if not page.get("hasNextPage"):
                return linear.call("save_comment", issueId=issue, body=body)["id"]
            next_cursor = page.get("cursor")
            if not next_cursor or next_cursor == cursor:
                raise RuntimeError("Linear returned an incomplete comment page.")
            cursor = next_cursor
