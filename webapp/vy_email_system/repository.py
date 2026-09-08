"""Database operations for company research and email validation."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import insert, select, update

import db
from . import schema


def _id() -> str:
    return uuid4().hex


def _json(value):
    try:
        return json.loads(value or "[]")
    except (TypeError, ValueError):
        return []


def _contact(row):
    if row is None:
        return None
    item = dict(row._mapping)
    item["sources"] = _json(item.pop("sources_json", "[]"))
    if item.get("created_at"):
        item["created_at"] = item["created_at"].isoformat()
    if item.get("last_tested_at"):
        item["last_tested_at"] = item["last_tested_at"].isoformat()
    return item


def save_research(company: str, candidates: list[dict]) -> dict:
    schema.ensure_schema()
    search_id = _id()
    with db.get_engine().begin() as connection:
        connection.execute(insert(schema.searches).values(id=search_id, company=company))
        for candidate in candidates:
            connection.execute(insert(schema.contacts).values(
                id=_id(), search_id=search_id, company=company,
                person_name=candidate["personName"], role=candidate.get("role", "Founder / CEO"),
                linkedin_url=candidate.get("linkedinUrl"), email=candidate.get("email"),
                email_source=candidate.get("emailSource"), confidence=candidate.get("confidence", 0),
                sources_json=json.dumps(candidate.get("sources", []), ensure_ascii=False),
                validation_status="unverified",
            ))
    return get_search(search_id)


def get_search(search_id: str) -> dict | None:
    schema.ensure_schema()
    with db.get_engine().connect() as connection:
        search = connection.execute(select(schema.searches).where(schema.searches.c.id == search_id)).first()
        if search is None:
            return None
        rows = connection.execute(select(schema.contacts).where(schema.contacts.c.search_id == search_id).order_by(schema.contacts.c.confidence.desc())).all()
    return {"id": search.id, "company": search.company, "createdAt": search.created_at.isoformat() if search.created_at else None, "contacts": [_contact(row) for row in rows]}


def list_contacts(limit: int = 100) -> list[dict]:
    schema.ensure_schema()
    with db.get_engine().connect() as connection:
        rows = connection.execute(select(schema.contacts).order_by(schema.contacts.c.created_at.desc()).limit(limit)).all()
    return [_contact(row) for row in rows]


def update_validation(contact_id: str, status: str, message_id: str | None = None) -> dict | None:
    schema.ensure_schema()
    values = {"validation_status": status, "last_tested_at": datetime.now(timezone.utc)}
    if message_id is not None:
        values["validation_message_id"] = message_id
    with db.get_engine().begin() as connection:
        result = connection.execute(update(schema.contacts).where(schema.contacts.c.id == contact_id).values(**values))
        if not result.rowcount:
            return None
        row = connection.execute(select(schema.contacts).where(schema.contacts.c.id == contact_id)).first()
    return _contact(row)
