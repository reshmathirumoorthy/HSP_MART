import os
import re
import uuid
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest
from dotenv import dotenv_values

DATABASE_URL_ENV_KEY = "database_url"
APPROVED_TEST_DATABASE = "hsp_giftos_test"
# Exact, date-stamped disposable database reserved for one-time release verification only.
RELEASE_VERIFY_DATABASE = "hsp_mart_release_verify_20261229"
DEFAULT_TEST_DATABASE_URL = f"postgres://localhost:5432/{APPROVED_TEST_DATABASE}"

# Explicit disposable-test naming convention. Only these complete names are approved:
#   hsp_giftos_test
#   hsp_giftos_test_ci
#   hsp_giftos_test_ci_<1-6 digits>
#   hsp_giftos_test_local
#   hsp_giftos_test_local_<1-12 lowercase hex characters>
#   hsp_mart_release_verify_20261229 (exact one-time release-verification database)
# No semantic environment identifiers (prod, staging, dev, live, backup, UAT, QA, etc.) are accepted.
APPROVED_DATABASE_NAME_RE = re.compile(
    r"^(?:hsp_giftos_test(?:_ci(?:_[0-9]{1,6})?|_local(?:_[a-f0-9]{1,12})?)?|hsp_mart_release_verify_20261229)$"
)
ENV_FILES = (
    Path(__file__).resolve().parents[2] / ".env.local",
    Path(__file__).resolve().parents[1] / ".env",
)


def database_name_from_url(url: str) -> str:
    """Return the complete database name from a SQLAlchemy/psycopg URL, or '' if ambiguous."""
    try:
        parsed = urlsplit(str(url or ""))
    except ValueError:
        return ""
    if not parsed.scheme or not parsed.netloc:
        return ""
    raw_name = parsed.path[1:] if parsed.path.startswith("/") else ""
    if not raw_name or "/" in raw_name or "%" in raw_name:
        return ""
    name = unquote(raw_name)
    if not name or "/" in name or "\\" in name:
        return ""
    return name


def is_approved_test_database_name(name: str) -> bool:
    """Accept only the documented complete disposable-test database names."""
    return bool(APPROVED_DATABASE_NAME_RE.fullmatch(str(name or "")))


def _safe_database_display(name: str) -> str:
    value = str(name or "")
    return value if re.fullmatch(r"[a-z0-9_]+", value) else "<invalid database name>"


def assert_safe_database_url(url: str) -> str:
    """Fail before engine creation unless the URL names an approved test database."""
    name = database_name_from_url(url)
    if not is_approved_test_database_name(name):
        raise RuntimeError(
            "Refusing to run backend tests against database " + repr(_safe_database_display(name)) + ". "
            "Approved names are 'hsp_giftos_test', 'hsp_giftos_test_ci', "
            "'hsp_giftos_test_ci_<1-6 digits>', 'hsp_giftos_test_local', "
            "'hsp_giftos_test_local_<1-12 lowercase hex>', or "
            "'hsp_mart_release_verify_20261229'. "
            "Set DATABASE_URL to one of these test databases; the current value was not replaced."
        )
    return url


def _exported_database_url() -> str | None:
    """Mirror pydantic-settings' case-insensitive process-environment lookup."""
    configured = None
    for key, value in os.environ.items():
        if key.lower() == DATABASE_URL_ENV_KEY:
            configured = value
    return configured


def database_url_from_env_files() -> str | None:
    """Mirror Settings' case-insensitive, later-file-wins dotenv resolution."""
    configured = None
    for path in ENV_FILES:
        if not path.is_file():
            continue
        for key, value in dotenv_values(path).items():
            if key and key.lower() == DATABASE_URL_ENV_KEY:
                configured = value
    # pydantic-settings' dotenv source ignores empty/None values, so they are absent here too.
    if configured is None or configured == "":
        return None
    return str(configured)


def effective_database_url() -> str:
    """Resolve the URL that the engine would use, before importing app modules."""
    exported = _exported_database_url()
    if exported is not None:
        return exported
    configured = database_url_from_env_files()
    if configured is not None:
        return configured
    return DEFAULT_TEST_DATABASE_URL


def enforce_safe_test_database() -> str:
    url = assert_safe_database_url(effective_database_url())
    os.environ["DATABASE_URL"] = url
    return url


enforce_safe_test_database()
os.environ["AUTH_DEV_OTP"] = "1"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402


def sql(q: str, **p):
    with engine().begin() as c:
        r = c.execute(text(q), p)
        return r.mappings().first() if r.returns_rows else None


def login(identifier: str) -> TestClient:
    client = TestClient(app)
    r = client.post("/api/auth/otp", json={"identifier": identifier})
    assert r.status_code == 200, r.text
    r = client.post("/api/auth/verify", json={"identifier": identifier, "code": r.json()["devCode"]})
    assert r.status_code == 200, r.text
    return client


def make_user(role: str) -> str:
    email = f"py-{role}-{uuid.uuid4().hex[:8]}@hsp.test"
    sql("insert into users (email, role) values (:e, cast(:r as role))", e=email, r=role)
    return email


@pytest.fixture
def admin():
    return login(make_user("hsp_admin"))


@pytest.fixture
def anon():
    return TestClient(app)
