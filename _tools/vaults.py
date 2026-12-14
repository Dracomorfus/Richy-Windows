"""Two storage adapters for encrypted Richy snapshots. No provider secrets in snapshots."""

import base64
import json
from pathlib import Path
import re
import subprocess
import uuid
from native import atomic, ps
from setup import github

MARKER = "Private encrypted Richy Windows backup vault"
SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/drive.file",
]
DRIVE = "https://www.googleapis.com/drive/v3/files"
NAME = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{16}\.richy")
LIMIT = 32 * 1024 * 1024


def protect(path, raw):
    if raw is not None:
        data = base64.b64encode(raw).decode()
        result = ps("Protect.ps1", {"mode": "save", "data": data})
        atomic(path, base64.b64decode(result["data"], validate=True))
    else:
        data = base64.b64encode(path.read_bytes()).decode()
        result = ps("Protect.ps1", {"mode": "read", "data": data})
        return base64.b64decode(result["data"], validate=True)


def api(path, body=None, raw=False):
    args = ["gh", "api", "--hostname", "github.com", path]
    if raw:
        args += ["-H", "Accept: application/vnd.github.raw+json"]
    if body is not None:
        args += ["-X", "PUT" if path != "user/repos" else "POST", "--input", "-"]
    p = subprocess.run(
        args, input=json.dumps(body).encode() if body is not None else b"", capture_output=True, timeout=100
    )
    if p.returncode:
        raise ValueError(
            "GitHub vault request failed. Check sign-in, private repository access and snapshot ID."
        )
    if raw:
        return p.stdout
    return json.loads(p.stdout)


class Github:
    def __init__(self, repo, create=False):
        owner = github()
        if not re.fullmatch(r"richy-backup-[a-zA-Z0-9_-]{1,55}", repo):
            raise ValueError("Use a dedicated name like richy-backup-work.")
        self.name = owner + "/" + repo
        self.base = "repos/" + self.name
        if create:
            api(
                "user/repos",
                dict(name=repo, description=MARKER, private=True, auto_init=True, has_issues=False),
            )
        meta = api(self.base)
        if (
            meta.get("full_name", "").lower() != self.name.lower()
            or meta.get("private") is not True
            or meta.get("description") != MARKER
            or meta.get("fork")
            or meta.get("archived")
        ):
            raise ValueError("Use your dedicated private Richy backup repository only.")
        self.identity = "github:" + str(meta["id"])
        self.branch = meta["default_branch"]

    def entries(self):
        tree = api(self.base + "/git/trees/" + self.branch + "?recursive=1")
        if tree.get("truncated"):
            raise ValueError("GitHub returned an incomplete vault listing.")
        return {
            r["path"].split("/")[1]: r["sha"]
            for r in tree["tree"]
            if r["type"] == "blob" and r["path"].startswith("snapshots/") and NAME.fullmatch(r["path"][10:])
        }

    def download(self, name):
        return api(self.base + "/contents/snapshots/" + name, raw=True)

    def upload(self, name, data):
        api(
            self.base + "/contents/snapshots/" + name,
            dict(message="Encrypted Richy snapshot", content=base64.b64encode(data).decode()),
        )


def authorize(path, domain):
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.oauth2.id_token import verify_oauth2_token
    from google.auth.transport.requests import Request

    settings = json.loads(Path(path).read_text(encoding="utf8"))["installed"]
    if (
        settings.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth"
        or settings.get("token_uri") != "https://oauth2.googleapis.com/token"
    ):
        raise ValueError("Use a Google Cloud Desktop OAuth client.")
    flow = InstalledAppFlow.from_client_config(
        {"installed": settings}, SCOPES, autogenerate_code_verifier=True
    )
    credentials = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        access_type="offline",
        prompt="consent",
        hd=domain,
        authorization_prompt_message="Complete Google Workspace sign-in in your browser.",
        timeout_seconds=180,
    )
    claims = verify_oauth2_token(credentials.id_token, Request(), credentials.client_id)
    if not domain or claims.get("hd", "").lower() != domain.lower() or not credentials.refresh_token:
        raise ValueError("A managed Google Workspace identity in the specified domain is required.")
    return {
        "credentials": json.loads(credentials.to_json()),
        "domain": domain.lower(),
        "subject": claims["sub"],
    }


class Drive:
    def __init__(self, session, subject):
        self.session = session
        self.identity = "workspace:" + subject

    @classmethod
    def open(cls, auth):
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import AuthorizedSession

        creds = Credentials.from_authorized_user_info(auth["credentials"], SCOPES)
        session = AuthorizedSession(creds)
        response = session.get("https://openidconnect.googleapis.com/v1/userinfo", timeout=20)
        response.raise_for_status()
        claims = response.json()
        if (
            not claims.get("hd")
            or claims["hd"].lower() != auth["domain"]
            or claims.get("sub") != auth["subject"]
        ):
            raise ValueError("Workspace account changed. Reconnect before syncing.")
        return cls(session, claims["sub"])

    def entries(self):
        params = {
            "q": "trashed=false and appProperties has { key='richy' and value='windows-v1' }",
            "fields": "nextPageToken,files(id,name,createdTime)",
            "pageSize": 1000,
            "orderBy": "createdTime",
        }
        out = {}
        while True:
            response = self.session.get(DRIVE, params=params, timeout=45)
            response.raise_for_status()
            data = response.json()
            for row in data["files"]:
                name = row["name"]
                if NAME.fullmatch(name):
                    if name in out:
                        raise ValueError("Duplicate Drive snapshot names.")
                    out[name] = row["id"]
            if not data.get("nextPageToken"):
                return out
            params["pageToken"] = data["nextPageToken"]

    def download(self, name):
        response = self.session.get(DRIVE + "/" + self.entries()[name], params={"alt": "media"}, timeout=90)
        response.raise_for_status()
        return response.content

    def upload(self, name, data):
        boundary = uuid.uuid4().hex
        metadata = {"name": name, "appProperties": {"richy": "windows-v1"}}
        prefix = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
            + json.dumps(metadata)
            + f"\r\n--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n"
        )
        body = prefix.encode() + data + f"\r\n--{boundary}--\r\n".encode()
        response = self.session.post(
            "https://www.googleapis.com/upload/drive/v3/files",
            params={"uploadType": "multipart"},
            headers={"Content-Type": "multipart/related; boundary=" + boundary},
            data=body,
            timeout=90,
        )
        response.raise_for_status()
        if response.json().get("name") != name:
            raise ValueError("Drive did not confirm the uploaded snapshot.")
