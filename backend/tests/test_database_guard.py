"""Focused tests for the hardened pytest DATABASE_URL guard. No database is opened."""
import os

import pytest

import conftest
from conftest import (
    APPROVED_TEST_DATABASE,
    DEFAULT_TEST_DATABASE_URL,
    assert_safe_database_url,
    database_name_from_url,
    database_url_from_env_files,
    effective_database_url,
    enforce_safe_test_database,
    is_approved_test_database_name,
)

APPROVED_NAMES = (
    APPROVED_TEST_DATABASE,
    "hsp_giftos_test_ci",
    "hsp_giftos_test_ci_1",
    "hsp_giftos_test_ci_123456",
    "hsp_giftos_test_local",
    "hsp_giftos_test_local_deadbeef",
)

UNSAFE_SUFFIXES = (
    "prod", "production", "staging", "live", "dev", "dev1", "prod2",
    "stg", "prd", "uat", "qa", "backup",
)

UNSAFE_NAMES = (
    "hsp_giftos",
    "hsp_giftos_prod",
    "hsp_giftos_staging",
    "hsp_giftos_dev",
    "hsp_giftos_development",
    "other_test",
    "HSP_GIFTOS_TEST",
    "HSP_GIFTOS_TEST_CI_1",
    "",
    *(f"hsp_giftos_test_{suffix}" for suffix in UNSAFE_SUFFIXES),
)


def _url(name: str, *, host: str = "localhost", userinfo: str = "u:p@") -> str:
    return f"postgres://{userinfo}{host}:5432/{name}"


def _clear_exported_database_url(monkeypatch):
    for key in tuple(os.environ):
        if key.lower() == "database_url":
            monkeypatch.delenv(key, raising=False)


def _use_env_files(monkeypatch, tmp_path, *, local=None, backend=None):
    paths = []
    for contents in (local, backend):
        if contents is None:
            paths.append(None)
            continue
        path = tmp_path / f"env-{len(paths)}"
        path.write_text(contents, encoding="utf-8")
        paths.append(path)
    env_files = tuple(path for path in paths if path is not None)
    monkeypatch.setattr(conftest, "ENV_FILES", env_files)
    return env_files


@pytest.mark.parametrize(
    "url, expected",
    [
        (_url(APPROVED_TEST_DATABASE), APPROVED_TEST_DATABASE),
        (_url(APPROVED_TEST_DATABASE) + "?sslmode=require", APPROVED_TEST_DATABASE),
        ("postgresql+psycopg://u:p%40ss@db.internal:5432/hsp_giftos_test_ci_1", "hsp_giftos_test_ci_1"),
        (_url(""), ""),
        (_url("hsp_giftos_test/extra"), ""),
        ("postgres://u:p@db:5432/hsp_giftos_test%2Fprod", ""),
        ("postgres://u:p@db:5432/hsp_giftos_test%5Cprod", ""),
        ("not-a-url", ""),
    ],
)
def test_database_name_is_parsed_from_url_without_credentials(url, expected):
    assert database_name_from_url(url) == expected


@pytest.mark.parametrize("name", APPROVED_NAMES)
def test_approved_database_names_are_accepted(name):
    assert is_approved_test_database_name(name) is True
    assert assert_safe_database_url(_url(name)).endswith(name)


@pytest.mark.parametrize("name", UNSAFE_NAMES)
def test_unsafe_database_names_are_rejected_without_leaking_credentials(name):
    url = f"postgresql://user:secret-pass@db.internal:5432/{name}"
    with pytest.raises(RuntimeError, match="Refusing to run backend tests") as exc:
        assert_safe_database_url(url)

    message = str(exc.value)
    assert "secret-pass" not in message
    assert "db.internal" not in message
    assert "postgresql://" not in message
    if name:
        assert name.lower() in message.lower() or "<invalid database name>" in message


