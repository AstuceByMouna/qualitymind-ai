# QA-170 — disposable first administrator

Owner-approved architecture, 2026-12-25 Montréal, relayed via the engineering
supervisor. This proposes an isolated pre-web alternative to the topology-specific
review in #76. The existing owner bootstrap and delivery commands retain their
55136 / qm136 guards. ADR-005 business permissions and login flow still apply.
This operation is absent from the HTTP API and normal Alembic migrations.

## Trust boundaries

* A trusted launcher creates a fresh PostgreSQL 17 instance with no network,
  no TCP listener, a private Unix socket at /var/run/postgresql on port 55138,
  and a memory-backed data directory. The database is qualitymind_test.
  Record the unique run label, container ID, system identifier, verified SHA and
  migration head before setup. Match that record independently at every stage.
  No existing cluster, restore, concurrent DDL or web process is eligible.
* Use separate OS identities and peer authentication. Map the migration
  process to postgres, the dedicated operator only to qm_first_admin, and
  the future web identity only to qm_runtime. Allow the operator only on
  qualitymind_test, reject every other operator database in pg_hba.conf and
  reject other mappings. On this fresh lab only, the launcher runs
  `REVOKE TEMP ON DATABASE qualitymind_test FROM PUBLIC` before migration.
  Keep the
  socket, Docker control, migration account and host administration under
  launcher control. The operator receives only a locked-down interactive
  process with the socket, reviewed read-only code and dependencies, with no
  host shell, Docker socket, role memberships, database password or table grants.
  Confirm the OS/peer mapping and operator independence before use.
* The installer creates a private QA schema. A NOLOGIN, non-superuser function
  owner can inspect and lock public tables and insert into projects, invitations
  and audit. Temporary SELECT policies for that identity detect even quarantined
  RLS rows. The callable operation fixes its search path, rejects a live runtime,
  serializes on a singleton and locks every public table before checking emptiness.
  A single transaction consumes the binding and writes a new project, one
  delivered invitation and both audit events. A second caller cannot overwrite it.
* The 10-minute window governs issuance. The existing 24-hour single-use
  invitation remains bounded by the lifetime of the disposable database.
  The first membership assigns level 0 and administrator status. The
  application's effective Reader rule remains in force.

## Reproduce the technical check

From a clean checkout compare the full review SHA with GitHub before running.
Use a Linux wheelhouse matching the Python container ABI. These commands assume
a Linux x86-64 runner with Python 3.14 and Docker. Only dependency preparation
requires registry access.

```sh
git status --short --branch
git worktree list
git fetch origin codex/QA-170-one-use-admin-bootstrap
git rev-parse HEAD FETCH_HEAD
cd backend
docker pull postgres:17
docker pull python:3.14-slim
python -m pip download --only-binary=:all: -r requirements.txt -d /tmp/qa170-wheels
python -m scripts.run_qa_first_admin_lab /tmp/qa170-wheels
```

The runner uses only new labeled containers and volumes with networking disabled.
It verifies the empty target before migrations, uses OS peer authentication,
runs two concurrent operator processes with reduced privileges, exercises real
rollback and RLS, retires the capability and activates the synthetic invitation
through application code. It checks captured output and PostgreSQL statement
logs, then removes the lab. The test simulates terminal confirmation. Its test-only
peer map and fixture mutations must stay in that lab. HTTP health checks, the
browser and paid AI are outside this pre-web test.

## Private handoff pending separate approval

A second computer does not establish an independent operator. The owner must
designate a separate trusted person, approve an independently confirmed
synthetic recipient and arrange a private, unrecorded handoff. Until then,
stop after technical validation. No prior certificate, cluster or expired
approval window can be reused.

Inside each reviewed process set APP_ENV=qa, QA_DISPOSABLE_CLUSTER_ID to the
independent run record and DATABASE_URL to the passwordless local socket URL
for that process (for example
`postgresql+psycopg://qm_first_admin@/qualitymind_test?host=/var/run/postgresql&port=55138`).
Use the matching peer role for each stage. Never forward the migration process
environment. Check that terminal recording and persistent output logging are
disabled, including Docker's logging driver for the interactive process.

1. The launcher verifies the cluster identity, then migrates with
   `python -m alembic upgrade head`. Verify f136a0000002, the empty public
   tables and the unprovisioned runtime. Supply QA_SYNTHETIC_RECIPIENT only
   to the preparer. Run `python -m scripts.qa_first_admin prepare` as the
   migration process. Runtime login must now be disabled.
2. The separate operator runs `python -m scripts.qa_first_admin issue`,
   independently confirms the exact @example.invalid address and enters
   CONFIRM. Only after commit, privately give the project ID and code to the
   recipient. The code never enters SQL. Keep it out of tickets, chat, logs,
   screenshots and clipboard history. Close the private process.
3. The launcher runs `python -m scripts.qa_first_admin retire` on the same
   target. Check absence of qa_first, both temporary roles and all qa_first_check
   policies. Verify the runtime role remains restricted. Only then proceed to
   separately approved HTTPS startup and **Use invitation** in the recipient's
   browser. Only the intended recipient enters a password.
4. On expiry, uncertain commit, lost output, an identity mismatch or a failed
   retirement, keep web access closed. Isolate the run and discard only its
   verified disposable resources. Use a fresh reviewed instance for another
   attempt. Never reissue a first invitation on a populated database.

The review does not authorize live provisioning, trust changes or a deployment.
