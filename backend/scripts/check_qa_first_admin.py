"""Standalone regression for an empty, socket-only, disposable PostgreSQL 17 lab."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
import os
import multiprocessing
import secrets
import time
from unittest.mock import patch

import psycopg

from fastapi import HTTPException
from sqlalchemy import create_engine

from app import access
from app.access import digest
from scripts import qa_first_admin as qa

ADDRESS = "operator-test@example.invalid"
CLUSTER = os.environ["QA_DISPOSABLE_CLUSTER_ID"]


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def admin(statement):
    with qa.connect("postgres") as db:
        qa.verify(db, "postgres", CLUSTER)
        result = db.execute(statement)
        if result.description:
            return result.fetchall()


def refused(operation, reason, error=psycopg.errors.RaiseException):
    with redirect_stdout(StringIO()) as output:
        try:
            operation()
        except error:
            require(not output.getvalue(), "Private output on failure")
        else:
            raise AssertionError(reason)
    print("PASS", reason)


def drop_to_operator(ready):
    os.setgroups([])
    os.setgid(65534)
    os.setuid(65534)
    ready.wait(timeout=45)


def operator_attempt(cluster=CLUSTER, address=ADDRESS, confirmation="CONFIRM"):
    with (patch("sys.stdin.isatty", return_value=True),
          patch("sys.stdout.isatty", return_value=True),
          patch("builtins.input", side_effect=[address, confirmation])):
        qa.issue(cluster)


def state():
    return admin("""
        SELECT consumed, (SELECT count(*) FROM public.qm_projects),
               (SELECT count(*) FROM public.qm_invites), (SELECT count(*) FROM public.qm_audit)
        FROM qa_first.binding
    """)


def check_permissions():
    with qa.connect(qa.OPERATOR) as db:
        qa.verify(db, qa.OPERATOR, CLUSTER)
        flags = db.execute("""
            SELECT rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole OR rolreplication
                OR EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid)
                OR has_schema_privilege('public','CREATE')
                OR has_database_privilege(current_database(),'CREATE,TEMP')
                OR EXISTS (
                    SELECT FROM pg_class WHERE relnamespace IN ('public'::regnamespace,
                        'qa_first'::regnamespace) AND relkind IN ('r','p') AND
                        has_table_privilege(oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,MAINTAIN')
                ) FROM pg_roles WHERE rolname=current_user
        """).fetchone()
        require(flags == (False,), "Excess operator privilege")
        require(db.execute("""
            SELECT has_function_privilege('qm_runtime','qa_first.issue(text,text,text)','EXECUTE')
        """).fetchone() == (False,), "Runtime can execute")
    for query in ("SELECT * FROM public.qm_accounts", "DELETE FROM public.qm_invites",
                  "SET ROLE qm_first_admin_owner", "UPDATE qa_first.binding SET consumed=false"):
        def attempt():
            with qa.connect(qa.OPERATOR) as db:
                db.execute(query)
        refused(attempt, "forbidden direct operation", psycopg.errors.InsufficientPrivilege)


def check_operator_denials():
    refused(lambda: psycopg.connect(host=qa.SOCKET, port=qa.PORT, dbname="postgres",
                                   user=qa.OPERATOR, connect_timeout=5),
            "operator cannot access another database", psycopg.OperationalError)
    refused(lambda: qa.connect("postgres"), "operator cannot log in as migrator",
            psycopg.OperationalError)
    refused(lambda: operator_attempt("wrong"), "wrong cluster", RuntimeError)
    refused(lambda: operator_attempt(CLUSTER, "other@example.invalid"), "wrong recipient")
    with patch.dict(os.environ, APP_ENV="production"):
        refused(operator_attempt, "non-QA execution", RuntimeError)
    with patch("sys.stdin.isatty", return_value=False):
        refused(lambda: qa.issue(CLUSTER), "noninteractive terminal", SystemExit)
    refused(lambda: operator_attempt(confirmation="CANCEL"), "recipient confirmation cancelled",
            SystemExit)


def check_denials(pool):
    refused(lambda: qa.retire(CLUSTER), "retire before commit", RuntimeError)
    require(admin("SELECT rolcanlogin FROM pg_roles WHERE rolname='qm_runtime'") == [(False,)],
            "Runtime available before retirement")
    admin("UPDATE public.alembic_version SET version_num='unexpected'")
    pool.submit(refused, operator_attempt, "revision mismatch").result()
    admin("UPDATE public.alembic_version SET version_num='f136a0000002'")
    admin("UPDATE qa_first.binding SET expires=clock_timestamp()")
    pool.submit(refused, operator_attempt, "expired binding").result()
    admin("UPDATE qa_first.binding SET expires=clock_timestamp()+interval '2 minutes'")
    admin("INSERT INTO public.requirements(id,title,description) VALUES(gen_random_uuid(),'QA','fixture')")
    with qa.connect("postgres") as db:
        db.execute("SET LOCAL ROLE qm_domain")
        require(db.execute("SELECT count(*) FROM public.requirements").fetchone() == (0,),
                "RLS fixture must be invisible")
    pool.submit(refused, operator_attempt, "quarantined RLS row").result()
    admin("DELETE FROM public.requirements WHERE project_id IS NULL AND title='QA'")
    require(state() == [(False, 0, 0, 0)], "Unexpected state after denial")


def check_rollback(pool):
    # Fail at transaction commit, after the function has returned a project ID.
    admin("""
        CREATE FUNCTION qa_first.reject_commit() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'test commit failure'; END $$;
        CREATE CONSTRAINT TRIGGER fail_commit AFTER INSERT ON public.qm_audit
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION qa_first.reject_commit()
    """)
    pool.submit(refused, operator_attempt, "late rollback emits nothing").result()
    require(state() == [(False, 0, 0, 0)], "Partial state after rollback")
    admin("DROP TRIGGER fail_commit ON public.qm_audit; DROP FUNCTION qa_first.reject_commit()")


def contender():
    with redirect_stdout(StringIO()) as output:
        try:
            operator_attempt()
        except psycopg.errors.RaiseException:
            require(not output.getvalue(), "Losing contender printed a code")
            return None
    return output.getvalue().splitlines()


def check_race(pool):
    # Hold the binding until both independent database sessions are waiting.
    with qa.connect("postgres") as blocker:
        blocker.execute("SELECT singleton FROM qa_first.binding FOR UPDATE")
        attempts = [pool.submit(contender) for _ in range(2)]
        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline:
            waiting = admin("""
                SELECT count(*) FROM pg_stat_activity
                WHERE usename='qm_first_admin' AND wait_event_type='Lock'
            """)
            if waiting == [(2,)]:
                break
            time.sleep(0.02)
        else:
            raise AssertionError("Two contenders did not reach the lock")
    winners = [result for task in attempts if (result := task.result()) is not None]
    require(len(winners) == 1, "Race must have one winner")
    lines = winners[0]
    require(len(lines) == 2 and lines[0].startswith("Project ID: ")
            and lines[1].startswith("Private invitation code: "), "Unexpected private output")
    project = lines[0].split()[-1]
    token = lines[1].split()[-1]
    require(len(token) == 43, "Invalid token length")
    row = admin("SELECT project::text,token,email,level,admin,issuer,delivered FROM public.qm_invites")
    require(row == [(project, digest(token), ADDRESS, 0, True, None, True)], "Grant mismatch")
    require(state() == [(True, 1, 1, 2)], "Race failed")
    audit = admin("SELECT action,object_id FROM public.qm_audit ORDER BY action")
    require(audit == [("invite.0.True", digest(ADDRESS)),
                      ("operator.delivery.0.True", digest(ADDRESS))], "Audit mismatch")
    pool.submit(refused, operator_attempt, "replay after successful commit").result()
    print("PASS one winner, digest-only storage, admin level zero and two audit events")
    return project, token


def check_activation(project, token):
    engine = create_engine(
        "postgresql+psycopg://qm_runtime@/qualitymind_test?host=/var/run/postgresql&port=55138",
        hide_parameters=True,
    )
    data = access.Activation(project=project, email=ADDRESS, token=token,
                             password=secrets.token_urlsafe(32))
    with patch.object(access, "engine", engine):
        require(access.activate(data) == {"ok": True}, "Activation failed")
        try:
            access.activate(data)
        except HTTPException as error:
            require(error.status_code == 401, "Unexpected replay status")
        else:
            raise AssertionError("Invitation replay accepted")
    engine.dispose()
    require(admin("SELECT level,admin FROM public.qm_members") == [(0, True)],
            "Assigned membership changed")
    require(admin("SELECT count(*) FROM public.qm_invites") == [(0,)], "Invite still present")
    print("PASS runtime activation, assigned admin-only membership and replay refusal")


def main():
    if os.environ.get("QA_TEST_DISPOSABLE") != "one-use-lab":
        raise RuntimeError("Requires a dedicated disposable lab")
    require(admin("SELECT count(*) FROM public.qm_projects") == [(0,)], "Nonempty lab")
    refused(lambda: qa.prepare("wrong", ADDRESS), "wrong migration target", RuntimeError)
    refused(lambda: qa.prepare(CLUSTER, "someone@example.com"), "real recipient", ValueError)
    qa.prepare(CLUSTER, ADDRESS)
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(2, mp_context=context, initializer=drop_to_operator,
                             initargs=(context.Barrier(2),)) as pool:
        permissions = pool.submit(check_permissions)
        denials = pool.submit(check_operator_denials)
        permissions.result()
        denials.result()
        check_denials(pool)
        check_rollback(pool)
        project, token = check_race(pool)
    qa.retire(CLUSTER)
    require(admin("""
        SELECT NOT EXISTS (SELECT FROM pg_roles WHERE rolname IN
                           ('qm_first_admin','qm_first_admin_owner')),
               to_regnamespace('qa_first') IS NULL,
               NOT EXISTS (SELECT FROM pg_policies WHERE policyname='qa_first_check'),
               (SELECT rolcanlogin FROM pg_roles WHERE rolname='qm_runtime')
    """) == [(True, True, True, True)], "Retirement failed")
    print("PASS capability retired before web startup")
    check_activation(project, token)
    # The parent compares this fingerprint with candidates from both captured streams.
    print("Log check fingerprint", digest("lab:" + token))


if __name__ == "__main__":
    main()
