"""Automatically classify tests by folder for targeted pytest execution.

Do not move database access into global fixtures; integration tests must
explicitly select the isolated PostgreSQL database before execution.
"""

import pytest


def pytest_collection_modifyitems(items):
    """Apply level markers while keeping test functions free of boilerplate."""
    for item in items:
        levels = {"unit", "api", "integration"}.intersection(item.path.parts)
        if len(levels) != 1:
            raise pytest.UsageError(
                f"Test outside a single level directory: {item.path}"
            )
        item.add_marker(getattr(pytest.mark, next(iter(levels))))


@pytest.fixture(scope="session")
def business_session():
    import secrets
    from uuid import uuid4
    from app.access import sql, digest
    from app.db import engine

    p, u, token = uuid4(), uuid4(), secrets.token_urlsafe(32)
    with engine.begin() as c:
        assert engine.url.host in ("localhost", "127.0.0.1")
        assert sql(c, "SELECT current_database()").scalar() == "qualitymind_test"
        sql(c, "INSERT INTO qm_projects VALUES(:p,:o)", p=p, o=uuid4())
        sql(
            c,
            "INSERT INTO qm_accounts VALUES(:u,:e,'!',true)",
            u=u,
            e=u.hex + "@example.invalid",
        )
        sql(c, "INSERT INTO qm_members VALUES(:p,:u,3,false)", p=p, u=u)
        sql(
            c,
            "INSERT INTO qm_sessions VALUES(:t,:p,:u,now()+interval '1 hour',now())",
            t=digest(token),
            p=p,
            u=u,
        )
    return p, u, token


@pytest.fixture(autouse=True)
def business_identity(request, monkeypatch):
    """Legacy business contracts use a synthetic Lead. Access tests own their identities."""
    suite = request.path.parent.name
    if suite == "integration":
        from app import access

        monkeypatch.setattr(access, "engine", request.getfixturevalue("runtime_db"))
    if (
        suite not in ("api", "integration")
        or request.path.name == "test_project_access.py"
    ):
        yield
        return
    from fastapi.testclient import TestClient
    from app import access
    from app.db import SessionLocal
    from sqlalchemy import event
    from uuid import uuid4

    origin = "https://localhost:13136"
    monkeypatch.setenv("QM_ORIGIN", origin)
    token = ""
    if suite == "api":
        monkeypatch.setattr(
            access,
            "resolve",
            lambda req: dict(project=uuid4(), account=uuid4(), level=3, admin=False),
        )
    else:
        p, u, token = request.getfixturevalue("business_session")

        def seed(session, transaction, connection):
            connection.exec_driver_sql("SET LOCAL ROLE qm_domain")
            access.sql(
                connection,
                "SELECT set_config('qm.project',:p,true), set_config('qm.actor',:a,true)",
                p=str(p),
                a=str(u),
            )

        event.listen(SessionLocal, "after_begin", seed)
    original = TestClient.send

    def send(self, req, **kwargs):
        req.headers.setdefault("Origin", origin)
        req.headers["X-QM-Request"] = "1"
        if token:
            req.headers["Cookie"] = access.COOKIE + "=" + token
        return original(self, req, **kwargs)

    monkeypatch.setattr(TestClient, "send", send)
    yield
    if suite == "integration":
        event.remove(SessionLocal, "after_begin", seed)


@pytest.fixture(scope="session")
def runtime_db():
    from app.qa_runtime import provision
    from app.db import engine
    from sqlalchemy import create_engine

    runtime = create_engine(provision(engine), hide_parameters=True)
    yield runtime
    runtime.dispose()
