import secrets
from uuid import uuid4

from fastapi.testclient import TestClient
from app.main import app
from app.access import engine, sql, invite as pending, Grant, POLICY, COOKIE, digest
from app.qa_delivery import deliver


def invite(c, p, issuer, data):
    pending(c, p, issuer, data)
    return {"token": deliver(c, p, data.email)}


def test_access(monkeypatch):
    origin = "https://localhost:13136"
    monkeypatch.setenv("QM_ORIGIN", origin)
    headers = {"Origin": origin, "X-QM-Request": "1"}

    def client():
        return TestClient(app, base_url=origin, headers=headers)

    with engine.begin() as c:
        assert sql(c, "SELECT current_database()").scalar() == "qualitymind_test"
        p, q, r, org = [uuid4() for _ in range(4)]
        for project in (p, q, r):
            sql(
                c,
                "INSERT INTO qm_projects VALUES(:p,:o)",
                p=project,
                o=org if project != r else uuid4(),
            )

    def join(project, level, admin=False):
        email = uuid4().hex + "@example.invalid"
        data = dict(project=str(project), email=email, password=secrets.token_urlsafe())
        with engine.begin() as c:
            token = invite(
                c, project, None, Grant(email=email, level=level, admin=admin)
            )["token"]
        user = client()
        activation = dict(data, token=token)
        assert user.post("/access/activate", json=activation).status_code == 200
        assert user.post("/access/activate", json=activation).status_code == 401
        response = user.post("/access/login", json=data)
        assert response.status_code == 200
        assert all(
            flag in response.headers["set-cookie"]
            for flag in ("Secure", "HttpOnly", "SameSite=strict")
        )
        return user, data

    admin, ad = join(p, 0, True)
    reader, rd = join(p, 1)
    writer, _ = join(p, 2)
    # The inviter cannot obtain a code. Only an independent operator can deliver it.
    delegated = dict(email=uuid4().hex + "@example.invalid", level=0, admin=True)
    assert admin.post("/access/invite", json=delegated).json() == {
        "pending": True,
        "project": str(p),
    }
    credentials = dict(
        project=str(p), email=delegated["email"], password=secrets.token_urlsafe()
    )
    with engine.begin() as c:
        private = deliver(c, p, delegated["email"])
    other = client()
    assert (
        other.post(
            "/access/activate", json=dict(credentials, token=private)
        ).status_code
        == 200
    )
    assert other.post("/access/login", json=credentials).status_code == 200
    assert other.get("/access/members").status_code == 200
    assert other.get("/api/v1/requirements").status_code == 200
    waiting = dict(email=uuid4().hex + "@example.invalid", level=1, admin=False)
    assert other.post("/access/invite", json=waiting).json()["pending"]
    with engine.begin() as c:
        stale = deliver(c, p, waiting["email"])
    assert (
        admin.post("/access/grant", json=dict(delegated, admin=False)).status_code
        == 200
    )
    assert other.get("/access/me").status_code == 401
    assert other.get("/api/v1/requirements").status_code == 401
    assert other.post("/access/login", json=credentials).status_code == 401
    assert (
        client()
        .post(
            "/access/activate",
            json=dict(credentials, email=waiting["email"], token=stale),
        )
        .status_code
        == 401
    )
    lead, _ = join(p, 3)
    path = "/api/v1/requirements"
    assert client().get(path).status_code == 401
    assert admin.get(path).status_code == 200
    assert admin.get("/access/me").json()["level"] == 0
    assert admin.get("/access/me").json()["effective_level"] == 1
    assert reader.post(path, json={}).status_code == 403
    assert lead.get("/access/members").status_code == 403
    assert (
        writer.post(
            path, headers={"Origin": "https://example.invalid"}, json={}
        ).status_code
        == 403
    )
    result = writer.post(
        path,
        json={
            "title": "Synthetic access",
            "description": "Synthetic requirement for project isolation.",
        },
    )
    assert result.status_code == 201
    detail = path + "/" + result.json()["id"]
    assert reader.get(detail).status_code == 200
    assert admin.get(detail).json()["id"] == result.json()["id"]
    assert result.json()["id"] in [
        item["id"] for item in admin.get(path).json()["items"]
    ]
    releases = "/api/v1/releases"
    release = writer.post(releases, json={"name": "Synthetic review", "version": "1.0"})
    assert release.status_code == 201
    release_id = release.json()["id"]
    readiness = f"{releases}/{release_id}/readiness"
    assert release_id in [item["id"] for item in admin.get(releases).json()]
    assert admin.get(readiness).status_code == 200

    # A new session after revocation keeps the independently assigned Contributor role.
    combined, combined_credentials = join(p, 2, True)
    assert combined.get("/access/me").json()["effective_level"] == 2
    assert (
        admin.post(
            "/access/grant",
            json=dict(email=combined_credentials["email"], level=2, admin=False),
        ).status_code
        == 200
    )
    assert combined.get(detail).status_code == 401
    assert combined.post("/access/login", json=combined_credentials).status_code == 200
    assert combined.get(detail).status_code == 200
    assert combined.get("/access/members").status_code == 403
    assert combined.get("/access/me").json()["effective_level"] == 2
    for foreign in (q, r):
        outsider, _ = join(foreign, 0, True)
        assert outsider.get(releases).json() == []
        assert outsider.get(readiness).status_code == 404
        assert outsider.get(detail).status_code == 404
        assert outsider.get(path).json()["items"] == []
    transition = f"/api/v1/releases/{uuid4()}/challenges/{uuid4()}/transitions"
    assert writer.post(transition, json={}).status_code == 403
    assert lead.post(transition, json={}).status_code == 422
    # Deny every domain operation before validation or business side effects.
    import re

    for key, minimum in POLICY.items():
        method, template = key.split()
        url = re.sub(r"{[^}]+}", str(uuid4()), template)
        if minimum > 1:
            assert admin.request(method, url).status_code == 403, key
            assert reader.request(method, url).status_code == 403, key
    with engine.begin() as c:
        legacy = uuid4()
        sql(
            c,
            "INSERT INTO requirements(id,title,description) VALUES(:id,'Legacy','Unassigned')",
            id=legacy,
        )
        assert sql(
            c, "SELECT actor FROM qm_audit WHERE object_id=:id", id=result.json()["id"]
        ).scalar()
    assert lead.get(path + "/" + str(legacy)).status_code == 404
    email = uuid4().hex + "@example.invalid"
    grant = dict(email=email, level=1, admin=False)
    issued = admin.post("/access/invite", json=grant)
    assert issued.json() == {"pending": True, "project": str(p)}
    attempt = dict(
        project=str(p),
        email=email,
        password=secrets.token_urlsafe(),
        token=secrets.token_urlsafe(32),
    )
    assert admin.post("/access/activate", json=attempt).status_code == 401
    with engine.begin() as c:
        first = deliver(c, p, email)
    assert (
        client()
        .post("/access/activate", json=dict(attempt, project=str(q), token=first))
        .status_code
        == 401
    )
    issued = admin.post("/access/invite", json=grant)
    assert issued.json() == {"pending": True, "project": str(p)}
    attempt = dict(
        project=str(p),
        email=email,
        password=secrets.token_urlsafe(),
        token=secrets.token_urlsafe(32),
    )
    assert admin.post("/access/activate", json=attempt).status_code == 401
    with engine.begin() as c:
        second = deliver(c, p, email)
    assert (
        client()
        .post("/access/activate", json=dict(attempt, project=str(q), token=second))
        .status_code
        == 401
    )
    activation = dict(
        project=str(p), email=email, password=secrets.token_urlsafe(), token=first
    )
    assert client().post("/access/activate", json=activation).status_code == 401
    assert admin.post("/access/grant", json=dict(grant, level=0)).status_code == 200
    assert (
        client()
        .post("/access/activate", json=dict(activation, token=second))
        .status_code
        == 401
    )
    with engine.begin() as c:
        token = invite(c, q, None, Grant(email=rd["email"], level=1, admin=False))[
            "token"
        ]
    existing = dict(rd, project=str(q), token=token)
    assert (
        client()
        .post("/access/activate", json=dict(existing, password=secrets.token_urlsafe()))
        .status_code
        == 401
    )
    assert client().post("/access/activate", json=existing).status_code == 200
    sibling = client()
    assert (
        sibling.post("/access/login", json=dict(rd, project=str(q))).status_code == 200
    )
    assert (
        admin.post(
            "/access/grant", json=dict(email=ad["email"], level=3, admin=True)
        ).status_code
        == 403
    )
    assert (
        admin.post(
            "/access/grant", json=dict(email=rd["email"], level=0, admin=False)
        ).status_code
        == 200
    )
    assert sibling.get(path).status_code == 200
    assert reader.get(detail).status_code == 401
    assert writer.post("/access/logout").status_code == 200
    assert writer.get(detail).status_code == 401
    with engine.begin() as c:
        sql(
            c,
            "UPDATE qm_sessions SET touched=now()-interval '31 minutes' WHERE token=:t",
            t=digest(lead.cookies[COOKIE]),
        )
    assert lead.get(detail).status_code == 401
    assert set(POLICY) == {
        m.upper() + " " + k
        for k, v in app.openapi()["paths"].items()
        if k.startswith("/api/")
        for m in v
    }
    with engine.begin() as c:
        sql(
            c,
            "UPDATE qm_sessions SET expires=now()-interval '1 second' WHERE token=:t",
            t=digest(sibling.cookies[COOKIE]),
        )
        expired = invite(c, p, None, Grant(**grant))["token"]
        sql(
            c,
            "UPDATE qm_invites SET expires=now()-interval '1 second' WHERE token=:t",
            t=digest(expired),
        )
    assert sibling.get(path).status_code == 401
    assert (
        client()
        .post("/access/activate", json=dict(activation, token=expired))
        .status_code
        == 401
    )
    anonymous = client()
    for key in POLICY:
        method, template = key.split()
        assert (
            anonymous.request(
                method, re.sub(r"{[^}]+}", str(uuid4()), template)
            ).status_code
            == 401
        )
    assert anonymous.get("/openapi.json").status_code == 404
    assert (
        anonymous.post(
            "/access/login", json=ad, headers={"X-QM-Request": ""}
        ).status_code
        == 403
    )
    with engine.begin() as c:
        sql(c, "UPDATE qm_limits SET hits=12 WHERE bucket=:b", b=digest(email))
    assert anonymous.post("/access/activate", json=activation).status_code == 429
    from sqlalchemy.exc import IntegrityError
    import pytest

    # Even a valid parent UUID cannot be linked from a sibling project.
    with pytest.raises(IntegrityError) as failure:
        with engine.begin() as c:
            actor = sql(
                c, "SELECT account FROM qm_members WHERE project=:p LIMIT 1", p=q
            ).scalar()
            sql(c, "SELECT set_config('qm.actor',:a,true)", a=str(actor))
            sql(
                c,
                "INSERT INTO acceptance_criteria(id,project_id,requirement_id,content,position) VALUES(:id,:p,:r,'Synthetic',1)",
                id=uuid4(),
                p=q,
                r=result.json()["id"],
            )
    assert failure.value.orig.sqlstate == "23503"


def test_runtime_privileges(runtime_db):
    import pytest
    from sqlalchemy.exc import DBAPIError
    from app.runtime import verify

    with engine.connect() as c, pytest.raises(RuntimeError):
        verify(c)
    with runtime_db.connect() as c:
        verify(c)
        assert sql(c, "SELECT current_user").scalar() == "qm_runtime"
    for statement in (
        "CREATE ROLE unexpected_role",
        "CREATE TABLE public.unexpected(id int)",
        "ALTER TABLE requirements DISABLE ROW LEVEL SECURITY",
        "SELECT * FROM requirements",
        "SELECT * FROM qm_audit",
        "UPDATE qm_invites SET delivered=true",
    ):
        with runtime_db.connect() as c, pytest.raises(DBAPIError) as failure:
            sql(c, statement)
        assert failure.value.orig.sqlstate == "42501"
    with runtime_db.connect() as c:
        sql(c, "SET LOCAL ROLE qm_domain")
        assert sql(c, "SELECT count(*) FROM requirements").scalar() == 0
        sql(c, "SET LOCAL row_security=off")
        with pytest.raises(DBAPIError):
            sql(c, "SELECT * FROM requirements")
