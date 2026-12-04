# P0 evidence review and Codex assignment — [QA-165](https://gharbiconsulting.atlassian.net/browse/QA-165)

[PR 71](https://github.com/AstuceByMouna/qualitymind-ai/pull/71) · 8e908ec12ff33912fd58d4d66473c4869edd8bfe

[QA-84](https://github.com/AstuceByMouna/qualitymind-ai/actions/runs/47345694278) reports 39 failed, 6 skipped, 8 did not run. [QA-85](https://github.com/AstuceByMouna/qualitymind-ai/actions/runs/47345696040) reports 6 failed. Both browser jobs log fetch failed in src/proxy.ts and self-signed certificate. Root cause and extent unconfirmed. Distinct from QA-160 fixture skips. Blocks integrated P0 evidence. Diagnose in isolated QA. Preserve certificate validation and authorization, prove trusted connection succeeds and untrusted certificate fails, then rerun both suites on exact candidate and account for skips. No production or Login branch edits.

[PostgreSQL job](https://github.com/AstuceByMouna/qualitymind-ai/actions/runs/47345694395/job/145084664998) reports 34 passed. Partial evidence only.

- NFT-01 test_access passed, including outsider detail 404 and Reader mutation 403.
- NFT-06 test_missing_openai_key_never_creates_provider and test_consent_review_audit_and_source_unchanged passed. No integrated timeout/retry proof.
- NFT-07 test_challenger_reference_decisions_and_append_only_history passed. No integrated proof of stale evidence handling.

Integrated run BLOCKED at readiness. All campaign families remain NOT_RUN. No new tests executed by supervisor. No acceptance or deployment.

## Codex assignment — isolated diagnosis and P0 execution

Read AGENTS.md, operating rules, ADR-005 and [campaign](product-nfr-campaign.md). L3 security boundaries. Diagnose without changing application code. Propose any fix for separate authorization. Preserve Login work. In a separate clean clone stop on unexpected changes, SHA drift, port or database conflicts.

```
git status --short
git fetch origin codex/QA-136-project-access
git rev-parse FETCH_HEAD
git switch --detach 8e908ec12ff33912fd58d4d66473c4869edd8bfe
git rev-parse HEAD
```

Both hashes must match the SHA above. Reproduce in disposable runners using the exact [QA84](https://github.com/AstuceByMouna/qualitymind-ai/blob/8e908ec12ff33912fd58d4d66473c4869edd8bfe/.github/workflows/qa84-e2e-ci.yml) and [QA85](https://github.com/AstuceByMouna/qualitymind-ai/blob/8e908ec12ff33912fd58d4d66473c4869edd8bfe/.github/workflows/qa85-e2e-ci.yml) workflows. Follow their dependency, TLS, environment and per-suite fixture steps in order. Verify isolated QA database identity before migration or seeding. Core commands from QA84 below are checkpoints, not a standalone script. Run services in separate terminals. Reuse verified healthy services.

```
python scripts/qa_env.py db-up
python scripts/qa_env.py migrate
python scripts/qa_env.py api
curl -fsS https://127.0.0.1:8001/health
python scripts/qa_env.py frontend
python scripts/qa_env.py check
```

QA84 already sets NODE_EXTRA_CA_CERTS. Compare effective trust in proxy and health client, served chain and hostname. Never bypass verification. Stop if trust or isolation cannot be confirmed.

1. Create two synthetic projects A/B with distinct markers and Reader, Contributor and QA Lead identities. In A import one requirement with one criterion. Record IDs and baseline. B attempts detail, search and mutation via browser and API. Expect no disclosure or mutation. Repeat B to A and verify Reader write denial.
2. In A simulate timeout then invalid IA response without external calls. Reload and compare baseline. Retry with valid mock. Expect intact source and one unapproved draft. Have an authorized human review it and link a test and script. Recheck isolation of derived objects.
3. Attach synthetic evidence to A. Evaluate with missing then stale proof, open and resolve an objection with permitted roles, repeat identical inputs. Verify trace back to source, actor, timestamps, deterministic result and no automatic GO. Verify B cannot read evidence or decisions.

Return SHA, environment identity, per-step actual result, counts including skips, sanitized traces and defect links. Clean only owned fixtures. If SHA changes, renew handoff and rerun affected checks. RP-092 owner P0 acceptance, required CI and review before explicit merge approval. No merge or deployment.
