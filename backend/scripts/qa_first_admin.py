"""Disposable QA preparation, one-use private delivery and pre-web retirement."""
import os
from pathlib import Path
import secrets
import sys

import psycopg
from psycopg import sql

from app.access import Identity, digest
from app.qa_delivery import private_terminal, recipient

SOCKET = "/var/run/postgresql"
DATABASE = "qualitymind_test"
PORT = 55138
OPERATOR = "qm_first_admin"


def connect(role):
    if os.environ.get("APP_ENV") != "qa":
        raise RuntimeError("Private QA only")
    return psycopg.connect(
        host=SOCKET, port=PORT, dbname=DATABASE, user=role, connect_timeout=5,
        options="-csearch_path=pg_catalog",
    )


def verify(connection, role, cluster):
    row = connection.execute("""
        SELECT current_database(), session_user, current_user, system_identifier::text,
               current_setting('port'), current_setting('listen_addresses'), inet_client_addr(),
               current_setting('server_version_num')::int / 10000
        FROM pg_control_system()
    """).fetchone()
    if row != (DATABASE, role, role, cluster, str(PORT), "", None, 17):
        raise RuntimeError("Unexpected isolated QA cluster")


def prepare(cluster, address):
    email = Identity(email=address).email
    if not email.endswith("@example.invalid"):
        raise ValueError("Synthetic recipient required")
    with connect("postgres") as db:
        verify(db, "postgres", cluster)
        if db.execute("SELECT version_num FROM public.alembic_version").fetchall() != [
            ("f136a0000002",)
        ]:
            raise RuntimeError("Unexpected migration revision")
        # Reject fallback authentication, even on the private socket.
        unsafe = db.execute("""
            SELECT 1 FROM pg_hba_file_rules
            WHERE error IS NOT NULL OR (type='local' AND auth_method NOT IN ('peer','reject'))
        """).fetchone()
        if unsafe:
            raise RuntimeError("Peer authentication required")
        # Only a newly migrated instance, before the runtime password is provisioned.
        fresh = db.execute("""
            SELECT rolcanlogin AND rolpassword IS NULL AND NOT EXISTS (
                SELECT FROM pg_stat_activity WHERE datname=current_database()
                  AND pid<>pg_backend_pid() AND backend_type='client backend'
            ) FROM pg_authid WHERE rolname='qm_runtime'
        """).fetchone()
        if fresh != (True,):
            raise RuntimeError("QA must be offline before runtime provisioning")
        for (name,) in db.execute("""
            SELECT tablename FROM pg_tables
            WHERE schemaname='public' AND tablename <> 'alembic_version' ORDER BY 1
        """):
            query = sql.SQL("SELECT 1 FROM public.{} LIMIT 1").format(sql.Identifier(name))
            if db.execute(query).fetchone():
                raise RuntimeError("Expected a fresh cluster")
        db.execute("ALTER ROLE qm_runtime NOLOGIN")
        db.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))
        if db.execute("""
            SELECT has_database_privilege('qm_first_admin',current_database(),'TEMP,CREATE')
                OR has_schema_privilege('qm_first_admin','public','CREATE')
        """).fetchone() != (False,):
            raise RuntimeError("Operator must have no object creation rights")
        db.execute(
            "INSERT INTO qa_first.binding(cluster_id,recipient) VALUES (%s,%s)",
            (cluster, email),
        )


def issue(cluster):
    private_terminal()
    email = recipient()
    # Generate locally. Neither the raw code nor a password enters SQL.
    with connect(OPERATOR) as db:
        verify(db, OPERATOR, cluster)
        code = secrets.token_urlsafe(32)
        project = db.execute(
            "SELECT qa_first.issue(%s,%s,%s)", (cluster, email, digest(code))
        ).fetchone()[0]
    # Exiting the connection context has committed successfully.
    print("Project ID:", project)
    print("Private invitation code:", code)


def retire(cluster):
    """Remove only the transient QA objects, before allowing runtime setup."""
    with connect("postgres") as db:
        verify(db, "postgres", cluster)
        binding = db.execute(
            "SELECT cluster_id, consumed FROM qa_first.binding FOR UPDATE"
        ).fetchone()
        if binding != (cluster, True):
            raise RuntimeError("No completed bootstrap for this cluster")
        if db.execute("SELECT version_num FROM public.alembic_version").fetchall() != [
            ("f136a0000002",)
        ]:
            raise RuntimeError("Unexpected retirement revision")
        if db.execute("SELECT 1 FROM pg_stat_activity WHERE usename=%s", (OPERATOR,)).fetchone():
            raise RuntimeError("Disconnect the private terminal first")
        db.execute("DROP FUNCTION qa_first.issue(text,text,text)")
        db.execute("DROP TABLE qa_first.binding")
        db.execute("DROP SCHEMA qa_first")
        for (table,) in db.execute("""
            SELECT tablename FROM pg_policies
            WHERE schemaname='public' AND policyname='qa_first_check'
              AND roles = ARRAY['qm_first_admin_owner']::name[]
        """):
            db.execute(sql.SQL("DROP POLICY qa_first_check ON public.{}").format(sql.Identifier(table)))
        db.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM qm_first_admin_owner")
        db.execute("REVOKE USAGE ON SCHEMA public FROM qm_first_admin_owner")
        db.execute("DROP ROLE qm_first_admin, qm_first_admin_owner")
        db.execute("ALTER ROLE qm_runtime LOGIN")


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("prepare", "issue", "retire"):
        raise SystemExit("Choose prepare, issue or retire")
    cluster = os.environ["QA_DISPOSABLE_CLUSTER_ID"]
    if sys.argv[1] == "prepare":
        prepare(cluster, os.environ["QA_SYNTHETIC_RECIPIENT"])
    elif sys.argv[1] == "retire":
        retire(cluster)
    else:
        issue(cluster)
        input("Hand over privately. Press Enter to close this terminal. ")


if __name__ == "__main__":
    main()
