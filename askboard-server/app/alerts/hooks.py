"""Where alerts and reports plug into other phases (plan 10 section 4.13). Imported once by `app/api/alerts.py`.

- Phase 04: a chart's "used by" list has the `alerts` group; a forced chart delete pauses its alerts and reports
  ("The chart was deleted.").
- Phase 03: a dataset's dependency reply has the `alerts` group (they cascade); deleting the dataset pauses the
  alerts and reports that read it ("The dataset was deleted.").
- Phase 05: deleting a dashboard pauses the PDF reports that print it ("The dashboard was deleted.").
- Phase 08: Insight AI asks first before changing a chart or dashboard that a schedule sends to other people.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import approvals
from app.alerts import service
from app.charts import service as chart_service
from app.dashboards import service as dashboards
from app.datasets import service as datasets
from app.datasets import sync
from app.models import Alert, User


def recipients_besides(db: Session, kind: str, item_id: int, user_id: int) -> list[str]:
    """Who active schedules send this chart or dashboard to, other than the member."""
    if kind == "chart":
        where = Alert.chart_id == item_id
    elif kind == "dashboard":
        where = (Alert.dashboard_id == item_id) & (Alert.format == "pdf")
    else:
        return []
    user = db.get(User, user_id)
    own = (user.email or "").lower() if user is not None else ""
    found: list[str] = []
    rows = db.scalars(select(Alert).where(where, Alert.active.is_(True), Alert.status == "active"))
    for row in rows:
        for recipient in row.recipients or []:
            text = str(recipient)
            if text.lower() != own and text not in found:
                found.append(text)
    return found


chart_service.register_usage("alerts", service.alerts_on_chart)
chart_service.FORCE_DELETE_HOOKS.append(service.on_chart_deleted)
sync.register_finder("alerts", service.alerts_on_dataset)
datasets.CASCADE_HOOKS.append(service.on_dataset_deleted)
dashboards.DELETE_HOOKS.append(service.on_dashboard_deleted)
approvals.SCHEDULE_RECIPIENTS.append(recipients_besides)
