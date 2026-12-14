# QA-170 private operator review

This proposal applies to one disposable PostgreSQL 17 cluster and expires at
18:10 UTC on 14 December 2026 (13:10 Montréal). The isolated Next.js and API
continue to run the accepted candidate. Only a separate operator process would
use the reviewed code.

## Decision required

Live provisioning is on hold. The proposed CLI currently expects the migration
identity. Do not ask the owner to retrieve or share its credential. The
ordinary web identity `qm_runtime` remains restricted. No authorized private
operator credential or independently verified delivery channel was established
for this instance. A secure browser and Docker access do not establish either.

The supervisor must decide whether to design a single-use bootstrap capability
for a dedicated QA operator with independently verified private delivery.
That would require a separate implementation and review. This draft does not
provide that capability or authorize the migration identity for live use.

| Operation in the accepted workflow | Capability that needs review |
| --- | --- |
| Check target and emptiness | Verify database identity and migration revision. See whether any public application table contains a row, including rows hidden by project RLS. Serialize the check and initialization so a concurrent write cannot make it stale. |
| Initialize first project | Insert one generated project with its synthetic organization. |
| Issue first invitation | Invoke the existing invitation and audit logic with administrator enabled and assigned business level zero. The shared helper checks grant shape, deletes any superseded invitation for that recipient/project, and inserts a pending invitation with expiry. On an empty database that delete affects zero rows. |
| Deliver | Take the project advisory lock. Match the current pending invitation, set its token digest and delivered flag, and append an audit event. The shared query also references membership/account state for non-bootstrap issuers. Reveal the one-time code only after commit in a private terminal. |

The database role catalogue has two login roles on this RC. The runtime role
lacks project insertion, invitation token/delivery updates and unscoped
requirements reads. Thirteen tables enforce RLS. A regular role's filtered
empty result would not prove the complete database is empty. Treat these as
requirements on the operation, not a list of broad grants to give the web
role. No approval exists for a new role, a database function, or changes to
table privileges on the active RC.

## Before starting

1. Verify the reviewed Git commit, the accepted server build, the recorded Docker
   run label and full database container ID against the private owner handoff.
   Verify that only the UI is published on Windows loopback, HTTPS is trusted
   and the original cleanup task is still armed. Stop on any discrepancy.
2. Verify the fresh database name, PostgreSQL system fingerprint, migration
   revision and emptiness of all public application tables. The operator CLI
   repeats its checks within the transaction. Even an unrelated rate-limit
   record makes the instance ineligible. Preserve an ineligible instance.
3. Use a separate, private operator terminal in the verified database network
   namespace, with the reviewed backend and pinned dependencies mounted
   read-only. Use a disposable container with `--rm -it --log-driver=none`.
   The launcher must already provide an approved, protected libpq credential
   channel for this specific QA migration identity. Keep passwords out of
   command arguments, container configuration, chat, recordings and logs.
   Never extract a running service's environment to obtain its credentials.
4. Inside that operator process the required environment is `APP_ENV=qa` and
   `DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:55138/qualitymind_test`.
   After approval, invoke `python -m scripts.qa170_bootstrap` from the reviewed
   backend. The recipient must end in `@example.invalid`. The operator enters
   the independently confirmed address and types `CONFIRM` privately.
5. The CLI locks the application tables, calls the existing empty-instance
   initializer and checks database time again before commit. On success the
   operator receives a project ID and a single-use invitation in that terminal
   only. Deliver them privately to the intended recipient. The browser path
   is **Use invitation**. Record only pass/fail, UTC time and approved
   nonsecret counts. A later run refuses a populated database.

The original `app.qa_bootstrap` and `app.qa_delivery` command-line restrictions
remain specific to the original owner topology. Subsequent invitations on this
Docker RC require separate review. The proposal does not add an HTTP endpoint,
change a business permission or extend the trust deadline.
