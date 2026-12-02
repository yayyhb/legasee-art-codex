# Deployment and operations plan

The [local WF-01 runner](../../tools/run_private_archive.py) starts an isolated temporary PostgreSQL cluster, Keycloak realm, NestJS API and loopback browser client. See the [README](../../README.md) for exact commands. The runner creates fresh credentials and binds services to loopback. Browser cookies are HttpOnly and SameSite=Lax, with local HTTP confined to the synthetic environment. Production deployment remains gated.

Migration 001 runs transactionally as the schema owner in a fresh database. The login role for API requests is separate and lacks owner, superuser and BYPASSRLS privileges. For this disposable slice rollback means stopping the runner and recreating the fixtures. Never apply the bootstrap or this reset procedure to an existing archive.

## Environment plan

### Windows x64 toolchain (local, 2026-12-01)

From the repository root in PowerShell, activate the installed tools for the current session:

```powershell
. .\tools\windows-toolchain.ps1
```

For installation or reconstruction use `. .\tools\windows-toolchain.ps1 -Install` with Python 3.11+ available as `python`. Use `-Python` to supply an absolute interpreter path if needed. The script downloads the five pinned native archives, verifies SHA-256, extracts each to a versioned directory under `%LOCALAPPDATA%\legasee-art\toolchains`, and runs npm ci against the committed lockfile in a dedicated directory. Lifecycle scripts are disabled. The installer uses the existing Flutter 3.47.2 / Dart 3.13.2 SDK and Microsoft OpenJDK 17.0.20.1 on this workstation. These are prerequisites on a fresh machine. Activation adds tools to the current process PATH. Services and test realms are configured during M1. Keep generated credentials and data outside the repository.

| Environment | Data and access | Required boundaries |
| --- | --- | --- |
| Local development | Synthetic fixtures only; test identity issuer | PostgreSQL, S3-compatible local test storage, queue adapter, API/web/worker and Flutter toolchain after M1 setup; no production credentials |
| CI | Ephemeral synthetic DB/storage and generated test media | Isolated job identities, no family content or real death evidence; minimal logs/artifact retention |
| Staging | Synthetic/explicitly approved nonpersonal fixtures | Production-like EU cloud semantics, exact RLS/roles/network/media/cast paths; separate secrets/accounts from production |
| Production | Actual personal archives after G3 | Approved EU data/subprocessor boundaries, independent backup account/keys, audited least privilege and on-call response |
| Recovery rehearsal | Isolated restored synthetic snapshot or tightly governed approved drill data | No public endpoints/notifications/provider jobs until tombstones and policy checks are applied; tear down after evidence capture |

R1 proposes containerized API/web/workers, managed PostgreSQL where suitable, private EU S3-compatible storage, durable queue and gateway behind TLS. Select orchestration, EU regions/vendors and key service in D-03/D-15 based on cost/operability; Kubernetes is not a prerequisite. Separate quarantine, original, derivative, export, public-derivative and evidence permissions even if sharing an object-store account. Replicas/backups need independent failure/credential domains, not merely differently named buckets.

## Configuration and secrets inventory to implement

For local M1 provision a separate key-service identity with a loaded Windows profile, an ACL-protected DPAPI CurrentUser keyring and separately held recovery material. On restore, keep jobs and delivery closed until hashes, current rights and tombstones have been checked. The broker owns the PostgreSQL lease and stages bounded input for each isolated parser. It must stop a job if its AppContainer, scratch quota or Job Object limits cannot be established. See the [D-11/D-15 operating decisions](../review/m0-review.txt) for rotation, retry and recovery.

