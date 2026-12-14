# QA-170 private operator review

This proposal applies to one disposable PostgreSQL 17 cluster and expires at
18:10 UTC on 14 December 2026 (13:10 Montréal). The isolated Next.js and API
continue to run the accepted candidate. Only a separate operator process would
use the reviewed code.

## Decision required

The supervisor must review use of the existing QA migration identity for this
one operation and its private credential handoff. The operator must have
independently confirmed the intended synthetic recipient. The ordinary web
identity `qm_runtime` remains restricted. No private administrator credential
handoff was verified during technical testing. A missing handoff blocks execution.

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
