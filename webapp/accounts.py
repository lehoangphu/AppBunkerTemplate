"""Username/password accounts stored in the shared PostgreSQL database."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, MetaData, String, Table, insert, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

import db

metadata = MetaData()
users = Table(
    "auth_users",
    metadata,
    Column("username", String(80), primary_key=True),
    Column("password_hash", String(255), nullable=False),
    Column("recovery_email", String(320), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


def ensure_schema() -> None:
    metadata.create_all(db.get_engine(), checkfirst=True)


def create_user(username: str, password: str, recovery_email: str) -> bool:
    ensure_schema()
    try:
        with db.get_engine().begin() as connection:
            connection.execute(insert(users).values(
                username=username,
                password_hash=generate_password_hash(password),
                recovery_email=recovery_email,
                created_at=datetime.now(timezone.utc),
            ))
    except IntegrityError:
        return False
    return True


def authenticate(username: str, password: str) -> dict | None:
    ensure_schema()
    with db.get_engine().connect() as connection:
        row = connection.execute(select(users).where(users.c.username == username)).first()
    if row is None or not check_password_hash(row.password_hash, password):
        return None
    return {"sub": f"local:{row.username}", "email": row.recovery_email, "name": row.username, "picture": None}
