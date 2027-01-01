"""A small client for the Askboard API, shared by the demo companies' build scripts.

Signs in to one workspace as one person and talks to uvicorn on localhost:8000 with that workspace's Host and Origin
headers, exactly as the browser does through the Vite proxy. Changing requests carry the CSRF token sign-in returned.
Runs in the api container. Each company's build script imports it like this (the scripts run as
`python -E demo/<company>/build.py`, so this folder is put on the path by hand):

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
    from askboard_api import Api, ApiFailed

    admin = Api("thread-teak", "meera.iyer@threadteak.example")
"""

from __future__ import annotations

import json
import sys
from typing import Any

import httpx

BASE = "http://localhost:8000/api/v2"
PASSWORD = "Sample-Pass-2026"  # the demo companies' sample password, for local development only


class ApiFailed(RuntimeError):
    """A reply with a status the caller didn't allow; the message carries the method, path, status and body."""


class Api:
    """One signed-in person in one workspace (its slug, as in `<slug>.localhost`)."""

    def __init__(self, slug: str, email: str, password: str = PASSWORD) -> None:
        host = f"{slug}.localhost:5173"
        self.slug = slug
        self.email = email
        self.http = httpx.Client(base_url=BASE, headers={"Host": host, "Origin": f"http://{host}"}, timeout=180)
        reply = self.http.post("/auth/login", json={"email": email, "password": password, "remember": True})
        if reply.status_code != 200:
            raise ApiFailed(f"sign-in failed for {email} in {slug}: {reply.status_code} {reply.text[:400]}")
        body = reply.json()["data"]
        self.csrf = body.get("csrf_token")
        self.me = body

    def call(self, method: str, path: str, ok: tuple[int, ...] = (200, 201, 202, 204), **kw: Any) -> Any:
        headers = kw.pop("headers", {})
        if method != "GET" and self.csrf:
            headers["X-CSRF-Token"] = self.csrf
        reply = self.http.request(method, path, headers=headers, **kw)
        if reply.status_code not in ok:
            raise ApiFailed(f"{self.email}: {method} {path} -> {reply.status_code}: {reply.text[:1500]}")
        if reply.status_code == 204 or not reply.content:
            return None
        if "application/json" not in reply.headers.get("content-type", ""):
            return reply.content
        payload = reply.json()
        return payload.get("data", payload) if isinstance(payload, dict) else payload

    def get(self, path: str, **kw: Any) -> Any:
        return self.call("GET", path, **kw)

    def post(self, path: str, body: Any = None, **kw: Any) -> Any:
        return self.call("POST", path, json=body, **kw) if body is not None else self.call("POST", path, **kw)

    def put(self, path: str, body: Any = None, **kw: Any) -> Any:
        return self.call("PUT", path, json=body, **kw)

    def patch(self, path: str, body: Any = None, **kw: Any) -> Any:
        return self.call("PATCH", path, json=body, **kw)

    def delete(self, path: str, **kw: Any) -> Any:
        return self.call("DELETE", path, **kw)


def show(value: Any) -> None:
    print(json.dumps(value, indent=1, default=str)[:6000])


if __name__ == "__main__":
    # python -E demo/common/askboard_api.py <slug> <email> [<path> ...]: sign in and print what each GET returns.
    api = Api(sys.argv[1], sys.argv[2])
    print("signed in", api.email, "to", api.slug)
    for path in sys.argv[3:]:
        print("==", path)
        show(api.get(path))
