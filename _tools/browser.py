"""Read pages in an isolated browser or remember a verified public JSON GET."""

import argparse
import json
import os
import re
import shutil
import sys
from urllib.parse import urlsplit
from native import local, save
from show_me import show, web_url

ACTIONS = ("open", "read", "learn", "run", "list", "forget")
SLUG = re.compile(r"[a-z][a-z0-9-]{0,39}")
PRIVATE = re.compile(
    r"auth|password|secret|credential|session|api[-_]?key|token|cookie|bearer|csrf|sign[-_]?in|login", re.I
)


def recipe(name):
    if not name or not SLUG.fullmatch(name) or re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d", name):
        raise ValueError("Use a short lowercase recipe name starting with a letter.")
    return local() / "browser" / (name + ".json")


def candidate(url, origin):
    parsed = urlsplit(web_url(url))
    if parsed.scheme != "https" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
        return False
    if parsed.netloc != origin.netloc or parsed.scheme != origin.scheme or parsed.query or parsed.fragment:
        return False
    return bool(
        not PRIVATE.search(parsed.path)
        and len(parsed.path) < 200
        and all(
            re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{0,30}", p) for p in parsed.path.strip("/").split("/") if p
        )
    )


def schema(value, depth=0):
    if depth > 6:
        raise ValueError("JSON nesting too deep")
    if isinstance(value, dict):
        if len(value) > 60 or any(
            not re.fullmatch("[A-Za-z_][A-Za-z0-9_-]{0,39}", k) or PRIVATE.search(k) for k in value
        ):
            raise ValueError("Unsupported or sensitive field names.")
        return {k: schema(v, depth + 1) for k, v in sorted(value.items())}
    if isinstance(value, list):
        if not value:
            return []
        first = schema(value[0], depth + 1)
        if any(schema(item, depth + 1) != first for item in value[1:]):
            raise ValueError("Expected consistently structured JSON rows.")
        return [first]
    return "number" if type(value) in (int, float) else type(value).__name__


def login(url, preview):
    opened = show("url", url, preview=preview)
    return {"login_required": True, "requested_open": opened["requested_open"]}


def anonymous(driver, url):
    client = driver.request.new_context(timeout=12000)
    try:
        response = client.get(url, max_redirects=0, headers={"Accept": "application/json"})
        if response.status in (401, 403) or (
            300 <= response.status < 400 and PRIVATE.search(response.headers.get("location", ""))
        ):
            return None
        if (
            response.status != 200
            or "application/json" not in response.headers.get("content-type", "").lower()
            or "set-cookie" in response.headers
        ):
            raise ValueError("Expected anonymous JSON without redirects or session cookies.")
        if len(response.body()) > 2**20:
            raise ValueError("Response exceeds 1 MiB.")
        data = response.json()
        if not isinstance(data, (list, dict)):
            raise ValueError("Expected a JSON object or array.")
        return data
    finally:
        client.dispose()


def launch(driver):
    from playwright.sync_api import Error

    if os.name == "nt":
        for channel in ("msedge", "chrome"):
            try:
                return driver.chromium.launch(channel=channel, headless=True, timeout=15000)
            except Error:
                continue
    elif shutil.which("chromium"):
        return driver.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
    raise ValueError("Install Microsoft Edge or Chrome for background browsing.")


def visit(driver, action, url, select, click, expect, endpoint, preview):
    from playwright.sync_api import TimeoutError

    browser = launch(driver)
    try:
        ctx = browser.new_context(accept_downloads=False, service_workers="block")
        ctx.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.method in ("GET", "HEAD")
                and route.request.url.startswith(("http://", "https://"))
                else route.abort()
            ),
        )
        page = ctx.new_page()
        page.set_default_timeout(12000)
        observed = set()
        origin = urlsplit(url)

        def record(response):
            if (
                response.status == 200
                and response.request.method == "GET"
                and "application/json" in response.headers.get("content-type", "").lower()
                and candidate(response.url, origin)
            ):
                observed.add(response.url)

        if action == "learn":
            page.on("response", record)

        def signin():
            return bool(
                re.search(r"/(log[-_]?in|sign[-_]?in|oauth2?|authorize)(/|$)", urlsplit(page.url).path, re.I)
                or page.locator("input[type=password]:visible").count()
            )

        response = page.goto(url, wait_until="domcontentloaded")
        if (response and response.status in (401, 403)) or signin():
            return login(url, preview)
        if not response or response.status >= 400:
            raise ValueError("Page unavailable.")
        if click:
            page.get_by_text(click, exact=True).click()
            if signin():
                return login(url, preview)
        if expect:
            try:
                page.get_by_text(expect, exact=False).first.wait_for(state="visible")
            except TimeoutError:
                if signin():
                    return login(url, preview)
                raise ValueError("Timed out waiting for the text in --expect.") from None
        if action == "learn":
            page.wait_for_timeout(600)
        if signin():
            return login(url, preview)
        if action == "read":
            try:
                text = page.locator(select or "body").inner_text()
            except TimeoutError:
                if signin():
                    return login(url, preview)
                raise ValueError("Timed out reading the page element. Check --select or try --select body.") from None
            return {"text": text[:16000], "truncated": len(text) > 16000}
        if endpoint:
            observed = {entry for entry in observed if urlsplit(entry).path == endpoint}
        if len(observed) != 1:
            return {
                "learned": False,
                "paths": sorted(urlsplit(entry).path for entry in observed),
                "hint": "Choose one observed public path with --endpoint. Use --expect for delayed content.",
            }
        return {"url": observed.pop()}
    finally:
        browser.close()


def execute(
    action, target=None, name=None, select=None, click=None, expect=None, endpoint=None, preview=False
):
    if action == "list":
        return {"recipes": sorted(p.stem for p in recipe("example").parent.glob("*.json"))}
    if action == "forget":
        recipe(target).unlink()
        return {"forgotten": target}
    if action == "open":
        return show("url", target, preview=preview)
    if action == "run":
        path = recipe(target)
        details = json.loads(path.read_text(encoding="utf8"))
        url = web_url(details["url"])
        if not candidate(url, urlsplit(url)):
            raise ValueError("Unsupported recipe URL.")
    else:
        url = web_url(target)
        if action == "learn":
            path = recipe(name)
    try:
        from playwright.sync_api import sync_playwright, Error
    except ImportError as exc:
        raise ValueError("Run Setup.cmd --install to install Playwright.") from exc
    try:
        with sync_playwright() as driver:
            if action != "run":
                result = visit(driver, action, url, select, click, expect, endpoint, preview)
                if "url" not in result:
                    return result
                url = result["url"]
            data = anonymous(driver, url)
            if data is None:
                return login(target if action == "learn" else url, preview)
            shape = schema(data)
            if action == "learn":
                save(path, {"url": url, "schema": shape})
                return {"learned": True, "name": name, "schema": shape}
            if shape != details["schema"]:
                raise ValueError("Response structure changed. Review and learn again.")
            return {"data": data}
    except Error as e:
        raise ValueError("Browser operation failed. Check page, selection or expected content.") from e


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=ACTIONS)
    p.add_argument("target", nargs="?")
    for key in ("name", "select", "click", "expect", "endpoint"):
        p.add_argument("--" + key)
    p.add_argument("--preview", action="store_true", help="Suppress visible browser launches")
    try:
        result = execute(**vars(p.parse_args()))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(1 if result.get("learned") is False else 0)
    except (ValueError, TypeError, KeyError, OSError) as e:
        sys.exit(str(e))
