"""Local MCP stdio server. No listener, shell tool, or implicit account changes."""

import argparse
import json
import os
from uuid import uuid5, NAMESPACE_URL
from pathlib import PureWindowsPath
import subprocess
import sys

import browser
from computer import ACTIONS, perform
from native import ROOT, home
from show_me import KINDS, show
from sync import ordinary
from task_state import identifier, read, resume, write, state_folder

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
STR = {"type": "string"}
NUM = {"type": "integer", "minimum": 1}


def tool(name, text, props, required=()):
    return {
        "name": name,
        "description": text,
        "inputSchema": {
            "type": "object",
            "properties": props,
            "required": list(required),
            "additionalProperties": False,
        },
    }


TOOLS = [
    tool("files_list", "List one folder under MCPFS. Paths use forward slashes.", {"path": STR}),
    tool("files_read", "Read a UTF-8 file under MCPFS (up to 256 KiB).", {"path": STR}, ["path"]),
    tool(
        "files_create",
        "Create a new UTF-8 file under MCPFS. Never overwrite.",
        {"path": STR, "text": STR},
        ["path", "text"],
    ),
    tool("state_get", "Read current sourced fields for one task.", {"task": STR}, ["task"]),
    tool(
        "state_set",
        "Record a verified value and evidence. Do not store credentials.",
        {k: STR for k in ("task", "field", "value", "source")},
        ["task", "field", "value", "source"],
    ),
    tool("resume", "Recover the bound chat only. No browsing other chats.", {}),
    tool(
        "github_issue",
        "Read a GitHub issue using your signed-in CLI.",
        {"repo": STR, "number": NUM},
        ["repo", "number"],
    ),
    tool("vm_plan", "Read hardware and preview the Windows test VM plan. Never start a VM.", {}),
]
DESKTOP = [
    tool(
        "computer_use",
        "Windows UI Automation. Inspect windows, then controls. Confirm foreground before acting. Screenshot may include overlapping content.",
        {
            "action": {"type": "string", "enum": list(ACTIONS)},
            "pid": NUM,
            "hwnd": NUM,
            **{k: STR for k in ("id", "name", "key", "text")},
        },
        ["action"],
    ),
    tool(
        "show_me",
        "Show a file inside MCPFS, a web URL, a generated view or a local regression report.",
        {
            "kind": {"type": "string", "enum": list(KINDS)},
            "target": STR,
            "title": STR,
            "steps": {"type": "array", "items": STR},
            "interactive": {"type": "boolean"},
            "preview": {"type": "boolean"},
            **{k: STR for k in ("at", "note", "label", "value", "style")},
        },
    ),
    tool(
        "browser",
        "Read an isolated page, open a URL, or learn and replay one public JSON GET. Sign-in opens the original URL for the user.",
        {
            "action": {"type": "string", "enum": list(browser.ACTIONS)},
            **{k: STR for k in ("target", "name", "select", "click", "expect", "endpoint")},
            "preview": {"type": "boolean"},
        },
        ["action"],
    ),
]


def safe_path(name):
    if not name or "\\" in name or ":" in name or PureWindowsPath(name).anchor:
        raise ValueError("Use a relative MCPFS path with forward slashes")
    base = home() / "MCPFS"
    ordinary(base)
    path = base
    for part in name.split("/"):
        if (
            not part
            or part.startswith(".")
            or part.endswith((" ", "."))
            or any(c in '<>"|?*' or ord(c) < 32 for c in part)
            or PureWindowsPath(part).stem.upper().split(".")[0]
            in {
                "CON",
                "PRN",
                "AUX",
                "NUL",
                "CONIN$",
                "CONOUT$",
                *(f"{x}{i}" for x in ("COM", "LPT") for i in "0123456789¹²³"),
            }
        ):
            raise ValueError("Invalid MCPFS path")
        path /= part
        ordinary(path)
    if not path.resolve().is_relative_to(base.resolve()):
        raise ValueError("Outside MCPFS")
    return path


def validate(schema, args):
    props = schema["properties"]
    if not isinstance(args, dict) or args.keys() - props.keys() or set(schema["required"]) - args.keys():
        raise ValueError("Unexpected or missing argument")
    for k, v in args.items():
        kind = props[k]["type"]
        if (
            type(v) != {"integer": int, "string": str, "array": list, "boolean": bool}[kind]
            or (kind == "integer" and v < 1)
            or (kind == "array" and not all(isinstance(x, str) for x in v))
            or ("enum" in props[k] and v not in props[k]["enum"])
        ):
            raise ValueError("Invalid argument " + k)


