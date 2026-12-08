# ADR-005 Project access for the isolated MVP

Candidate for review, 2026-12-04 Montréal. Owner decision relayed by Engineering Supervisor for QA-136/139 supersedes the proposed OIDC pilot. Related QA-137/138/144/148/150, NFR-001/002/012 and BR-008. Extends ADR-001 without changing decision policy.

## Action matrix

The [operation matrix](../../backend/app/policy.json) enumerates each approved domain method and route. Levels are cumulative. A missing operation is denied, including new routes. Health is public. OpenAPI HTTP and documentation are disabled. No role approves GO or deploys.

| Minimum | Actions |
|---|---|
| Public | Minimal health, password login, invitation activation |
| Signed in | Own session identity and logout |
| Administrator flag | List project members, issue or replace invitation, change or cancel another person's project access |
| 1 Reader or project Administrator | Listed domain reads in the current project |
| 2 Contributor | Listed working-data mutations including criterion removal, archive, restore, evidence, import, AI review and opening objections |
| 3 QA Lead | Qualify, resolve or reject objections under existing proof rules |

Review level 2 destructive edits, evidence submissions and paid AI policy before rollout. Owner amendment, 2026-12-07 (QA-166): administration and assigned business role remain separate grants. Effective business level is the higher of the assigned level and Reader for an administrator. This supersedes the original admin-only restriction on project reads. Revocation invalidates active sessions. Renewed access depends on the remaining membership. A project lock serializes grants. An acting admin must still be an admin inside the lock and cannot target themselves. Thus the last admin remains. Grant replacement removes sessions and pending invites for the subject or issued by them within this project. No global disable. Security review amendment, 2026-12-05. Admins request a grant and receive only pending status. A separate trusted local operator independently identifies the synthetic recipient, confirms the address and project, and delivers a random code privately through an unrecorded terminal. No mailbox verification is claimed. Only an operator can mark delivery. Migration f136a0000002 quarantines pre-review accounts and invalidates earlier codes. New account binding denotes operator attestation only. No migration of previous identities is authorized.

## Boundaries

Each immutable project UUID belongs to one organization. No organization-wide role. Accounts are global, sessions select one membership. Argon2id passwords, 15–128 characters. Existing accounts must authenticate during activation. Random one-time invitations expire after 24 hours. Only digests of opaque invitations and sessions persist. Login rotates the presented session. Absolute expiry 8 hours, idle expiry 30 minutes. Membership checked on every request. Requests already authorized may finish. Login and activation share five-minute database limits by normalized identity and globally. Global saturation can deny legitimate requests.

Strict Secure HttpOnly host cookie. Exact HTTPS origin required on mutations plus a backend custom header. Next verifies origin before forwarding, uses a fixed backend, rejects redirects and disables shared caching. Never expose the backend over plaintext outside loopback. Authentication responses omit submitted values. Protect TLS keys, disable request/body capture and avoid recording authenticated browser traces.

Domain transactions enter a dedicated non-owner PostgreSQL role with transaction-local project and actor settings. RLS filters rows before aggregation. Composite foreign keys constrain relationships. Import identity is unique within a project. Unassigned legacy rows remain invisible. No backfill. Historical labels remain declarative. New objection events record the server account UUID independently of owner labels. Transactional triggers log domain changes with object and available version. Reasons remain in domain history where supported. No public audit API. The web process uses qm_runtime, a non-owner NOINHERIT login with narrow IAM grants, no role/schema administration and no RLS bypass. Protected requests verify role restrictions. The QA launcher provisions SCRAM separately from the server process. Operator and migration credentials must never enter the web environment. The operator runs python -m app.qa_delivery for subsequent pending invitations. IAM and project selection still trust application code. RLS does not protect against compromise of that connection or privileged operators.

## Operations and limits

Use a fresh isolated PostgreSQL 17 cluster with role creation rights for migration. The cluster role name must be unused. Production requires separate migration/runtime privileges, retention, recovery, invite delivery, provisioning, throttling capacity and approved legacy mapping. No external use. Downgrade refuses active projects. Restore a reviewed isolated snapshot with matching application version, never remove isolation over populated data.

Local QA uses loopback TLS and synthetic identities. Empty instance bootstrap only through python -m app.qa_bootstrap in a private operator terminal. CI seeds scoped ephemeral Lead sessions on disposable instances. Existing API unit contracts mock identity only. Integration and browser authorization must also run against real PostgreSQL. No paid AI tests. Owner P0, security review and exact-head checks required before merge.
