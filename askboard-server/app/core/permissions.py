"""The session's permission codes (plan 00 section 4.11 and phase 07 section 4.2).

Every right has a short session code (`dashboards.read`) and a three-part catalogue key
(`dashboards.dashboards.read`). The catalogue in `app.governance.catalogue` lists both; the server and the
web app check codes, and `require()` accepts either spelling.
"""

from __future__ import annotations

from app.governance.catalogue import all_codes

ALL_PERMISSIONS: tuple[str, ...] = all_codes()

ADMIN_ROLE = "admin"
MEMBER_ROLE = "member"
