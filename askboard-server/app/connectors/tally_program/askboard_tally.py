"""Askboard - the Tally program (plan 13 sections 3.15 and 4.12).

Runs on the Windows computer where TallyPrime is open. Every 15 minutes it asks TallyPrime (on this computer,
port 9000) for the ledgers, groups, stock items and vouchers of the chosen company, and sends Tally's replies,
compressed, to your workspace. It only reads from Tally; nothing in Tally is changed.

Its settings are in config.json next to this file: the server address, the connection it sends to and the key
for that one connection. Downloading the program again from the connection makes a new key and stops this one.

Run it:      python askboard_tally.py            (keeps sending every 15 minutes)
             python askboard_tally.py --once     (sends once and stops)

Standard-library Python 3.9 or later only; see README.txt to build a single .exe with PyInstaller.
"""

from __future__ import annotations

import datetime
import gzip
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG = Path(sys.argv[0]).resolve().parent / "config.json"
EVERY_SECONDS = 15 * 60


def log(message: str) -> None:
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {message}", flush=True)


def load_config() -> dict:
    with CONFIG.open(encoding="utf-8") as f:
        return json.load(f)


def ask_tally(tally_url: str, body: str) -> str:
    request = urllib.request.Request(  # noqa: S310 - Tally on this computer (http://localhost:9000)
        tally_url, data=body.encode("utf-8"), headers={"Content-Type": "text/xml; charset=utf-8"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=300) as reply:  # noqa: S310 - the address is Tally on this computer
        raw = reply.read()
    for encoding in ("utf-8", "utf-16"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def send_once(config: dict) -> int:
    """Ask Tally for every request and send the replies; returns the seconds to wait before the next time."""
    today = datetime.date.today().strftime("%Y%m%d")
    lines = []
    for name, body in config["requests"].items():
        log(f"Asking Tally for {name.replace('_', ' ')}...")
        xml = ask_tally(config["tally"], body.replace("{TO_DATE}", today))
        lines.append(json.dumps({"request": name, "xml": xml}, ensure_ascii=False))
    payload = gzip.compress(("\n".join(lines) + "\n").encode("utf-8"))
    request = urllib.request.Request(  # noqa: S310 - the workspace's own https address, from config.json
        config["server"],
        data=payload,
        headers={
            "Authorization": f"Bearer {config['key']}",
            # A gzip file of JSON lines (not Content-Encoding, which a proxy on the way might unpack).
            "Content-Type": "application/gzip",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as reply:  # noqa: S310 - the workspace's own address
            log(f"Sent {len(payload) / 1024:,.0f} KB. The workspace is updating its copy.")
            json.load(reply)
        return EVERY_SECONDS
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        if error.code == 429:
            log("Sent too soon after the last time; waiting.")
            return EVERY_SECONDS
        if error.code == 401:
            log("The workspace refused this program's key. Download the program again from the connection.")
            raise SystemExit(1) from error
        log(f"The workspace answered {error.code}: {body[:300]}")
        return EVERY_SECONDS


def main() -> None:
    config = load_config()
    once = "--once" in sys.argv
    log(f"Sending TallyPrime data to {config['server']} (connection {config['connection_id']}).")
    while True:
        try:
            wait = send_once(config)
        except urllib.error.URLError as error:
            log(f"Couldn't reach Tally or the workspace ({error.reason}). Trying again in 15 minutes.")
            wait = EVERY_SECONDS
        if once:
            return
        time.sleep(wait)


if __name__ == "__main__":
    main()
