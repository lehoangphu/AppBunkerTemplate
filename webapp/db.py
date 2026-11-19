"""Database access for the web app.

Connection details always come from the environment, never from source control:

* ``DATABASE_URL`` — a standard URL, used for local development.
* ``AZURE_POSTGRESQL_CONNECTIONSTRING`` — App Service application setting.
* ``CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING`` — the same value when it is stored as an
  App Service *connection string* of type ``Custom``, which App Service exposes with that prefix.

The Azure values use a ``Key=Value;`` format rather than a URL, so both shapes are supported.
"""

from __future__ import annotations

import os
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import SQLAlchemyError

ENV_VARS = (
    "DATABASE_URL",
    "AZURE_POSTGRESQL_CONNECTIONSTRING",
    "CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING",
)

_DRIVER = "postgresql+psycopg"

# Without these an unreachable server (dropped packets from a missing firewall rule, for example)
# leaves every request waiting on the OS TCP timeout, which is minutes long.
_CONNECT_TIMEOUT = 5
_STATEMENT_TIMEOUT_MS = 5000

_KEY_ALIASES = {
    "server": "host",
    "host": "host",
    "data source": "host",
    "database": "database",
    "initial catalog": "database",
    "port": "port",
    "user id": "username",
    "userid": "username",
    "uid": "username",
    "user": "username",
    "username": "username",
    "password": "password",
    "pwd": "password",
    "ssl mode": "sslmode",
    "sslmode": "sslmode",
}


def _raw_value() -> str | None:
    for name in ENV_VARS:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def _from_key_value(value: str) -> URL:
    parts: dict[str, str] = {}
    for chunk in value.split(";"):
        key, sep, val = chunk.partition("=")
        if not sep:
            continue
        canonical = _KEY_ALIASES.get(key.strip().lower())
        if canonical:
            parts[canonical] = val.strip()

    port = parts.get("port")
    return URL.create(
        _DRIVER,
        username=parts.get("username"),
        password=parts.get("password"),
        host=parts.get("host"),
        port=int(port) if port else None,
        database=parts.get("database"),
        query={"sslmode": parts.get("sslmode", "require")},
    )


def _from_url(value: str) -> URL:
    url = make_url(value)
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername=_DRIVER)
    return url


def database_url() -> URL | None:
    """The configured connection as a SQLAlchemy URL, or None when unconfigured."""
    raw = _raw_value()
    if raw is None:
        return None
    return _from_url(raw) if "://" in raw else _from_key_value(raw)


def is_configured() -> bool:
    return _raw_value() is not None


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    url = database_url()
    if url is None:
        raise RuntimeError(
            "No database configured. Set DATABASE_URL (see .env.example) or the Azure "
            "connection string."
        )
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={
            "connect_timeout": _CONNECT_TIMEOUT,
            "options": f"-c statement_timeout={_STATEMENT_TIMEOUT_MS}",
        },
    )


def check_connection() -> dict:
    """Run a trivial query so callers can confirm the database is reachable."""
    url = database_url()
    if url is None:
        return {"status": "not configured"}

    try:
        with get_engine().connect() as connection:
            server_version = connection.execute(text("SHOW server_version")).scalar_one()
    except (SQLAlchemyError, OSError) as exc:
        return {
            "status": "unavailable",
            "host": url.host,
            "database": url.database,
            "error": f"{type(exc).__name__}: {exc}".strip()[:400],
        }

    return {
        "status": "ok",
        "host": url.host,
        "database": url.database,
        "server_version": server_version,
    }
