"""Operator-side isolated runtime provisioning. Never run inside the web server."""

import os
import secrets
import sys

from sqlalchemy import text


def provision(engine):
    if engine.url.host not in ("127.0.0.1", "localhost"):
        raise RuntimeError("Loopback QA required")
    password = os.environ.get("QM_RUNTIME_PASSWORD") or secrets.token_urlsafe(48)
    with engine.begin() as c:
        identity = tuple(
            c.execute(text("select current_database(),current_user")).one()
        )
        if (engine.url.port or 5432, *identity) not in (
            (55138, "qualitymind_test", "qm136"),  # Separate technical test instance
            (55136, "qualitymind_test", "qm136"),
            (5432, "qualitymind_test", "qualitymind"),
            (5433, "qualitymind_qa", "qualitymind_qa"),
        ):
            raise RuntimeError("Unexpected QA identity")
        # libpq computes SCRAM locally. Never interpolate plaintext into SQL.
        pg = c.connection.driver_connection.pgconn
        verifier = pg.encrypt_password(
            password.encode(), b"qm_runtime", b"scram-sha-256"
        ).decode()
        from psycopg import sql

        c.connection.driver_connection.execute(
            sql.SQL("ALTER ROLE qm_runtime PASSWORD {}").format(sql.Literal(verifier))
        )
    return engine.url.set(username="qm_runtime", password=password)


if __name__ == "__main__":
    from app.db import engine

    url = provision(engine)
    env = {
        k: v
        for k, v in os.environ.items()
        if "POSTGRES" not in k
        and k not in ("DATABASE_URL", "QM_RUNTIME_PASSWORD", "PGPASSWORD")
    }
    env["DATABASE_URL"] = url.render_as_string(hide_password=False)
    os.execve(sys.executable, [sys.executable, "-m", "uvicorn", *sys.argv[1:]], env)