def test_exported_unsafe_database_url_is_rejected_without_rewrite(monkeypatch):
    _clear_exported_database_url(monkeypatch)
    unsafe = "postgres://user:secret-pass@db.internal:5432/hsp_giftos_prod"
    monkeypatch.setenv("DATABASE_URL", unsafe)

    with pytest.raises(RuntimeError, match="Refusing to run backend tests"):
        enforce_safe_test_database()

    assert os.environ["DATABASE_URL"] == unsafe


def test_mixed_case_exported_database_url_is_authoritative(monkeypatch):
    _clear_exported_database_url(monkeypatch)
    approved = _url("hsp_giftos_test_ci_2")
    monkeypatch.setenv("database_url", approved)

    assert effective_database_url() == approved
    assert enforce_safe_test_database() == approved
    assert os.environ["DATABASE_URL"] == approved
    assert os.environ["database_url"] == approved


def test_exported_exact_approved_database_url_is_preserved(monkeypatch):
    _clear_exported_database_url(monkeypatch)
    approved = _url(APPROVED_TEST_DATABASE)
    monkeypatch.setenv("DATABASE_URL", approved)

    assert enforce_safe_test_database() == approved
    assert os.environ["DATABASE_URL"] == approved


def test_exported_empty_database_url_fails_closed(monkeypatch):
    _clear_exported_database_url(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "")

    assert effective_database_url() == ""
    with pytest.raises(RuntimeError, match="Refusing to run backend tests"):
        enforce_safe_test_database()
    assert os.environ["DATABASE_URL"] == ""


@pytest.mark.parametrize(
    "local, backend",
    [
        (None, None),
        ("", None),
        (None, ""),
        ("DATABASE_URL=\n", None),
        (None, "database_url=\n"),
    ],
)
def test_missing_or_empty_env_file_config_uses_explicit_default(monkeypatch, tmp_path, local, backend):
    _clear_exported_database_url(monkeypatch)
    _use_env_files(monkeypatch, tmp_path, local=local, backend=backend)

    assert database_url_from_env_files() is None
    assert effective_database_url() == DEFAULT_TEST_DATABASE_URL
    assert enforce_safe_test_database() == DEFAULT_TEST_DATABASE_URL
    assert os.environ["DATABASE_URL"] == DEFAULT_TEST_DATABASE_URL


def test_unsafe_env_file_url_is_rejected_when_environment_is_unset(monkeypatch, tmp_path):
    _clear_exported_database_url(monkeypatch)
    unsafe = _url("hsp_giftos_staging")
    _use_env_files(monkeypatch, tmp_path, local=f"DATABASE_URL={unsafe}\n")

    assert database_url_from_env_files() == unsafe
    with pytest.raises(RuntimeError, match="Refusing to run backend tests"):
        enforce_safe_test_database()
    assert "DATABASE_URL" not in os.environ


def test_safe_env_file_url_is_exported_when_environment_is_unset(monkeypatch, tmp_path):
    _clear_exported_database_url(monkeypatch)
    configured = _url("hsp_giftos_test_ci_3")
    _use_env_files(monkeypatch, tmp_path, local=f"DATABASE_URL={configured}\n")

    assert database_url_from_env_files() == configured
    assert effective_database_url() == configured
    assert enforce_safe_test_database() == configured
    assert os.environ["DATABASE_URL"] == configured


def test_mixed_case_env_file_key_is_read(monkeypatch, tmp_path):
    _clear_exported_database_url(monkeypatch)
    configured = _url("hsp_giftos_test_ci_4")
    _use_env_files(monkeypatch, tmp_path, local=f'Database_Url = "{configured}"\n')

    assert database_url_from_env_files() == configured
    assert enforce_safe_test_database() == configured
    assert os.environ["DATABASE_URL"] == configured


