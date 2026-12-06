
"""PostgreSQL database configuration."""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Request
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if not os.getenv("DATABASE_URL"):
    load_dotenv(PROJECT_ROOT / ".env")

database_url_value = os.getenv("DATABASE_URL")

if database_url_value:
    database_url = make_url(database_url_value)

    # Use the psycopg v3 driver.
    if database_url.drivername == "postgresql":
        database_url = database_url.set(
            drivername="postgresql+psycopg"
        )
else:
    password = os.getenv("POSTGRES_PASSWORD")

    if not password:
        raise RuntimeError(
            "DATABASE_URL or POSTGRES_PASSWORD must be configured"
        )

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "qualitymind"),
        password=password,
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database="qualitymind",
    )

# Allows integration tests to select their isolated database.
database_name = os.getenv("POSTGRES_DB")

if database_name:
    database_url = database_url.set(database=database_name)

engine = create_engine(database_url, pool_pre_ping=True, hide_parameters=True)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
)


def scope_session(db, user):
    db.info["actor"] = str(user["account"])

    @event.listens_for(db, "after_begin")
    def scope(session, transaction, connection):
        connection.exec_driver_sql("SET LOCAL ROLE qm_domain")
        connection.execute(text("SELECT set_config('qm.project',:p,true), set_config('qm.actor',:a,true)"),
                           {"p": str(user["project"]), "a": str(user["account"])})


def get_db(request: Request):
    from app import access
    with SessionLocal(bind=access.engine) as db:
        scope_session(db, request.state.user)
        yield db
