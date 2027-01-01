"""Tally forms (tally.so) (plan 13 section 4.12), read-only, with httpx and `Authorization: Bearer {API key}`.

The form id comes from the link (`https://tally.so/r/{id}`). The test fetches the form; a sync pages through the
form's submissions, whose replies also carry the questions: one table `submissions` with `submission_id`,
`submitted_at` and a column per question.

The endpoints and reply shapes follow tally.so's public API reference; check them against the current
documentation before relying on them (plan 13 section 9).
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.connections.config import ConnConfig
from app.connectors import forms as links
from app.connectors.common import (
    HTTP_TIMEOUT,
    SyncFailed,
    Table,
    frame_from_records,
    http_failure,
    unique_names,
    unreachable,
)

API = "https://api.tally.so"
MAX_PAGES = 2000

GONE = "The form wasn't found: check the link, or that the API key's account owns the form."
REFUSED = "tally.so turned down the API key. Check the key under Settings > API keys in tally.so."


def _get(url: str, key: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        response = httpx.get(url, params=params, headers={"Authorization": f"Bearer {key}"}, timeout=HTTP_TIMEOUT)
    except httpx.HTTPError as exc:
        raise unreachable("tally.so") from exc
    if response.status_code != 200:
        raise http_failure("tally.so", response, GONE, REFUSED)
    body = response.json()
    return body if isinstance(body, dict) else {}


def _form_id(cfg: ConnConfig) -> str:
    found = links.tally_form_id(str(cfg.options.get("link") or ""))
    if not found:
        raise SyncFailed(links.NOT_TALLY)
    return found


def _value(value: Any) -> Any:
    if isinstance(value, list):
        return ", ".join(str(v.get("name", v) if isinstance(v, dict) else v) for v in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return value


def check(cfg: ConnConfig) -> str:
    """The key is accepted and the form is reachable; returns the form's name."""
    form = _get(f"{API}/forms/{_form_id(cfg)}", str(cfg.secrets.get("api_key") or ""))
    return str(form.get("name") or "the form")


def read(cfg: ConnConfig) -> list[Table]:
    fid, key = _form_id(cfg), str(cfg.secrets.get("api_key") or "")
    questions: dict[str, str] = {}
    records: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        reply = _get(f"{API}/forms/{fid}/submissions", key, {"page": page})
        for question in reply.get("questions", []):
            if question.get("id") and question["id"] not in questions:
                questions[question["id"]] = str(question.get("title") or question.get("type") or "Question")
        for submission in reply.get("submissions", []):
            record: dict[str, Any] = {
                "submission_id": submission.get("id"),
                "submitted_at": submission.get("submittedAt") or submission.get("createdAt"),
            }
            for response in submission.get("responses", []):
                qid = response.get("questionId")
                if qid:
                    record[qid] = _value(response.get("answer", response.get("value")))
            records.append(record)
        if not reply.get("hasMore"):
            break
    ids = list(questions)
    columns = ["submission_id", "submitted_at", *ids]
    frame = frame_from_records(records, columns)
    titles = [questions[i].strip() or "Question" for i in ids]
    frame.columns = unique_names(["submission_id", "submitted_at", *titles])
    return [Table("submissions", frame, None)]
