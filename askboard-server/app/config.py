"""Settings, read from DV_* environment variables (and from .env in development).

Nothing secret has a usable default: DV_SECRET_KEY and DV_KEYS must be set (see .env.example), and
`python -m app.cli generate-keys` prints fresh values.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DV_", env_file=".env", extra="ignore")

    env: Literal["development", "test", "production"] = "development"

    # Identity: the name, support address and links our UI, emails and messages show.
    brand_name: str = "Askboard"
    support_email: str = "support@algoinsight.io"
    support_url: str | None = None

    # Hosts. The root app host serves sign-up and sign-in; each workspace lives at <slug>.<suffix>.
    root_host: str = "app.localhost"
    workspace_host_suffix: str = "localhost"
    public_scheme: Literal["http", "https"] = "http"
    # Port the browser uses (the Vite dev server in development); None for the default port.
    public_port: int | None = 5173

    database_url: str = "postgresql+psycopg://dataviz:dataviz@localhost:5434/dataviz_app"
    redis_url: str = "redis://localhost:6380/0"

    # HMAC key for access tokens, CSRF tokens and code hashes.
    secret_key: str = ""
    # Encryption key ring for stored secrets: "1:<base64 32 bytes>,2:<base64 32 bytes>".
    keys: str = ""

    # Mail. "memory" keeps messages in a list (tests). Development sends to Mailpit; to send real mail put
    # DV_SMTP_HOST, DV_SMTP_PORT, DV_SMTP_USERNAME, DV_SMTP_PASSWORD, DV_SMTP_STARTTLS or DV_SMTP_SSL and
    # DV_MAIL_FROM in .env (see .env.example). STARTTLS upgrades a plain connection (usually port 587);
    # SSL is TLS from the first byte (usually port 465). Set one of them, not both.
    mail_backend: Literal["smtp", "memory"] = "smtp"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = False
    smtp_ssl: bool = False
    mail_from: str = "Askboard <support@algoinsight.io>"

    # Exchange rates: an optional daily feed of rates in the European Central Bank's XML format (for example
    # https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml). Empty = no feed: workspaces add rates
    # by hand or CSV, and the Settings page says the feed is off on this server. Set DV_FX_FEED_URL to offer it;
    # each workspace still switches it on for itself.
    fx_feed_url: str = ""

    # Platform switches (by default: email verification on, mobile verification off).
    signup_open: bool = True
    signup_closed_message: str | None = None
    email_verification_required: bool = True
    mobile_verification_required: bool = False

    rate_limits_enabled: bool = True
    # "fast" lowers the argon2 cost so the test suite doesn't spend minutes hashing.
    argon2_profile: Literal["default", "fast"] = "default"

    # Sessions (plan 4.7).
    access_cookie: str = "dv_access"
    refresh_cookie: str = "dv_refresh"
    device_cookie: str = "dv_device"
    access_ttl_seconds: int = 15 * 60
    idle_hours: int = 12
    absolute_hours: int = 24
    remember_idle_days: int = 7
    remember_absolute_days: int = 30
    # A refresh token replaced less than this long ago is still accepted once, so two tabs that
    # refresh at the same moment don't look like token theft.
    refresh_grace_seconds: int = 30

    trial_days: int = 14

    # Plans (phase 12). In development a paid period renews by itself so test workspaces don't lock (4.7);
    # reminder emails before the trial ends and when grace starts are our addition (4.6) and off by default.
    plans_auto_renew: bool = True
    plan_reminder_emails: bool = False
    # The public website (plan 12 3.0): the bare host, `localhost:5173` in development. Empty = the workspace host
    # suffix. Emails link to its pricing page and its newsletter confirm and unsubscribe pages.
    site_host: str = ""

    # Connections (phase 01).
    # Where uploaded files are kept, as Parquet: {storage_root}/org_{id}/connections/{id}/{table}.parquet
    storage_root: str = "/tmp/dataviz-storage"  # noqa: S108 - development default; compose sets a volume
    upload_max_mb: int = 200
    # The private network guard refuses localhost, 10.x, 192.168.x and the like unless this is on (4.5).
    allow_private_networks: bool = False
    # The six connectors built in phase 13 show in the picker as "coming in a later phase" (4.14).
    later_connectors_visible: bool = True
    # App connectors (phase 13, 4.10): "Your own account" sign-in for Google Sheets and Forms, and for Excel, is
    # offered only when the installation has its own OAuth app (DV_GOOGLE_OAUTH_CLIENT_ID and so on). Empty: hidden.
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    microsoft_oauth_client_id: str = ""
    microsoft_oauth_client_secret: str = ""
    # MongoDB copies: one update copies at most this many documents of each collection (the newest first), and stops
    # reading after this many minutes in all. A collection cut short by either says so on the connection's card.
    mongodb_max_documents: int = 1_000_000
    mongodb_sync_minutes: int = 20

    # SQL Lab (phase 02).
    # "Download all" stops at this many rows and says so (4.9).
    sqllab_export_max_rows: int = 100_000
    # How query jobs run: "celery" (the `sql` queue) or "thread" (a thread in this process; tests use it,
    # so a run can be polled and stopped without a worker).
    jobs_runner: str = "celery"

    # Datasets (phase 03): profile columns (distinct and null counts, samples) after create, sync and import.
    # Tests switch it off so no background read races the test's own clean-up.
    datasets_profile: bool = True

    # Exports (phase 06): where the PDF worker's headless Chromium opens the print page (/print/dashboards/{id}).
    # The worker runs in Docker, so compose points it at the Vite dev server through host.docker.internal.
    print_base_url: str = "http://localhost:5173"

    # Insight AI (phase 08): offer the scripted stand-in model (app/ai/ai_models.py FAKE_MODEL) so tests and
    # dev-only end-to-end runs can ask questions with no provider key. Never on in production.
    ai_fake_model: bool = False

    # AI connectors (phase 09), development only: extra host names that stand for a workspace, so Claude on the web
    # or ChatGPT can reach a local server through a public tunnel. "abc.trycloudflare.com=kestrel,127.0.0.1=kestrel".
    # Their /mcp, /oauth and /.well-known answer as that workspace; nothing else does. Ignored in production.
    mcp_dev_hosts: str = ""

    # Python Lab (phase 11). Runs happen in compose's `pyrunner` worker (the `python` queue), which starts one
    # throw-away container per run through the Docker socket proxy (plan 11 section 4.4).
    # The sandbox image, built from pylab-runtime/ by `docker compose build pylab-runtime`.
    pylab_image: str = "algoinsight-pylab:base"
    # The work folder each run gets ({pylab_work}/{job_id}/in and /out), and the Docker volume behind it: run
    # containers mount the job's sub-folders of that volume (Docker 26+ volume sub-paths), never a host path.
    pylab_work: str = "/work"
    pylab_work_volume: str = "dataviz_pylab-work"
    # "runc" everywhere; "runsc" (gVisor) in production where it is installed.
    pylab_runtime: str = "runc"
    # Runs at once in this worker; the per-workspace limit is GET /python-lab/limits' max_concurrent_jobs.
    pylab_slots: int = 5
    # How runs are started: "celery" (the `python` queue) or "inline" (in the request's thread; tests that have
    # Docker access use it so a run can be awaited without a worker).
    pylab_runner: str = "celery"

    @property
    def cookie_secure(self) -> bool:
        return self.public_scheme == "https"

    def _port_suffix(self) -> str:
        default = 443 if self.public_scheme == "https" else 80
        return "" if self.public_port in (None, default) else f":{self.public_port}"

    def root_url(self) -> str:
        return f"{self.public_scheme}://{self.root_host}{self._port_suffix()}"

    def workspace_host(self, slug: str) -> str:
        return f"{slug}.{self.workspace_host_suffix}"

    def workspace_url(self, slug: str) -> str:
        return f"{self.public_scheme}://{self.workspace_host(slug)}{self._port_suffix()}"

    def site_url(self) -> str:
        """The public website's origin (plan 12 3.0)."""
        return f"{self.public_scheme}://{self.site_host or self.workspace_host_suffix}{self._port_suffix()}"

    def require_secrets(self) -> None:
        """Refuse to start without the two secrets, with a message that says how to make them."""
        missing = [name for name, value in (("DV_SECRET_KEY", self.secret_key), ("DV_KEYS", self.keys)) if not value]
        if missing:
            raise RuntimeError(
                f"{', '.join(missing)} not set. Run `python -m app.cli generate-keys` and put the output in .env."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
