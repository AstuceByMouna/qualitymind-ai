"""One-use QA-170 review candidate. Run only in a private operator terminal."""
from datetime import datetime, timezone
import os

from sqlalchemy import inspect

from app.access import engine, sql
from app.qa_bootstrap import _initialize_empty_project
from app.qa_delivery import private_terminal, recipient

# Independent observations of the accepted Docker run. A replacement needs review.
CLUSTER_FINGERPRINT = "2aa6dc84e19730fc9ed1c250cff68406d627f4d98f44c9fbb57244ade94d4236"
CUTOFF = datetime(2026, 12, 14, 18, 10, tzinfo=timezone.utc)


def check_url(url):
    if (
        os.environ.get("APP_ENV") != "qa"
        or url.drivername != "postgresql+psycopg"
        or url.host != "127.0.0.1"
        or url.port != 55138
        or url.database != "qualitymind_test"
        or url.username != "postgres"
        or url.query
    ):
        raise RuntimeError("Unexpected QA-170 operator target")


def check_server(c):
    identity = sql(c, """
        SELECT current_database(), session_user, current_user, current_schema(),
               host(inet_server_addr()), inet_server_port(),
               encode(sha256(convert_to(system_identifier::text, 'UTF8')), 'hex')
        FROM pg_catalog.pg_control_system()
    """).one()
    if tuple(identity) != (
        "qualitymind_test", "postgres", "postgres", "public",
        "127.0.0.1", 55138, CLUSTER_FINGERPRINT,
    ):
        raise RuntimeError("Unexpected QA-170 database identity")
    revisions = sql(c, "SELECT version_num FROM public.alembic_version").scalars().all()
    if revisions != ["f136a0000002"]:
        raise RuntimeError("Unexpected QA-170 migration revision")
    check_window(c)


def check_window(c):
    if sql(c, "SELECT clock_timestamp()").scalar_one() >= CUTOFF:
        raise RuntimeError("QA-170 operator window closed")


def main():
    private_terminal()
    check_url(engine.url)
    if datetime.now(timezone.utc) >= CUTOFF:
        raise RuntimeError("QA-170 operator window closed")
    email = recipient()
    with engine.begin() as c:
        sql(c, "SET LOCAL search_path = public, pg_catalog")
        check_server(c)
        sql(c, "SET LOCAL lock_timeout = '3s'")
        # Freeze application tables through the stock empty-instance check and commit.
        tables = inspect(c).get_table_names(schema="public")
        quote = c.dialect.identifier_preparer.quote
        for table in sorted(tables):
            sql(c, "LOCK TABLE public." + quote(table) + " IN SHARE ROW EXCLUSIVE MODE")
        result = _initialize_empty_project(c, email)
        check_window(c)
    print("Project ID:", result["project"])
    print("Private invitation code:", result["token"])


if __name__ == "__main__":
    main()
