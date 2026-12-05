"""Add project isolation without assigning historical rows."""

from alembic import op
import sqlalchemy as sa

revision = "f136a0000001"
down_revision = "f127a0000001"
branch_labels = depends_on = None

TABLES = """requirements requirement_status_history acceptance_criteria requirement_import_batches
requirement_ai_analysis_runs requirement_ai_suggestions test_cases execution_evidence
quality_releases release_obligations release_evidence release_challenges release_challenge_events""".split()


def upgrade():
    op.execute("""
    CREATE ROLE qm_domain NOLOGIN NOSUPERUSER NOBYPASSRLS;
    GRANT qm_domain TO CURRENT_USER;
    CREATE TABLE qm_projects(id uuid PRIMARY KEY, organization uuid NOT NULL);
    CREATE TABLE qm_accounts(id uuid PRIMARY KEY, email text UNIQUE NOT NULL, password text NOT NULL);
    CREATE TABLE qm_members(project uuid REFERENCES qm_projects, account uuid REFERENCES qm_accounts,
      level int NOT NULL CHECK(level between 0 and 3), admin boolean NOT NULL,
      PRIMARY KEY(project,account), CHECK(level>0 OR admin));
    CREATE TABLE qm_invites(token text PRIMARY KEY, project uuid NOT NULL REFERENCES qm_projects,
      email text NOT NULL, level int NOT NULL, admin boolean NOT NULL, issuer uuid REFERENCES qm_accounts,
      expires timestamptz NOT NULL, UNIQUE(project,email));
    CREATE TABLE qm_sessions(token text PRIMARY KEY, project uuid NOT NULL, account uuid NOT NULL,
      expires timestamptz NOT NULL, touched timestamptz NOT NULL,
      FOREIGN KEY(project,account) REFERENCES qm_members ON DELETE CASCADE);
    CREATE TABLE qm_limits(bucket text PRIMARY KEY, hits int NOT NULL, expires timestamptz NOT NULL);
    CREATE TABLE qm_audit(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), at timestamptz NOT NULL DEFAULT now(),
      project uuid NOT NULL REFERENCES qm_projects, actor uuid REFERENCES qm_accounts,
      action text NOT NULL, object_id text NOT NULL, version text);
    CREATE FUNCTION qm_record() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
      SET search_path=pg_catalog AS $$
    DECLARE item jsonb;
    BEGIN
      item := CASE WHEN TG_OP='DELETE' THEN to_jsonb(OLD) ELSE to_jsonb(NEW) END;
      IF item->>'project_id' IS NOT NULL THEN
        INSERT INTO public.qm_audit(project,actor,action,object_id,version)
        VALUES ((item->>'project_id')::uuid,current_setting('qm.actor')::uuid,
          TG_TABLE_NAME||'.'||TG_OP,item->>'id',item->>'version');
      END IF;
      RETURN NULL;
    END $$;
    """)
    inspector = sa.inspect(op.get_bind())
    links = {t: inspector.get_foreign_keys(t) for t in TABLES}
    for t in TABLES:
        op.execute(f"""
        ALTER TABLE {t} ADD project_id uuid REFERENCES qm_projects;
        ALTER TABLE {t} ALTER project_id SET DEFAULT nullif(current_setting('qm.project',true),'')::uuid;
        ALTER TABLE {t} ADD UNIQUE(project_id,id);
        ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
        CREATE POLICY scoped ON {t} TO qm_domain
          USING(project_id=nullif(current_setting('qm.project',true),'')::uuid);
        GRANT SELECT,INSERT,UPDATE,DELETE ON {t} TO qm_domain;
        CREATE TRIGGER qm_change AFTER INSERT OR UPDATE OR DELETE ON {t}
          FOR EACH ROW EXECUTE FUNCTION qm_record();
        """)
    for t, keys in links.items():
        for fk in keys:
            parent = fk["referred_table"]
            (col,) = fk["constrained_columns"]
            assert parent in TABLES and fk["referred_columns"] == ["id"]
            op.execute(
                f"ALTER TABLE {t} ADD FOREIGN KEY(project_id,{col}) "
                f"REFERENCES {parent}(project_id,id) DEFERRABLE INITIALLY DEFERRED"
            )
    op.execute("""DROP INDEX uq_requirements_import_identity;
      CREATE UNIQUE INDEX uq_requirements_import_identity
      ON requirements(project_id,import_source,external_id) NULLS NOT DISTINCT
      WHERE import_source IS NOT NULL AND external_id IS NOT NULL""")


def downgrade():
    if op.get_bind().scalar(sa.text("select exists(select from qm_projects)")):
        raise RuntimeError(
            "Restore a reviewed snapshot instead of removing active isolation"
        )
    for t in TABLES:
        op.execute(
            f"DROP TRIGGER qm_change ON {t}; DROP POLICY scoped ON {t}; "
            f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY; "
            f"ALTER TABLE {t} DROP COLUMN project_id CASCADE; REVOKE ALL ON {t} FROM qm_domain"
        )
    op.execute(
        """CREATE UNIQUE INDEX uq_requirements_import_identity ON requirements(import_source,external_id)
      WHERE import_source IS NOT NULL AND external_id IS NOT NULL;
      DROP FUNCTION qm_record();
      DROP TABLE qm_audit,qm_limits,qm_sessions,qm_invites,qm_members,qm_accounts,qm_projects;
      DROP ROLE qm_domain"""
    )
