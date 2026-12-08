"""Project identity boundary. Domain sessions never run as the migration owner."""

import hashlib
import json
import os
import re
import secrets
from pathlib import Path
from uuid import UUID, uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from sqlalchemy import text

from app.db import engine
from app.runtime import verify

router = APIRouter(prefix="/access")
COOKIE = "__Host-qm"
POLICY = json.loads(Path(__file__).with_name("policy.json").read_text())
HASH = PasswordHasher()
DUMMY = HASH.hash(secrets.token_urlsafe())


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def sql(conn, query, **params):
    return conn.execute(text(query), params)


def deny(code=401):
    raise HTTPException(code, "Access denied")


def audit(c, project, actor, action, target):
    sql(
        c,
        "INSERT INTO qm_audit(project,actor,action,object_id) VALUES(:p,:a,:k,:t)",
        p=project,
        a=actor,
        k=action,
        t=str(target),
    )


def throttle(email):
    with engine.begin() as c:
        verify(c)
        sql(c, "DELETE FROM qm_limits WHERE expires<now()")
        for bucket, maximum in [("global", 200), (digest(email), 12)]:
            hits = sql(
                c,
                """INSERT INTO qm_limits VALUES(:b,1,now()+interval '5 minutes')
              ON CONFLICT(bucket) DO UPDATE SET hits=qm_limits.hits+1 RETURNING hits""",
                b=bucket,
            ).scalar_one()
            if hits > maximum:
                deny(429)


def principal(c, request):
    token = digest(request.cookies.get(COOKIE, ""))
    row = (
        sql(
            c,
            """UPDATE qm_sessions s SET touched=clock_timestamp() FROM qm_members m
      WHERE s.token=:t AND s.expires>clock_timestamp() AND s.touched>clock_timestamp()-interval '30 minutes'
      AND EXISTS (SELECT 1 FROM qm_accounts WHERE id=s.account AND operator_bound)
      AND s.account=m.account AND s.project=m.project RETURNING m.*""",
            t=token,
        )
        .mappings()
        .first()
    )
    if not row:
        deny()
    return dict(row)


def resolve(request):
    with engine.begin() as c:
        verify(c)
        return principal(c, request)


def effective_level(member):
    """QA-166: administration supplies Reader within the active membership."""
    return max(member["level"], 1 if member["admin"] else 0)


def authorize(request: Request):
    key = request.method + " " + request.scope["route"].path
    if key == "GET /health":
        return
    if request.method != "GET":
        origin = os.getenv("QM_ORIGIN", "")
        if (
            not origin.startswith("https://")
            or request.headers.get("origin") != origin
            or request.headers.get("x-qm-request") != "1"
        ):
            deny(403)
    if key in ("POST /access/login", "POST /access/activate"):
        return
    user = resolve(request)
    request.state.user = user
    if key in ("GET /access/me", "POST /access/logout"):
        return
    if (
        key in ("POST /access/invite", "POST /access/grant", "GET /access/members")
        and user["admin"]
    ):
        return
    if key not in POLICY or effective_level(user) < POLICY[key]:
        deny(403)


class Identity(BaseModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9._+%-]+@[a-z0-9.-]+\.[a-z]{2,}", value):
            raise ValueError("Invalid email")
        return value


class Credentials(Identity):
    project: UUID
    password: SecretStr = Field(min_length=15, max_length=128)


class Activation(Credentials):
    token: SecretStr = Field(min_length=40, max_length=64)


class Grant(Identity):
    level: int = Field(ge=0, le=3, strict=True)
    admin: bool = Field(strict=True)


def authenticate(c, data, create=False):
    account = sql(c, "SELECT * FROM qm_accounts WHERE email=:e", e=data.email).first()
    password = data.password.get_secret_value()
    if not account and create:
        return sql(
            c,
            "INSERT INTO qm_accounts VALUES(:id,:e,:h,true) RETURNING id",
            id=uuid4(),
            e=data.email,
            h=HASH.hash(password),
        ).scalar_one()
    try:
        HASH.verify(account.password if account else DUMMY, password)
    except VerificationError:
        deny()
    if not account or not account.operator_bound:
        deny()
    return account.id


def lock(c, project):
    sql(
        c,
        "SELECT pg_advisory_xact_lock(hashtextextended(CAST(:p AS text), 1))",
        p=project,
    )


