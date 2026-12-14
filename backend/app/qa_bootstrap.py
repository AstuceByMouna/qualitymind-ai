"""Local operator only. Deliver the single-use output privately."""

import os
from app.qa_delivery import deliver, private_terminal, recipient
from uuid import uuid4

from app.access import Grant, engine, invite, sql


def bootstrap(email):
    if (
        os.getenv("APP_ENV") != "qa"
        or engine.url.host != "127.0.0.1"
        or engine.url.port != 55136
    ):
        raise RuntimeError("Dedicated QA instance required")
    with engine.begin() as c:
        if tuple(sql(c, "SELECT current_database(),current_user").one()) != (
            "qualitymind_test",
            "qm136",
        ):
            raise RuntimeError("Unexpected database")
        return _initialize_empty_project(c, email)


def _initialize_empty_project(c, email):
    sql(c, "LOCK TABLE qm_projects IN EXCLUSIVE MODE")
    from sqlalchemy import inspect

    for table in inspect(c).get_table_names():
        if (
            table != "alembic_version"
            and sql(
                c,
                "SELECT 1 FROM "
                + c.dialect.identifier_preparer.quote(table)
                + " LIMIT 1",
            ).first()
        ):
            raise RuntimeError("Instance must be empty")
    p = uuid4()
    sql(c, "INSERT INTO qm_projects VALUES(:p,:o)", p=p, o=uuid4())
    invite(c, p, None, Grant(email=email, level=0, admin=True))
    return {"project": p, "token": deliver(c, p, email)}


if __name__ == "__main__":
    private_terminal()
    result = bootstrap(recipient())
    print("Project ID:", result["project"])
    print("Private invitation code:", result["token"])
