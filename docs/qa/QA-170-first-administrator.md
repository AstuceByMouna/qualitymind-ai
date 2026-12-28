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
  Keep the socket, Docker control, migration account and host administration under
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
python -m scripts.run_qa_private /tmp/qa170-wheels
```

The runner uses only new labeled containers and volumes with networking disabled.
It verifies the empty target before migrations, uses OS peer authentication,
runs two concurrent operator processes with reduced privileges, exercises real
rollback and RLS, retires the capability and activates the synthetic invitation
through application code. It checks captured output and PostgreSQL statement
logs, then removes the lab. The test simulates terminal confirmation. Its test-only
peer map and fixture mutations must stay in that lab. HTTP health checks, the
browser and paid AI are outside this pre-web test.

## Private launcher on one Windows PC

The owner has confirmed a separate person for physical handoff. Use one PC
under continuous owner supervision. Keep the workstation, shell and Docker
controls with the owner. No LAN listener, second installation, container shell
or remote sharing is needed. Stop if the desktop is recorded, mirrored, or
cannot be kept private. The dedicated console restricts the foreground command.
It cannot protect an unlocked desktop from someone with unsupervised physical
access.

The second command above is an automated rehearsal. It uses a new cluster,
the same restricted peer map as the private path, and a real pseudo-terminal
for the unmodified issue command. A synthetic driver types the responses and
keeps the returned code in memory for an HTTPS client. It checks that the
runtime cannot connect before retirement. The check does not validate the
Windows console UI, human identity verification or physical handoff.

| Process | Linux UID | PostgreSQL peer |
| --- | --- | --- |
| Local cluster supervisor | 999 (postgres) | postgres |
| Migration, preparation and retirement | 1 (daemon) | postgres |
| Private operator | 65534 (nobody) | qm_first_admin on qualitymind_test only |
| Real Uvicorn API | 33 (www-data) | qm_runtime on qualitymind_test only |
| Interactive recipient | 65532 | No database socket |

These are Linux container identities, independent of Windows sign-in. The
private profile rejects unmapped peers, including root. Only the fixture lab
uses root mappings. Verify the reviewed local images, offline wheel directory,
non-recording terminal and Docker Desktop Linux engine before proceeding.
Run from the dedicated clean checkout, with the reviewed head SHA supplied by
the reviewer. Use a matching offline wheelhouse for the selected Linux image.

```powershell
git status --short --branch
git worktree list
git fetch origin codex/QA-170-one-use-admin-bootstrap
$sha = Read-Host 'Reviewed full commit SHA'
if ($LASTEXITCODE -ne 0 -or (git rev-parse HEAD) -ne $sha -or (git rev-parse FETCH_HEAD) -ne $sha -or (git status --porcelain)) { throw 'Stop and check candidate' }
Set-Location backend
$env:PYTHONDONTWRITEBYTECODE = '1'
$wheels = Read-Host 'Absolute path to reviewed Linux Python 3.12 wheels'
python -m scripts.run_qa_private $wheels --python-image python:3.12-slim
if ($LASTEXITCODE -ne 0) { throw 'Rehearsal failed' }
```

Stop here for automated validation. **Only after separate approval for a
private rehearsal**, the owner may run the following command in that same
session. It creates a new short-lived instance, performs an API login check,
logs out and disposes of everything. It does not start a browser pilot or
create an account for a later session.

```powershell
$recipient = Read-Host 'Approved synthetic recipient at example.invalid'
python -m scripts.run_qa_private $wheels --python-image python:3.12-slim --reviewed-sha $sha --private-recipient $recipient
```

1. Owner confirms PRIVATE after checking the physical operator and desktop.
   The operator sees only the new console. The owner keeps the main console
   under control and never shares a Docker or database login.
2. Operator independently checks and enters the exact synthetic address and
   CONFIRM. On success, show the project ID and code directly to the recipient.
   Use a private temporary handwritten transfer if required. Avoid copies
   in the clipboard, files or chat. Press Enter to close the operator console.
3. The launcher retires the operator and checks the cluster and audit. Only
   then does the restricted API start on isolated loopback. The client trusts
   only this instance's public leaf in memory. The private key stays in
   disposable API memory-backed storage. No Windows trust or browser changes.
4. In the second console the recipient alone enters the project ID, email,
   code and a new disposable password twice. The code and password are hidden.
   Check activation, login, assigned level 0, effective Reader, members and
   requirements reads, logout and anonymous denial. Press Enter to close.
   Destroy any temporary note immediately.
5. Both windows have separate nine-minute deadlines. On error or timeout,
   stop and confirm `Offline cleanup verified` for the exact printed run.
   The server processes also have independent maximum lifetimes. A hard host
   interruption can leave Docker resources. Check only the captured label
   with `docker ps -a --filter "label=qa170.lab=$run"` and
   `docker volume ls --filter "label=qa170.lab=$run"`, setting `$run` to
   the exact qa170-private identifier. Have the owner verify resource IDs
   and labels before targeted removal. Never reuse a partial instance.

## Controlled process internals

A separately designated operator, independently confirmed synthetic recipient
and unrecorded channel are required for each approved handoff. No prior certificate, cluster or expired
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

## Browser activation on the same project

The API-only rehearsal above is independent and consumes its own invitation.
For browser work, start a **fresh browser run** below. Never run the API
recipient on that instance. The same one-use operation is retired before
Uvicorn and Next start. The launcher verifies one delivered invitation,
no account and two audit events before starting the browser. Activation
happens only through **Use invitation** on the Next page.

### Automated verification

From the reviewed checkout with Git and Docker, first prepare the offline
Python wheels and images as above. Build from a clean temporary directory
containing only the tracked frontend. Use locked Linux Node 24 dependencies
and a production Next build in the clean frontend checkout. The CI workflow
builds both. For a local prebuilt frontend, verify the Git tree, locked
dependencies and recorded build ID. Only reviewed build outputs are eligible.

```sh
tree=$(git rev-parse HEAD:frontend)
src=$(mktemp -d)
git archive HEAD frontend | tar -xf - -C "$src"
docker build -f backend/scripts/qa_browser.Dockerfile --build-arg FRONTEND_TREE="$tree" -t "qa170-private-ui:$tree" "$src"
(cd frontend && npm ci && npm run build)
cd backend
python -m scripts.run_qa_private /tmp/qa170-wheels --browser ../frontend
```

The synthetic PTY driver sends the project ID, synthetic email and code only
to the designated test UID through an abstract Unix socket in the run's
isolated namespace. The browser receives no database socket. Both Next and
Chromium are unprivileged processes with read-only code and temporary files
in memory. The UI certificate is signed by a fresh test issuer, whose private
key is removed before use. Only the test Chromium user's ephemeral NSS database
trusts that issuer. The API leaf is trusted only by the Next process. No host
binding, OS trust write, browser exception, storage state, screenshot or trace
is required. Verify HTTPS issuer and anonymous denial, accepted invitation
feedback, login, Requirements Workbench, exact original project ID, effective
Reader, member row, logout, subsequent denial and run-specific cleanup.

### Owner browser session after explicit authorization

The Windows path requires dedicated, valid and already trusted localhost TLS
files outside the repository. Keep only localhost.crt and server.key in the
user-private, non-synced directory. Do not reuse expired test certificates.
Do not import a root or make a browser exception as part of this procedure.
Use a separate, clean Chrome profile to avoid sharing cookies with other
localhost applications. Close unrelated local clients, check the exclusive
loopback port 13070 and confirm the physical operator and recipient separately.
The launcher verifies the certificate and key in memory against normal system
trust before provisioning. Chrome still has to verify the actual site.

Use the reviewed Windows variables from the earlier section, plus the verified
build directory. For Windows-built dependencies supply the reviewed matching
Linux Next SWC package directory. Use the following **instead of** the
interactive API command.

```powershell
$frontend = Read-Host 'Reviewed built frontend path'
$swc = Read-Host 'Matching Linux Next SWC package path'
$tls = Read-Host 'Private pre-approved localhost TLS directory'
python -m scripts.run_qa_private $wheels --python-image python:3.12-slim --reviewed-sha $sha --private-recipient $recipient --browser $frontend --linux-swc $swc --desktop-tls $tls
```

1. The owner keeps control of Windows. The independent operator confirms the
   intended synthetic email in the private console and hands the ID and code
   directly to the recipient. Press Enter in that console to retire access.
2. Only when the owner console reports readiness, open
   https://localhost:13070/access and check the secure indicator. The dedicated
   relay passes encrypted bytes to Next. No API or database port is published.
   Stop at any warning, mismatch or unexpected sign-in state.
3. Select **Use invitation**, enter the project ID, synthetic email, new
   disposable password and private code. Shield the screen and do not record
   the code field. Select **Accept invitation**, verify the confirmation and
   sign in with the same project and email. Record only redacted observations.
4. Check Requirements Workbench and Project access. Verify the original
   project ID, one member, one administrator and effective Reader. Keep this
   same project for the short session. Do not make real AI requests.
5. Sign out, close the dedicated profile and press Enter in the owner console.
   Stop immediately on error. After ten minutes the launcher closes the relay
   and discards the session automatically. Verify the exact cleanup marker
   and absence of run resources as above. A completed run grants no approval
   to merge or deploy. No project can be resumed after disposal.