@pytest.mark.parametrize(
    "local_db, backend_db, expected",
    [
        ("hsp_giftos_test_ci_5", "hsp_giftos_prod", None),
        ("hsp_giftos_prod", "hsp_giftos_test_ci_6", "hsp_giftos_test_ci_6"),
    ],
)
def test_later_env_file_wins_over_earlier(monkeypatch, tmp_path, local_db, backend_db, expected):
    _clear_exported_database_url(monkeypatch)
    _use_env_files(
        monkeypatch,
        tmp_path,
        local=f"DATABASE_URL={_url(local_db)}\n",
        backend=f"DATABASE_URL={_url(backend_db)}\n",
    )

    if expected is None:
        with pytest.raises(RuntimeError, match="Refusing to run backend tests"):
            enforce_safe_test_database()
        assert "DATABASE_URL" not in os.environ
    else:
        assert database_url_from_env_files() == _url(expected)
        assert enforce_safe_test_database() == _url(expected)
        assert os.environ["DATABASE_URL"] == _url(expected)


def test_exported_url_overrides_unsafe_env_file(monkeypatch, tmp_path):
    _clear_exported_database_url(monkeypatch)
    _use_env_files(monkeypatch, tmp_path, local=f"DATABASE_URL={_url('hsp_giftos_prod')}\n")
    approved = _url("hsp_giftos_test_ci_7")
    monkeypatch.setenv("DATABASE_URL", approved)

    assert effective_database_url() == approved
    assert enforce_safe_test_database() == approved
    assert os.environ["DATABASE_URL"] == approved


@pytest.mark.parametrize(
    "style, name",
    [
        ("comment", "hsp_giftos_test_ci_8"),
        ("double_quote", "hsp_giftos_test_ci_9"),
        ("surrounding_whitespace", "hsp_giftos_test_ci_10"),
    ],
)
def test_env_file_quotes_comments_and_whitespace(monkeypatch, tmp_path, style, name):
    _clear_exported_database_url(monkeypatch)
    address = _url(name)
    if style == "comment":
        line = f"DATABASE_URL = {address}  # inline comment\n"
    elif style == "double_quote":
        line = f'DATABASE_URL="{address}"\n'
    else:
        line = f"  database_url   =   {address}  \n"
    _use_env_files(monkeypatch, tmp_path, local=line)

    assert database_url_from_env_files() == address
    assert enforce_safe_test_database() == address
    assert os.environ["DATABASE_URL"] == address


def test_quoted_whitespace_padded_env_url_fails_closed(monkeypatch, tmp_path):
    _clear_exported_database_url(monkeypatch)
    address = _url(APPROVED_TEST_DATABASE)
    _use_env_files(monkeypatch, tmp_path, local=f'DATABASE_URL = "  {address}  "\n')

    assert database_url_from_env_files() == f"  {address}  "
    with pytest.raises(RuntimeError, match="Refusing to run backend tests"):
        enforce_safe_test_database()
    assert "DATABASE_URL" not in os.environ


@pytest.mark.parametrize(
    "value",
    [
        "not-a-url",
        "postgres://u:p@db:5432/",
        "postgres://u:p@db:5432",
    ],
)
def test_invalid_configured_urls_fail_closed(monkeypatch, value):
    _clear_exported_database_url(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", value)

    assert effective_database_url() == value
    with pytest.raises(RuntimeError, match="Refusing to run backend tests"):
        enforce_safe_test_database()
    assert os.environ["DATABASE_URL"] == value


@pytest.mark.parametrize(
    "path",
    [
        "hsp_giftos_test%2Fprod",
        "hsp_giftos_test%2fprod",
        "hsp_giftos_test%5Cprod",
        "hsp_giftos_test/extra",
        "//hsp_giftos_test",
    ],
)
def test_encoded_or_ambiguous_database_paths_fail_closed(path):
    url = f"postgres://u:p@db:5432/{path}"

    assert database_name_from_url(url) == ""
    with pytest.raises(RuntimeError, match="Refusing to run backend tests"):
        assert_safe_database_url(url)