def invite(c, project, issuer, data):
    if not (data.level or data.admin):
        deny(400)
    pending = "pending:" + str(uuid4())
    sql(
        c,
        "DELETE FROM qm_invites WHERE project=:p AND email=:e",
        p=project,
        e=data.email,
    )
    sql(
        c,
        """INSERT INTO qm_invites(token,project,email,level,admin,issuer,expires) VALUES(:t,:p,:e,:l,:a,:i,now()+interval '24 hours')""",
        t=pending,
        p=project,
        e=data.email,
        l=data.level,
        a=data.admin,
        i=issuer,
    )
    audit(c, project, issuer, f"invite.{data.level}.{data.admin}", digest(data.email))
    return {"pending": True, "project": project}


@router.post("/activate")
def activate(data: Activation):
    throttle(data.email)
    with engine.begin() as c:
        lock(c, data.project)
        invitation = sql(
            c,
            """DELETE FROM qm_invites WHERE project=:p AND email=:e
          AND delivered AND token=:t AND expires>clock_timestamp() RETURNING *""",
            p=data.project,
            e=data.email,
            t=digest(data.token.get_secret_value()),
        ).first()
        if not invitation:
            deny()
        sql(c, "SELECT pg_advisory_xact_lock(hashtext(:e))", e=data.email)
        account = authenticate(c, data, create=True)
        sql(
            c,
            "INSERT INTO qm_members VALUES(:p,:u,:l,:a)",
            p=data.project,
            u=account,
            l=invitation.level,
            a=invitation.admin,
        )
        audit(c, data.project, account, "activate", account)
    return {"ok": True}


@router.post("/login")
def login(data: Credentials, request: Request, response: Response):
    throttle(data.email)
    token = secrets.token_urlsafe(32)
    with engine.begin() as c:
        account = authenticate(c, data)
        lock(c, data.project)
        if not sql(
            c,
            "SELECT 1 FROM qm_members WHERE project=:p AND account=:u",
            p=data.project,
            u=account,
        ).first():
            deny()
        sql(
            c,
            "DELETE FROM qm_sessions WHERE token=:t OR expires<now()",
            t=digest(request.cookies.get(COOKIE, "")),
        )
        sql(
            c,
            "INSERT INTO qm_sessions VALUES(:t,:p,:u,now()+interval '8 hours',now())",
            t=digest(token),
            p=data.project,
            u=account,
        )
        audit(c, data.project, account, "login", account)
    response.set_cookie(
        COOKIE, token, secure=True, httponly=True, samesite="strict", path="/"
    )
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    with engine.begin() as c:
        user = principal(c, request)
        sql(
            c,
            "DELETE FROM qm_sessions WHERE token=:t",
            t=digest(request.cookies[COOKIE]),
        )
        audit(c, user["project"], user["account"], "logout", user["account"])
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    user = request.state.user
    return {**user, "effective_level": effective_level(user)}


@router.get("/members")
def members(request: Request):
    with engine.begin() as c:
        return [
            {**r, "effective_level": effective_level(r)}
            for r in sql(
                c,
                """SELECT email,level,admin FROM qm_members
          JOIN qm_accounts ON id=account WHERE project=:p ORDER BY email""",
                p=request.state.user["project"],
            ).mappings()
        ]


@router.post("/invite")
@router.post("/grant")
def manage(data: Grant, request: Request):
    p = request.state.user["project"]
    with engine.begin() as c:
        lock(c, p)
        admin = principal(c, request)
        if not admin["admin"]:
            deny(403)
        target = sql(
            c,
            """SELECT account FROM qm_members JOIN qm_accounts ON id=account
          WHERE project=:p AND email=:e""",
            p=p,
            e=data.email,
        ).scalar()
        if target == admin["account"]:
            deny(403)
        if request.scope["route"].path.endswith("/invite"):
            if target:
                deny(409)
            return invite(c, p, admin["account"], data)
        if not target and (data.level or data.admin):
            deny(404)
        sql(
            c,
            "DELETE FROM qm_invites WHERE project=:p AND (email=:e OR issuer=:u)",
            p=p,
            e=data.email,
            u=target,
        )
        sql(c, "DELETE FROM qm_members WHERE project=:p AND account=:u", p=p, u=target)
        if data.level or data.admin:
            sql(
                c,
                "INSERT INTO qm_members VALUES(:p,:u,:l,:a)",
                p=p,
                u=target,
                l=data.level,
                a=data.admin,
            )
        audit(
            c,
            p,
            admin["account"],
            f"grant.{data.level}.{data.admin}",
            target or digest(data.email),
        )
    return {"ok": True}
