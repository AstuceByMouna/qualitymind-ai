"""Separate runtime and operator privileges. Quarantine pre-review identities."""

from alembic import op
import sqlalchemy as sa

revision = "f136a0000002"
down_revision = "f136a0000001"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
    ALTER TABLE qm_invites ADD delivered boolean NOT NULL DEFAULT false;
    ALTER TABLE qm_accounts ADD operator_bound boolean NOT NULL DEFAULT false;
    CREATE ROLE qm_runtime LOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS;
    GRANT qm_domain TO qm_runtime;
    GRANT SELECT ON qm_projects TO qm_runtime;
    GRANT SELECT,INSERT ON qm_accounts TO qm_runtime;
    GRANT SELECT,INSERT,DELETE ON qm_members TO qm_runtime;
    GRANT SELECT,DELETE ON qm_invites TO qm_runtime;
    GRANT INSERT(token,project,email,level,admin,issuer,expires) ON qm_invites TO qm_runtime;
    GRANT SELECT,INSERT,UPDATE,DELETE ON qm_sessions,qm_limits TO qm_runtime;
    GRANT INSERT ON qm_audit TO qm_runtime;
    REVOKE EXECUTE ON FUNCTION qm_record() FROM PUBLIC;
    """)


def downgrade():
    if op.get_bind().scalar(sa.text("select exists(select from qm_projects)")):
        raise RuntimeError(
            "Restore a reviewed snapshot instead of removing active isolation"
        )
    op.execute("""
    DROP OWNED BY qm_runtime;
    DROP ROLE qm_runtime;
    ALTER TABLE qm_accounts DROP COLUMN operator_bound;
    ALTER TABLE qm_invites DROP COLUMN delivered;
    GRANT EXECUTE ON FUNCTION qm_record() TO PUBLIC;
    """)
