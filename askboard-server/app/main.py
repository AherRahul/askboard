"""The FastAPI app: /api/v2, the envelopes, request ids, OpenAPI at /api/v2/openapi.json; and for AI clients (phase
09) /mcp, /oauth/* and /.well-known/* on each workspace host."""

from __future__ import annotations

from collections.abc import Sequence

from fastapi import FastAPI
from fastapi.routing import APIRoute
from starlette.routing import BaseRoute, Route

from app.api import (
    ai,
    ai_activity,
    ai_changes,
    alerts,
    audit,
    auth,
    charts,
    chat,
    connections,
    connectors,
    dashboard_usage,
    dashboards,
    data_context,
    datasets,
    documents,
    exports,
    fx,
    integrations,
    invitations,
    mcp,
    mcp_oauth,
    me,
    members,
    my_sessions,
    platform,
    public,
    python_lab,
    python_lab_runs,
    query_history,
    roles,
    saved_queries,
    schedules,
    security_policies,
    sharing,
    sqllab,
    tv,
    two_step,
    verified_answers,
    workflows,
    workspace,
    workspace_admin,
)
from app.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.mcp import oauth_routes
from app.mcp import transport as mcp_transport
from app.mcp.cors import AiClientCorsMiddleware

API_PREFIX = "/api/v2"


def _operation_id(route: APIRoute) -> str:
    # Stable ids (the route's name) so the web app's generated client keeps its function names.
    return route.name


# A summary is the handler's name in words ("saved_queries_list": "Saved Queries List"). The handlers keep their
# names (they are the operation ids above), so these summaries say Askboard's names for those features instead.
SUMMARY_WORDS = (
    ("Python Lab", "Python Editor"),
    ("Saved Queries", "Query Library"),
    ("Query History", "Run History"),
    ("Data Context", "Data Glossary"),
    ("Ai Activity", "AI Log"),
    ("Security Policies", "Access Rules"),
)


def _feature_summaries(routes: Sequence[BaseRoute]) -> None:
    for route in routes:
        inner = getattr(route, "original_router", None)  # FastAPI keeps an included router as one entry
        if inner is not None:
            _feature_summaries(inner.routes)
        elif isinstance(route, APIRoute) and route.summary is None:
            derived = route.name.replace("_", " ").title()
            summary = derived
            for old, new in SUMMARY_WORDS:
                summary = summary.replace(old, new)
            if summary != derived:
                route.summary = summary


def create_app() -> FastAPI:
    settings = get_settings()
    settings.require_secrets()
    configure_logging("WARNING" if settings.env == "test" else "INFO")

    app = FastAPI(
        title=f"{settings.brand_name} API",
        version="0.1.0",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        generate_unique_id_function=_operation_id,
    )
    install_error_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(AiClientCorsMiddleware)  # /mcp, /oauth/*, /.well-known/* only (phase 09)
    for router in (
        auth.router,
        me.router,
        my_sessions.router,
        two_step.router,
        public.router,
        platform.router,
        workspace.router,
        workspace_admin.router,
        members.router,
        invitations.router,
        roles.router,
        security_policies.router,
        audit.router,
        chat.router,
        connections.router,
        documents.router,  # phase 13 part B: Documents for Insight AI
        connectors.router,  # phase 13 part C: app connectors (sync, Tally program, sign-in)
        sqllab.router,
        saved_queries.router,
        query_history.router,
        datasets.router,
        charts.router,
        dashboard_usage.router,  # phase 13: before dashboards, so /dashboards/usage isn't read as an id
        dashboards.router,
        dashboards.public_router,
        sharing.router,
        exports.router,
        exports.public_router,
        fx.router,  # currencies and exchange rates
        tv.router,
        tv.public_router,
        # Insight AI (phase 08)
        ai.router,
        ai_changes.router,
        ai_activity.router,
        data_context.router,
        verified_answers.router,
        # AI connectors (phase 09)
        mcp.router,
        mcp_oauth.router,
        # Alerts, reports, integrations and workflows (phase 10)
        schedules.router,
        alerts.router,
        integrations.router,
        workflows.router,
        # Python Lab (phase 11)
        python_lab.router,
        python_lab_runs.router,
    ):
        _feature_summaries(router.routes)  # before including it: the app reads each route's summary from there
        app.include_router(router, prefix=API_PREFIX)

    # AI clients (phase 09): OAuth and discovery outside /api/v2, and the MCP server itself at exactly /mcp.
    app.include_router(oauth_routes.router)
    app.router.routes.append(Route("/mcp", mcp_transport.endpoint, methods=["GET", "POST", "DELETE"]))

    @app.get(f"{API_PREFIX}/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
