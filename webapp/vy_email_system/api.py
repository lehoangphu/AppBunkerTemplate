"""JSON API for research, review, and explicit email validation confirmation."""
from __future__ import annotations

import os
from functools import wraps

from flask import jsonify, request
from sqlalchemy.exc import SQLAlchemyError

import auth
from masterbuilder import mailer
from . import bp, repository, research

DB_ERRORS = (SQLAlchemyError, OSError, RuntimeError)


def _body() -> dict:
    return request.get_json(silent=True) or {}


def _signed_in():
    user = auth.current_user()
    if not user:
        return jsonify(error="authentication_required", message="Sign in before managing validated contacts."), 401
    return None


def db_route(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except DB_ERRORS:
            return jsonify(error="database_unavailable", message="Storage is temporarily unavailable."), 503
    return wrapped


@bp.get("/config")
def config():
    database = bool(os.getenv("DATABASE_URL") or os.getenv("AZURE_POSTGRESQL_CONNECTIONSTRING") or os.getenv("CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING"))
    return jsonify(
        enabled=True,
        database=database,
        research=True,
        email=mailer.is_configured(),
        signedIn=bool(auth.current_user()),
        emailResources=mailer.resource_status(),
        policy={"requiresReview": True, "acceptedIsNotDelivered": True},
    )


@bp.post("/research")
def do_research():
    data = _body()
    company = " ".join(str(data.get("company") or "").split())
    if not 2 <= len(company) <= 240:
        return jsonify(error="invalid_company", message="Enter a company name between 2 and 240 characters."), 400
    result = research.research_company(company)
    try:
        saved = repository.save_research(company, result["candidates"])
    except DB_ERRORS:
        saved = None
        result["notice"] += " Results could not be saved because database storage is unavailable."
    result["searchId"] = saved["id"] if saved else None
    result["persisted"] = bool(saved)
    if saved:
        result["candidates"] = saved["contacts"]
    return jsonify(result), 200


@bp.get("/contacts")
@db_route
def contacts():
    if (guard := _signed_in()):
        return guard
    return jsonify(contacts=repository.list_contacts())


@bp.post("/contacts/<contact_id>/test")
@db_route
def test_email(contact_id):
    if (guard := _signed_in()):
        return guard
    # Look up from the signed-in user's review list; the recipient is never accepted from the body.
    contact = next((item for item in repository.list_contacts() if item["id"] == contact_id), None)
    if not contact:
        return jsonify(error="not_found"), 404
    if not contact.get("email"):
        return jsonify(error="email_missing", message="This candidate has no email address to test."), 400
    if contact["validation_status"] == "validated":
        return jsonify(error="already_validated", contact=contact), 409
    try:
        message_id, resource = mailer.send(
            contact["email"],
            f"Email validation test for {contact['company']}",
            "This is a verification message sent by Vy email system. If you received it, return to "
            "the app and confirm receipt. ACS acceptance is not proof of delivery.",
        )
    except (mailer.MAIL_ERRORS) as exc:
        return jsonify(error="email_unavailable", message="The validation message could not be accepted by the email service."), 503
    updated = repository.update_validation(contact_id, "accepted", message_id)
    return jsonify(status="accepted", messageId=message_id, resource=resource.name, contact=updated), 202


@bp.post("/contacts/<contact_id>/confirm")
@db_route
def confirm_email(contact_id):
    if (guard := _signed_in()):
        return guard
    contact = next((item for item in repository.list_contacts() if item["id"] == contact_id), None)
    if not contact:
        return jsonify(error="not_found"), 404
    if contact["validation_status"] != "accepted":
        return jsonify(error="test_required", message="Send a test message before confirming receipt."), 409
    updated = repository.update_validation(contact_id, "validated")
    return jsonify(status="validated", contact=updated), 200
