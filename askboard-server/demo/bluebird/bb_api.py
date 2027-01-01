"""A small client for the Askboard API, signed in to Bluebird Traders as its demo admin (Ananya Krishnan).

Runs in the api container and talks to uvicorn on localhost:8000 with the workspace's Host and Origin headers,
exactly as the browser does through the Vite proxy. Changing requests carry the CSRF token sign-in returned.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import httpx

HOST = "bluebird-traders.localhost:5173"
ORIGIN = f"http://{HOST}"
BASE = "http://localhost:8000/api/v2"
EMAIL = "ananya.krishnan@bluebird.example"
PASSWORD = "Sample-Pass-2026"  # sample data for local development only


class ApiFailed(RuntimeError):
    pass


class Api:
    def __init__(self, email: str = EMAIL, password: str = PASSWORD) -> None:
        self.http = httpx.Client(base_url=BASE, headers={"Host": HOST, "Origin": ORIGIN}, timeout=120)
        reply = self.http.post("/auth/login", json={"email": email, "password": password, "remember": True})
        if reply.status_code != 200:
            raise ApiFailed(f"sign-in failed {reply.status_code}: {reply.text[:400]}")
        body = reply.json()["data"]
        self.csrf = body.get("csrf_token")
        self.me = body

    def call(self, method: str, path: str, ok: tuple[int, ...] = (200, 201, 202, 204), **kw: Any) -> Any:
        headers = kw.pop("headers", {})
        if method != "GET" and self.csrf:
            headers["X-CSRF-Token"] = self.csrf
        reply = self.http.request(method, path, headers=headers, **kw)
        if reply.status_code not in ok:
            raise ApiFailed(f"{method} {path} -> {reply.status_code}: {reply.text[:1500]}")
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
    api = Api()
    print("signed in", api.me.get("user", {}).get("email") if isinstance(api.me, dict) else api.me)
    for path in sys.argv[1:]:
        print("==", path)
        show(api.get(path))
