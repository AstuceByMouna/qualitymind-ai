import secrets
from uuid import uuid4

from fastapi.testclient import TestClient
from app.main import app
from app.access import engine, sql, invite, Grant, POLICY, COOKIE, digest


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
    lead, _ = join(p, 3)
    path = "/api/v1/requirements"
    assert client().get(path).status_code == 401
    assert admin.get(path).status_code == 403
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
    for foreign in (q, r):
        outsider, _ = join(foreign, 3)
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
        assert admin.request(method, url).status_code == 403, key
        if minimum > 1:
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
    first = admin.post("/access/invite", json=grant).json()["token"]
    second = admin.post("/access/invite", json=grant).json()["token"]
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