| Configuration group | Examples without actual values | Handling |
| --- | --- | --- |
| Identity | issuer, audience, allowed callbacks, session signing/encryption key refs | Validate issuer/audience; client secrets in vault; PKCE/CSRF per client |
| Database | pool/host/database, API/worker/migration role identities | Workload credentials where supported; no owner/BYPASSRLS for runtime |
| Storage | EU endpoints/regions, bucket classes, KMS key refs | IAM least privilege, private ACL/policies, TLS; no fallback to another region |
| Async | queue endpoints, lease/retry/dead-letter configuration | Distinct worker identities; payload references rather than content |
| Media | pinned FFmpeg/container digest, codec allowlist, CPU/memory/time/disk limits | No arbitrary network protocols or shell interpolation |
| Delivery | gateway origin, session TTL, epoch check/receiver refresh limits | Secret tokens hashed; never log private query/header credentials |
| Email/push | approved templates, sender identity, credentials | Neutral content only; sending service setup separately authorized |
| Imports | provider client IDs, secret refs, allowlisted redirects/scopes | Disabled until per-adapter G4; no generic URL fetcher |
| Payments | processor reference, webhook verification secret | No card data; cancellation never enqueues erasure |
| Optional AI | feature flags, processor/model allowlist, consent policy, ceilings | Default disabled; no unapproved processor fallback |
| Retention | quarantine/export/evidence/log/backup schedules, tombstone retention | D-07 mandatory; lifecycle rules never expire active originals accidentally |
| Features | legacy, public publication, each adapter/AI/native-TV/term-plan gate | Server-enforced; default closed for unapproved capability |

Produce a `.env.example` with names and safe placeholders during implementation, never real values. Use separate identities and budgets per environment. Rotate signing/encryption/provider keys with dual-key overlap or documented compatibility where needed; restore testing includes key availability. Revoking a leaked key/credential must have an exercised procedure.

## Local bootstrap deliverable at M1

After selecting supported versions, future developers must provide exact tested commands for installing pinned dependencies, bringing up local PostgreSQL/storage/queue/test identity, applying migrations, creating synthetic fixtures, starting web/API/workers/mobile and running the relevant checks. Record supported Windows/macOS/Linux prerequisites and media build/licenses. Provide one documented end-to-end synthetic upload → private playback → export demo, plus second-workspace denial. Until these commands exist and pass, README must continue to say this is specification-only.

## Build and delivery pipeline

1. Validate source/contract formatting, package boundaries and DE/EN catalogs. Validate actual OpenAPI/JSON schemas against examples and clients. Generate deterministic artifacts with pinned lockfiles and container digests.
2. Run relevant unit/integration/RLS/contract tests and critical end-to-end paths. Scan secrets, dependencies/container images and licenses; generate SBOM. Treat parser/media dependencies as high-priority updates.
3. Build web/API/workers and signed mobile artifacts in isolated CI. Sign/provenance-record artifacts and retain build metadata without private archives. Do not silently use developer production credentials.
4. Apply expand migrations in staging, then deploy compatible services/clients. Run smoke, authorization, real cloud-storage and device tests. Create an evidence bundle for the target gate.
5. Before production, release owner confirms gate evidence, privacy/security/editorial/finance/accessibility approvals where applicable, backup freshness, rollback/recovery path, support staffing and separately authorized publication/deployment.
6. Roll out incrementally using server flags and backward-compatible contracts. Observe error/latency/queue/policy-denial/cost signals. Stop on unauthorized access, integrity loss, capsule misrelease or critical regression.
7. Contract/destructive schema changes require a later release after old clients/jobs/export schema compatibility is addressed. Never roll back by deleting preserved original files.

Mobile clients can remain old/offline; the API must enforce server policy regardless of client version. Define supported client versions and safe upgrade messaging. No release may rely on all users instantly updating to fix a permission bypass. Store distribution, signing, privacy declarations and SDK disclosures are required work under D-13/D-15/D-16.

## Database/object migrations and rollback

Use a migration role separate from runtime identities. Preflight backups/schema compatibility; make migrations idempotent where appropriate and test on realistic synthetic volume. Expand schema, deploy compatible readers/writers, backfill with bounded jobs, verify, then contract later. A DB schema rollback may not undo published content, emails, downloads or payment events; assess those independently. Policy/capsule/publication errors may require disabling affected delivery immediately before code rollback.