def call(name, args):
    if name.startswith("files_"):
        path = home() / "MCPFS" if name == "files_list" and not args.get("path") else safe_path(args["path"])
        ordinary(path)
        if name == "files_list":
            return sorted(p.name for p in path.iterdir() if not p.name.startswith("."))[:1000]
        if name == "files_read":
            if not path.is_file() or path.stat().st_size > 262144:
                raise ValueError("Choose a file up to 256 KiB.")
            return {"text": path.read_text(encoding="utf8")}
        data = args["text"].encode("utf8")
        if len(data) > 262144:
            raise ValueError("File too large")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
        return {"created": args["path"]}
    if name in ("state_get", "state_set"):
        file = state_folder(ROOT) / (identifier(args["task"]) + ".json")
        if name == "state_set":
            write(file, identifier(args["field"]), args["value"], args["source"])
        return {k: v for k, v in read(file).items() if v["value"] is not None}
    if name == "resume":
        chat = os.getenv("CODEX_THREAD_ID") or os.getenv("CLAUDE_CODE_SESSION_ID")
        if not chat and os.getenv("OPENCODE_SESSION_ID"):
            chat = str(uuid5(NAMESPACE_URL, "opencode:" + os.environ["OPENCODE_SESSION_ID"]))
        return resume(ROOT, chat or os.getenv("RICHY_CHAT_ID"))
    if name == "github_issue":
        import re
        import worker_github

        if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_][a-zA-Z0-9_.-]*", args["repo"]):
            raise ValueError("Use owner/repo")
        item = worker_github.api(f"repos/{args['repo']}/issues/{args['number']}")
        return {key: item[key] for key in ("title", "body", "state", "html_url")}
    if name == "vm_plan":
        from vm import plan, hardware

        return plan(hardware())
    if name == "computer_use":
        return perform(**args)
    if name == "browser":
        return browser.execute(**args)
    if name == "show_me":
        args = args.copy()
        kind = args.get("kind", "auto")
        target = args.get("target", "")
        if kind not in ("flow", "timeline", "find", "report", "url") and not (
            kind == "auto" and (not target or target.lower().startswith(("https://", "http://")))
        ):
            args["target"] = str(safe_path(args.get("target", "")))
        return show(**args)
    raise ValueError("Unknown tool")


def respond(message, tools):
    if (
        not isinstance(message, dict)
        or message.get("jsonrpc") != "2.0"
        or not isinstance(message.get("method"), str)
    ):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in message:
        return None
    reply = {"jsonrpc": "2.0", "id": message["id"]}
    params = message.get("params", {})
    method = message["method"]
    if not isinstance(params, dict):
        reply["error"] = {"code": -32602, "message": "Object params expected"}
    elif method == "initialize":
        version = params.get("protocolVersion")
        reply["result"] = {
            "protocolVersion": version if version in VERSIONS else VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "richy-windows", "version": "0.1.0"},
        }
    elif method == "ping":
        reply["result"] = {}
    elif method == "tools/list":
        reply["result"] = {"tools": tools}
    elif method == "tools/call":
        try:
            name = params.get("name")
            spec = next((t for t in tools if t["name"] == name), None)
            if not spec:
                raise ValueError("Tool unavailable in this session")
            args = params.get("arguments", {})
            validate(spec["inputSchema"], args)
            result = call(name, args)
            if name == "computer_use" and "png" in result:
                content = {"type": "image", "mimeType": "image/png", "data": result["png"]}
            else:
                content = {"type": "text", "text": json.dumps(result, ensure_ascii=False)}
            reply["result"] = {"content": [content]}
        except (
            ValueError,
            RuntimeError,
            OSError,
            subprocess.SubprocessError,
            argparse.ArgumentTypeError,
            KeyError,
            TypeError,
        ) as e:
            reply["result"] = {"isError": True, "content": [{"type": "text", "text": str(e)[:400]}]}
    else:
        reply["error"] = {"code": -32601, "message": "Unknown method"}
    return reply


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--desktop", action="store_true", help="Expose interactive computer use and Show Me")
    tools = TOOLS + (DESKTOP if p.parse_args().desktop else [])
    for line in sys.stdin:
        try:
            reply = respond(json.loads(line), tools)
        except (json.JSONDecodeError, RecursionError):
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Malformed JSON"}}
        if reply is not None:
            print(json.dumps(reply), flush=True)
