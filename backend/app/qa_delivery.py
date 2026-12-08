"""Trusted synthetic QA operator only. No HTTP delivery or stored plaintext."""

import os
import secrets
import sys
from uuid import UUID

from app.access import Identity, audit, digest, engine, lock, sql


def deliver(c, project, email):
    lock(c, project)
    token = secrets.token_urlsafe(32)
    row = sql(
        c,
        """UPDATE qm_invites i SET token=:t, delivered=true
      WHERE project=:p AND email=:e AND NOT delivered AND token LIKE 'pending:%'
      AND expires>clock_timestamp() AND (issuer IS NULL OR EXISTS (
        SELECT FROM qm_members m JOIN qm_accounts a ON m.account=a.id
        WHERE m.account=i.issuer AND m.project=i.project AND m.admin AND a.operator_bound))
      RETURNING level,admin""",
        t=digest(token),
        p=project,
        e=email,
    ).first()
    if not row:
        raise ValueError("No current pending invitation")
    audit(c, project, None, f"operator.delivery.{row.level}.{row.admin}", digest(email))
    return token


def private_terminal():
    if not sys.stdout.isatty() or not sys.stdin.isatty():
        raise SystemExit("Private unrecorded terminal required")


def recipient():
    email = Identity(email=input("Independently confirmed synthetic recipient: ")).email
    if not email.endswith("@example.invalid"):
        raise SystemExit("Synthetic @example.invalid only")
    if input("Confirm recipient independently of inviter. Type CONFIRM: ") != "CONFIRM":
        raise SystemExit("Cancelled")
    return email


if __name__ == "__main__":
    private_terminal()
    if os.getenv("APP_ENV") != "qa" or (engine.url.host, engine.url.port) != (
        "127.0.0.1",
        55136,
    ):
        raise SystemExit("Dedicated local QA required")
    project = UUID(input("Project ID: "))
    email = recipient()
    with engine.begin() as c:
        if tuple(sql(c, "SELECT current_database(),current_user").one()) != (
            "qualitymind_test",
            "qm136",
        ):
            raise SystemExit("Unexpected operator")
        token = deliver(c, project, email)
    print("Private invitation code:", token)