Application rollback selects an approved previous artifact while preserving compatible schema/data. For irreversible data changes, use a reviewed repair/forward migration or point-in-time recovery plan, never an improvised destructive reset. Restore tombstones, consent withdrawals, grant revocations and publication suspensions before serving restored data. Prevent old outbox events from reactivating them.

## Backup, integrity and recovery

- Proposed initial RPO <=24 h and RTO <=24 h; measure during drills and cost before public commitments. Database PITR and object-version backup windows must line up. A restored DB pointer to a missing object is not a successful recovery.
- Back up original objects, derivative metadata/recipes, DB state, archive schemas/viewer builds, configuration references and necessary recovery keys under independent approved EU custody. Encryption is useless if recovery keys cannot be recovered; key escrow/access must be protected and reviewed.
- Use retention/lifecycle policies that preserve active originals and expire temporary/quarantined/export data under D-07. Storage object locks cannot prevent legitimate erasure without a lawfully justified scoped retention requirement.
- Monthly inventory and rotating object reads completing coverage every 90 days are the initial fixity targets; record every mismatch/missing object and compare independent copies. An S3 ETag need not be the application's original SHA-256; verify actual byte integrity.
- Before G3, restore into an isolated environment, verify sample and full synthetic fixture hashes/relationships, apply deletion tombstones and current policy restrictions, exercise playback/export, and measure recovery time/data-loss window. During operation perform quarterly restore drills and after material storage/key changes; review frequency against actual risk/cost.
- Run a synthetic funded-shutdown/export-capacity exercise before G3 and annually thereafter. Customer export is a separate continuity tool and does not replace operational backups.

## Observability and service targets

Collect availability/latency/error rates, queue age, failed/duplicate jobs, dead letters, upload reservations, render resource use, policy denies/revocations, capsule eligibility anomalies, legacy claims due for review, public suspension lag, fixity coverage/mismatches, backup freshness, export success and cost budgets. Use opaque request/job IDs and codes, never titles, narratives, evidence, recipient addresses, provider tokens or signed URLs.

Proposed targets: 99.9% monthly core read/playback availability; p95 metadata read <500 ms at the declared 100-concurrent-user synthetic baseline; next gateway request denied after committed revocation; live sessions reauthorize <=30 s. These are engineering goals pending capacity validation, not current measured service or contractual guarantees. Define alert thresholds and escalation ownership before on-call starts.

## Operational playbooks required before G3

| Event | Immediate action and follow-through |
| --- | --- |
| Suspected access leak | Disable affected delivery/feature, revoke credentials/sessions, preserve minimal evidence, security/privacy assessment, repair/test and notification decision |
| Accidental capsule eligibility | Freeze further recipient delivery and notices, inspect exact rule/claim/version, involve privacy/legal/product, acknowledge irreversible prior opening if any |
| False/disputed death claim | Freeze claim-derived rights/releases, retain narrowly scoped case evidence, independent re-review and neutral affected-party notice |
| Public rights/takedown complaint | Suspend publication/media, purge controlled caches, investigate/correct/appeal, explain external copy limitations |
| Corrupt/missing original | Quarantine affected output, compare independent verified copies, repair with provenance or report loss; never synthesize replacement evidence |
| Processor/provider outage | Pause adapter/assistance, respect Retry-After/budgets, maintain manual/local paths, avoid silently transferring to new vendor |
| Queue backlog/dead letters | Bound retries, inspect safe metadata, replay idempotently; recheck current policy/state/consent |
| Storage/region failure | Contain, restore from approved EU boundary, verify DB/object/key consistency, tombstones and privacy before reopening |
| Cost spike or payment failure | Rate-limit expensive new work with explanation, preserve authorized reading/export; never automatic content deletion |
| Company shutdown | Execute funded exit notices/export/support/legal-retention plan; no new unfunded term sales or unconsented archive transfer |

For each playbook assign primary/backup owner, severity, contact method, evidence capture, legal review and post-incident improvement. Incident notifications are governed by SECURITY_PRIVACY and applicable law, not by an invented blanket email rule. No external notifications or deployment is performed by this package.
