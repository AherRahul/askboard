"""Headless Chromium prints the print page to PDF (plan 06 section 4.7).

The print page lays the dashboard out itself, one element per sheet of paper (A4 or US Letter, landscape or
portrait, 12 mm margins inside the sheet, tiles never split), and says when every tile is ready or has failed
by setting `window.__dvPrint = {done: true, pages: N}` (it gives slow tiles 60 seconds, then prints them as
"This chart couldn't load."). Chromium then prints with no margins of its own, the backgrounds included, so
"As on screen" keeps the theme's colours to the edge of the paper.

Only the export worker's image has Playwright (Dockerfile.export), so it is imported inside `render`; the API
and `mypy app` never need it.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

PAPERS_MM = {"a4": (210.0, 297.0), "letter": (215.9, 279.4)}  # width, height when upright
FORMATS = {"a4": "A4", "letter": "Letter"}
PX_PER_MM = 96 / 25.4
NAVIGATION_TIMEOUT_MS = 60_000
READY_TIMEOUT_MS = 90_000  # the page's own 60-second tile limit, plus loading the page and its fonts
NO_MARGIN = {"top": "0", "right": "0", "bottom": "0", "left": "0"}
PAGE_OBJECT = re.compile(rb"/Type\s*/Page[^s]")


class RenderFailed(Exception):
    """The print page couldn't lay the dashboard out (its message says why; people see the generic one)."""


@dataclass
class Rendered:
    pdf: bytes
    pages: int


def sheet_mm(paper: str, orientation: str) -> tuple[float, float]:
    """The sheet's width and height in millimetres, turned for landscape."""
    width, height = PAPERS_MM.get(paper, PAPERS_MM["a4"])
    return (height, width) if orientation == "landscape" else (width, height)


def count_pages(pdf: bytes) -> int:
    return len(PAGE_OBJECT.findall(pdf))


def render(url: str, *, paper: str, orientation: str) -> Rendered:
    """Open the print page, wait until it is ready, and print it. Raises RenderFailed or Playwright's errors."""
    from playwright.sync_api import sync_playwright

    width_mm, height_mm = sheet_mm(paper, orientation)
    viewport = {"width": math.ceil(width_mm * PX_PER_MM), "height": math.ceil(height_mm * PX_PER_MM)}
    with sync_playwright() as playwright:
        # Docker's small /dev/shm crashes Chromium on long pages; /tmp instead.
        browser = playwright.chromium.launch(args=["--disable-dev-shm-usage"])
        try:
            page = browser.new_page(viewport=viewport)
            page.goto(url, wait_until="load", timeout=NAVIGATION_TIMEOUT_MS)
            page.wait_for_function(
                "() => !!window.__dvPrint && window.__dvPrint.done === true", timeout=READY_TIMEOUT_MS
            )
            status: dict[str, Any] = page.evaluate("() => window.__dvPrint") or {}
            if status.get("error"):
                raise RenderFailed(str(status["error"]))
            pdf = page.pdf(
                format=FORMATS.get(paper, "A4"),
                landscape=orientation == "landscape",
                margin=NO_MARGIN,
                print_background=True,
            )
        finally:
            browser.close()
    # The file's own page objects are the truth; the page's count is the fallback.
    return Rendered(pdf=pdf, pages=count_pages(pdf) or int(status.get("pages") or 0))
