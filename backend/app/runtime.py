"""Fail closed on privileged database connections."""

from sqlalchemy import text


def verify(connection):
    safe = connection.scalar(text("""
    SELECT session_user = 'qm_runtime' AND current_user = session_user
      AND NOT EXISTS (
        SELECT FROM pg_roles r WHERE pg_has_role(session_user,r.oid,'MEMBER')
        AND (rolname NOT IN ('qm_runtime','qm_domain') OR rolsuper OR rolbypassrls
             OR rolcreatedb OR rolcreaterole OR rolreplication
             OR has_schema_privilege(r.oid,'public','CREATE')
             OR has_database_privilege(r.oid,current_database(),'CREATE')
             OR EXISTS (SELECT FROM pg_class WHERE relowner=r.oid AND relnamespace='public'::regnamespace)))
      AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member='qm_runtime'::regrole AND admin_option)
      AND NOT has_table_privilege(session_user,'public.requirements','SELECT')
      AND NOT has_table_privilege(session_user,'public.qm_invites','UPDATE')
      AND NOT has_column_privilege(session_user,'public.qm_invites','delivered','INSERT')
    """))
    if not safe:
        raise RuntimeError("Restricted database runtime required")
