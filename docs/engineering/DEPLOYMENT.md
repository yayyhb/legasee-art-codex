# Deployment and operations plan

For WF-04 perspective filters, deploy API 0.10.0 before the matching local client. Revert the client first on rollback. Older servers reject the new criteria. Existing clients can keep sending title and year searches. Migration 010 already supplies the question link. The change requires no new database migration or changes to ZIPs and recovery directories. [Compatibility record](../review/m2-perspective-search.txt)

For WF-11, deploy the API and gateway that deliver the ZIP digest before the matching client. Revert the client first on rollback. To check a saved download, run `python -B tools/read_text_archive.py FILE.zip --checksum FILE.sha256`. Add `--restore NEW_DIRECTORY` to restore the verified bytes. Keep a trusted reference checksum separately for later comparisons. The operation reads the original ZIP once and uses the same bytes for verification and staging. [Recovery evidence](../review/m2-download-checksum.txt)

On the prepared Windows host choose a local destination under the intended user's control. `python -B tools/read_text_archive.py FILE.zip --restore NEW_DIRECTORY` writes `source.zip`, `archive.sqlite3` and `viewer/` in a privately staged directory, then renames it into place. A handled failure discards staging. Retry with the same unused destination. A successful destination is preserved on repeat. Abrupt process termination can leave private staging in the selected parent. The source package can be restored again to a fresh directory. [Recovery evidence](../review/m2-text-restore.txt)

For a downloaded v1 text selection, run `python -B tools/read_text_archive.py FILE.zip` from the checkout. Add `--viewer NEW_DIRECTORY` to regenerate the two offline pages under an existing writable parent. Verification and rendering use local Python and the checked-in template. The source ZIP remains available for another run. [Offline procedure and limits](../review/m2-offline-text.txt)

The [local runner](../../tools/run_private_archive.py) starts temporary PostgreSQL, Keycloak, SeaweedFS, NestJS and a browser client on loopback. It restricts its temporary Windows directory to the operator and SYSTEM and creates fresh credentials. Browser cookies are HttpOnly and SameSite=Lax. See the [README](../../README.md) for commands.

The API receives `LEGASEE_S3_PORT`, bucket-scoped `LEGASEE_S3_WRITER_ID` and `LEGASEE_S3_WRITER_SECRET`, plus `LEGASEE_INTAKE_PUBLIC_KEY`. The disposable supervisor initializes the quarantine bucket. With a public service identity supplied, the supervisor initializes only the bucket and provisions a scoped broker database login and a quarantine reader. In the default demo the supervisor discards its disposable private key at startup. The explicit single-profile reader fixture generates its key using the broker initializer instead. In test mode the supervisor also performs independent byte comparison.

Apply migrations 001 through 010 in order. Stopping the demo removes its temporary realm, database, bootstrap configuration and encrypted objects. To roll back the disposable environment, rebuild it with the matching earlier service and migrations. An in-place downgrade that dropped the session table would discard its source associations. Retry an interrupted completion with the same authorized session and manifest. Finalizing rows remain charged and recoverable by replay while their test environment exists. Automated reconciliation after loss of the client and durable backup/restore remain open.

For migration 010, deploy the updated ZIP builder and database function before enabling guided writing. Earlier perspectives have a null question link. To roll back guided writing, use the earlier client and API and retain the populated schema and updated export reader so saved answers keep their question. To rebuild an older local recovery database, restore its preserved source ZIP into a new directory with the current tool. [Life question model and compatibility](DATABASE.md)

Migration 007 adds memories and attributed perspectives. Existing person and media resources still require archive parents. The new perspective resource requires a memory parent. The API seals the perspective body with the existing intake public key. Titles and date ranges are permission-controlled database metadata. To revert the client and API, retain the populated schema and encrypted rows. Rebuild only disposable fixtures. Key recovery and full archive export remain open.

