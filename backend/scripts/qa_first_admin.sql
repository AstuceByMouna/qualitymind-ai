-- Installed in one transaction by the isolated QA migration process only.
-- The execution role cannot read the binding, insert a project or choose a grant.
CREATE ROLE qm_first_admin LOGIN NOINHERIT;
CREATE ROLE qm_first_admin_owner NOLOGIN NOINHERIT;
CREATE SCHEMA qa_first;
REVOKE ALL ON SCHEMA qa_first FROM PUBLIC;
GRANT USAGE ON SCHEMA qa_first TO qm_first_admin, qm_first_admin_owner;
CREATE TABLE qa_first.binding (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    cluster_id text NOT NULL,
    recipient text NOT NULL,
    expires timestamptz NOT NULL DEFAULT clock_timestamp() + interval '10 minutes',
    consumed boolean NOT NULL DEFAULT false
);
GRANT SELECT, UPDATE (consumed) ON qa_first.binding TO qm_first_admin_owner;
GRANT USAGE ON SCHEMA public TO qm_first_admin_owner;
GRANT SELECT, MAINTAIN ON ALL TABLES IN SCHEMA public TO qm_first_admin_owner;
GRANT INSERT ON public.qm_projects, public.qm_invites, public.qm_audit TO qm_first_admin_owner;

-- Only the non-login function owner can see quarantined rows during preflight.
DO $$
DECLARE t record;
BEGIN
    FOR t IN SELECT tablename FROM pg_tables WHERE schemaname='public' AND rowsecurity LOOP
        EXECUTE format('CREATE POLICY qa_first_check ON public.%I FOR SELECT
                        TO qm_first_admin_owner USING (true)', t.tablename);
    END LOOP;
END $$;

CREATE FUNCTION qa_first.issue(expected_cluster text, email_address text, token_digest text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
SET lock_timeout = '3s'
AS $$
DECLARE
    target qa_first.binding%ROWTYPE;
    table_name text;
    occupied boolean;
    project_id uuid := gen_random_uuid();
BEGIN
    SELECT * INTO STRICT target FROM qa_first.binding WHERE singleton FOR UPDATE;
    IF session_user <> 'qm_first_admin'
       OR current_database() <> 'qualitymind_test'
       OR current_setting('port') <> '55138'
       OR current_setting('listen_addresses') <> ''
       OR inet_client_addr() IS NOT NULL
       OR current_setting('transaction_isolation') <> 'read committed'
       OR (SELECT rolcanlogin FROM pg_roles WHERE rolname='qm_runtime') IS NOT FALSE
       OR target.consumed OR target.expires <= clock_timestamp()
       OR target.cluster_id IS DISTINCT FROM expected_cluster
       OR target.cluster_id <> (SELECT system_identifier::text FROM pg_control_system())
       OR target.recipient IS DISTINCT FROM email_address
       OR token_digest IS NULL OR token_digest !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'QA bootstrap refused';
    END IF;

    -- The launcher prevents concurrent DDL. Exclude competing writers before reading.
    FOR table_name IN SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1 LOOP
        EXECUTE format('LOCK TABLE public.%I IN SHARE ROW EXCLUSIVE MODE', table_name);
    END LOOP;
    IF (SELECT array_agg(version_num) FROM public.alembic_version)
        IS DISTINCT FROM ARRAY['f136a0000002']::varchar[] THEN
        RAISE EXCEPTION 'Unexpected migration revision';
    END IF;
    FOR table_name IN SELECT tablename FROM pg_tables
                      WHERE schemaname='public' AND tablename <> 'alembic_version' LOOP
        EXECUTE format('SELECT EXISTS (SELECT FROM public.%I)', table_name) INTO occupied;
        IF occupied THEN RAISE EXCEPTION 'QA instance must be empty'; END IF;
    END LOOP;

    INSERT INTO public.qm_projects(id, organization) VALUES (project_id, gen_random_uuid());
    INSERT INTO public.qm_invites(token,project,email,level,admin,issuer,expires,delivered)
        VALUES (token_digest,project_id,target.recipient,0,true,NULL,
                clock_timestamp() + interval '24 hours',true);
    INSERT INTO public.qm_audit(project,actor,action,object_id)
        SELECT project_id,NULL,action,encode(sha256(convert_to(target.recipient,'UTF8')),'hex')
        FROM (VALUES ('invite.0.True'), ('operator.delivery.0.True')) AS events(action);
    UPDATE qa_first.binding SET consumed=true
        WHERE singleton AND NOT consumed AND expires > clock_timestamp();
    IF NOT FOUND THEN RAISE EXCEPTION 'QA bootstrap expired'; END IF;
    RETURN project_id;
END $$;

REVOKE ALL ON FUNCTION qa_first.issue(text,text,text) FROM PUBLIC;
ALTER FUNCTION qa_first.issue(text,text,text) OWNER TO qm_first_admin_owner;
GRANT EXECUTE ON FUNCTION qa_first.issue(text,text,text) TO qm_first_admin;
