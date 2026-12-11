"""Ephemeral authenticated business fixtures for fresh GitHub Actions services."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
from uuid import uuid4

from sqlalchemy import create_engine, text


def scope(conn):
    conn.exec_driver_sql("SET LOCAL ROLE qm_domain")
    conn.execute(
        text("SELECT set_config('qm.project',:p,true), set_config('qm.actor',:u,true)"),
        dict(p=os.environ["QM_PROJECT"], u=os.environ["QM_ACTOR"]),
    )


def main():
    if os.getenv("GITHUB_ACTIONS") != "true":
        raise SystemExit("CI only")
    postman = sys.argv[1:] == ["postman"]
    if postman:
        from app.db import engine

        expected = ("qualitymind_test", "qualitymind")
    else:
        from qa_env import get_environment, check_database

        env = get_environment()
        check_database(env)
        engine = create_engine(env["DATABASE_URL"], hide_parameters=True)
        expected = ("qualitymind_qa", "qualitymind_qa")
    token = secrets.token_urlsafe(32)
    print("::add-mask::" + token)
    p, u = uuid4(), uuid4()
    with engine.begin() as c:
        if (
            engine.url.host not in ("127.0.0.1", "localhost")
            or tuple(c.execute(text("select current_database(),current_user")).one())
            != expected
            or c.execute(text("select 1 from qm_projects")).first()
        ):
            raise SystemExit("Fresh isolated CI database required")
        params = dict(
            p=p,
            u=u,
            o=uuid4(),
            e=u.hex + "@example.invalid",
            t=hashlib.sha256(token.encode()).hexdigest(),
        )
        for stmt in (
            "INSERT INTO qm_projects VALUES(:p,:o)",
            "INSERT INTO qm_accounts VALUES(:u,:e,'!',true)",
            "INSERT INTO qm_members VALUES(:p,:u,3,false)",
            "INSERT INTO qm_sessions VALUES(:t,:p,:u,now()+interval '1 hour',now())",
        ):
            c.execute(text(stmt), params)
        if not postman:
            admin_token = secrets.token_urlsafe(32)
            print("::add-mask::" + admin_token)
            dashboard = dict(
                p=uuid4(),
                o=uuid4(),
                u=uuid4(),
                member=uuid4(),
                t=hashlib.sha256(admin_token.encode()).hexdigest(),
            )
            for statement in (
                "INSERT INTO qm_projects VALUES(:p,:o)",
                "INSERT INTO qm_accounts VALUES(:u,'dashboard-admin@example.invalid','!',true)",
                "INSERT INTO qm_accounts VALUES(:member,'dashboard-reader@example.invalid','!',true)",
                "INSERT INTO qm_members VALUES(:p,:u,0,true),(:p,:member,1,false)",
                "INSERT INTO qm_sessions VALUES(:t,:p,:u,now()+interval '1 hour',now())",
            ):
                c.execute(text(statement), dashboard)
    origin = "https://127.0.0.1:3001"
    os.umask(0o077)
    state = Path(os.environ["RUNNER_TEMP"]) / "qm-state.json"
    if postman:
        collection = json.loads(
            Path("postman/qualitymind-requirements.postman_collection.json").read_text()
        )

        def prepare(items):
            for item in items:
                if "item" in item:
                    prepare(item["item"])
                else:
                    headers = item["request"].setdefault("header", [])
                    for key, value in [
                        ("Origin", origin),
                        ("X-QM-Request", "1"),
                        ("Cookie", "__Host-qm=" + token),
                    ]:
                        headers.append(dict(key=key, value=value))

        prepare(collection["item"])
        state.write_text(json.dumps(collection))
    else:
        state.write_text(
            json.dumps(
                dict(
                    origins=[],
                    cookies=[
                        dict(
                            name="__Host-qm",
                            value=token,
                            domain="127.0.0.1",
                            path="/",
                            secure=True,
                            httpOnly=True,
                            sameSite="Strict",
                            expires=-1,
                        )
                    ],
                )
            )
        )
        admin_state = state.with_name("qm-dashboard.json")
        contents = json.loads(state.read_text())
        contents["cookies"][0]["value"] = admin_token
        admin_state.write_text(json.dumps(contents))
    with open(os.environ["GITHUB_ENV"], "a") as f:
        if not postman:
            print(f"QM_DASHBOARD_STATE={admin_state}", file=f)
        print(
            f"QM_STATE={state}\nQM_PROJECT={p}\nQM_ACTOR={u}\nQM_ORIGIN={origin}",
            file=f,
        )


if __name__ == "__main__":
    main()