The runner applies each migration transactionally in a fresh cluster. Migration 003 creates the NOLOGIN role `legasee_validation_broker`. The acceptance fixture assumes this role for metadata operations. Only events committed after migration 003 enqueue work. Older uploads lack the authorization snapshot and stay quarantined. An attached broker claims due jobs and commits a private verdict. Uploads and older queued jobs need no data rewrite. Expired attempts become claimable after a delay of one, two or four seconds, with a maximum of three attempts. A later poll marks an exhausted job dead-lettered. Operator replay requires a future authorized workflow.

Migration 008 adds short-lived read requests and broker-only decryption handoff. Existing encrypted perspectives use their original envelope. To revert, stop the reader and use the earlier client and API with the existing schema. Keep the memory rows and their custodian key. The regular demo keeps its read control disabled without a configured key service. The explicit `demo --fixture-reader` option starts a synthetic same-profile reader with a disposable DPAPI key. For a dedicated profile, run `python -B tools/validation_service.py read CONFIG_PATH --operator-sid TRUSTED_OPERATOR_SID` in the broker account using the same verified configuration as the format worker. The reader uses PostgreSQL and DPAPI. It needs no new network listener or object-store credentials.

Migration 009 adds disposable export tickets under forced row-level security. The configured memory reader runs the checked-in Python ZIP builder using its own interpreter. Apply the migration before starting the updated reader. Each request expires after 45 seconds. The API waits up to 35 seconds for preparation, then checks current authority before returning an attachment. Only a request-specific encrypted response is held in PostgreSQL. Finished tickets are consumed once and expired rows are cleaned during polling or admission. Roll back the client, reader and API together and keep the populated schema and original encryption keys. Downloaded ZIP files are readable offline and outside server revocation.

## Dedicated local validation service

Use two standard local Windows accounts, each with a loaded profile. Run the operator and API in the first. Run the broker from a trusted checkout and pinned dependencies accessible to the second account. The broker needs its own pinned Node toolchain, Python, the local Go compiler and the API's locked dependencies. The automated disposable fixture uses one profile. The two-account WAV validation run passed here on 2026-12-11, including restart, missing key and revocation. [Execution record](../review/m1-key-custody.txt)

1. In the broker account run `python -B tools/validation_service.py init` once. It creates a new, ACL-restricted `%LOCALAPPDATA%/legasee-art/validation-keys` directory with a CurrentUser-protected v1 key and a public `identity.json`. Initialization refuses to overwrite an existing directory. Transfer only the public descriptor to the operator.
2. As operator, start `python -B tools/run_private_archive.py demo --broker-identity PATH_TO_PUBLIC_IDENTITY`. It checks that the SIDs differ and prints a temporary configuration path and the operator SID. The configuration contains disposable read and broker-login credentials and is readable by the broker.
3. In the broker account run `python -B tools/validation_service.py serve CONFIG_PATH --operator-sid TRUSTED_OPERATOR_SID`. Confirm the SID belongs to the designated operator. The service verifies the configuration owner, allowed ACL identities and its own public descriptor. It reads its wrapping key only for a current job. A missing key or failed integrity check leaves the source quarantined.
4. Stop the demo and broker after use. The operator removes the disposable database, objects and configuration. The broker removes its temporary staging on orderly shutdown. When retiring this fixture, the service custodian disposes of its private key directory after confirming that no remaining fixture objects require it. Recovery copies, rotation, abrupt termination cleanup and two-profile restore still need separate acceptance.

### Local malware screening

The optional scanner consumes its own queue. On a prepared Windows x64 machine run these commands under the test profile, or under the designated broker profile for a two-account demo.

```powershell
python -B tools/install_windows_toolchain.py --scanner-only
python -B tools/local_malware_scan.py --refresh-signatures
```

In the two-account demo, start `python -B tools/validation_service.py screen CONFIG_PATH --operator-sid TRUSTED_OPERATOR_SID` alongside the format worker. Both commands use the same verified operator configuration. The updater contacts the official ClamAV mirror for full CVD files. The broker copies the pinned scanner runtime and three databases into its private temporary directory. Refresh signatures and restart the screening process to adopt an update. A daily database older than three days, an incomplete snapshot or a scanner error prevents a successful result.

The scanner runs under a fresh capability-free Windows AppContainer, with one process, 2 GiB of job commit, 60 seconds of user CPU and 90 seconds of wall time. It receives one bounded, read-only synthetic input and the read-only scanner snapshot. The broker allows 120 seconds for the trusted launcher within a 150-second database lease. The worker receives no object-store credentials. Retry exhaustion leaves the encrypted source in quarantine. Use `python -B tools/run_private_archive.py screening-test` for the end-to-end positive host check. Rebuild the disposable cluster with the earlier migrations for rollback. [Screening evidence](../review/m1-malware-screening.txt)

The screening service first scans a generated WAV. Before each subsequent broker invocation it checks that the staged CVD files are present and that the daily database still has its startup version and is within the freshness window. A failed check stops polling before the broker can consume another attempt. Refresh the official signatures and restart the screening service to create a fresh private snapshot. Run `python -B tools/local_malware_scan.py --check-host` to repeat the startup check. The command reports Windows access denial (0xC0000022) separately from a signature problem.

### Two-account acceptance

Use the service's public descriptor from step 1. Both Windows profiles need their own trusted checkout or an installation protected from changes by the other account. The test expects the broker's standard local AppData directory under its registered profile. It uses generated media and fresh loopback services.

1. In the operator account run `python -B tools/run_private_archive.py custody-test --broker-identity PATH_TO_PUBLIC_IDENTITY`. After startup the runner prints a command and waits up to ten minutes for the broker.
2. In the broker account run the printed `python -B tools/test_validation_custody.py broker CONFIG_PATH --operator-sid TRUSTED_OPERATOR_SID` from its trusted checkout. Verify the operator SID independently. Each account writes only to its own profile. The operator grants the broker read access to the config. The broker grants the operator read access to a temporary reply directory. The service checks the owner and access rules on its key file and key directory at startup. An unexpected grant requires the custodian to review the existing permissions.
3. The operator tries to open the registered broker key file and requires Windows access denial. For the decryption test, the broker generates an additional RSA key through the service initializer, opens its protected bytes successfully and sends only the sealed disposable key. The operator checks its own DPAPI positive control and requires the cross-profile unwrap to fail. The intake API only uses the provisioned public identity.
4. The test submits a WAV in the browser, starts the service for one job, waits for it to exit, then repeats the upload with a fresh service process. A third upload exercises startup with the genuine public descriptor in a temporary directory missing the private key. Membership revocation precedes the final job claim. The operator checks both UI verdicts, the authorization denial, the private database state and the number of completion events. The custodian's original protected key must retain its hash throughout.

With one profile, `python -B tools/run_private_archive.py custody-fixture` runs the restart, missing-key and revocation sequence with a disposable key. Its DPAPI probe must decrypt in that profile. Only `custody-test` exercises two distinct identities. Both modes use the existing upload contract and apply the current migration sequence. Normal teardown removes the fixture services and handoff files.

## Environment plan

The validation account needs the pinned FFmpeg 9.0.2 Windows installation. For each matching structural upload, the launcher copies its executable into private attempt staging and verifies its binary SHA-256 before granting read/execute access to the new AppContainer. Allow about 101 MiB of temporary disk per concurrent decode for the executable. A missing or mismatched build prevents a positive result. Use the existing retry limits and reinstall the pinned tool to correct a damaged installation. Older structural results keep a null decode recipe. A rollback to a structure-only broker can record only the older level of evidence.

The standalone media test uses the installed Go 1.26.4 Windows x64 compiler under Program Files and the local Python interpreter in README. It compiles from checked-in sources with the module proxy disabled. The run creates disposable per-user AppContainer profiles and ACLs on its temporary files. Setup errors stop the run. Normal teardown removes the test profiles, staging, compiler cache and executables. An abrupt supervisor exit may require cleaning up its abandoned profile and staging directory. This fixture has no database migration or archive credentials.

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
