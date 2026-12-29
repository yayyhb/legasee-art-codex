# Test strategy and acceptance evidence

Run `python -B tools/run_private_archive.py text-test` for the local text path. It uses the same two synthetic OIDC sessions, browser, API, database migrations, disposable key and text reader as `test`. It checks that no upload session was created. SeaweedFS, media validation and screening are outside this run. Keep using `test` for the combined archive and upload path.

The WF-04 integration fixture covers T-05 and T-07 text search by language and life question status, including retired questions. T-11 checks that blocking a perspective between pages removes its match and continuation. T-19 and T-21 exercise the language switch, keyboard selection, empty state and reset. [Perspective search record](../review/m2-perspective-search.txt)

For the T-16 download check, the archive integration test saves the actual ZIP and checksum through the browser and feeds both to the offline reader. Standalone reader tests cover a different internally valid ZIP, a damaged ZIP with a matching checksum and malformed or missing checksum files. [Execution record](../review/m2-download-checksum.txt)

The local T-05 year-filter cases in the archive integration test cover one-sided and inclusive bounds, unknown dates, same-year pagination, invalid criteria, blocked rows and revocation between pages. The browser test submits by keyboard, corrects a reversed range, switches language and restores the complete timeline. [Year filter record](../review/m2-year-search.txt)

The local T-07 text cases use the normal archive test to exercise bilingual prompts, keyboard skip and pause, a failed catalogue request, explicit saving, retired keys, restricted perspective reads and the offline round-trip. The standalone reader also checks a mixed answered and free selection and malformed question metadata. [Life question test record](../review/m2-life-questions.txt)

For WF-11 / T-16 run `python -B tools/test_read_text_archive.py -v` and `python -B tools/run_private_archive.py test`. Recovery tests check stored texts, package identity, provenance, Windows file permissions, concurrent attempts and rollback midway through import. The browser fixture downloads the actual ZIP and opens the pages generated from the committed database with networking and JavaScript disabled. [Text recovery checks](../review/m2-text-restore.txt)

Run `python -B tools/test_read_text_archive.py --browser` on the prepared host to exercise the same offline browser checks on a generated ZIP independently of PostgreSQL and the identity service.

Run `python -B tools/test_read_text_archive.py -v` for the offline WF-11 checks. The cases include empty and 256-text selections, conflicting references, inaccurate dates and hashes, damaged ZIPs and an occupied output directory. The integration fixture checks a rebuilt viewer using the authenticated browser's actual download. [M2 test record](../review/m2-offline-text.txt)

The WF-04 title search cases exercise literal Unicode fragments, scoped cursors, hidden children and current membership on later pages. The browser fixture submits by keyboard, switches language with an active search and restores the complete timeline. [Title search execution record](../review/m1-title-search.txt)

The [text export fixture](../../tools/test_text_export.py) independently reads ZIP entries, verifies their SHA-256 values and checks scope, entity references, provenance and exact text. The browser test opens both downloaded offline pages with networking and JavaScript disabled. [WF-11 execution record](../review/m1-text-export.txt)

The same fixture exercises owner full-text delivery, a wrong resource chain, an invalid authentication tag, a missing disposable key, and revocation followed by reinstatement before execution or delivery. Browser coverage includes explicitly opening and closing text. [Owner read evidence](../review/m1-memory-read.txt)

The [manual memory fixture](../../tools/test_manual_memory.py) exercises WF-04 in the standard archive test, including competing retries, transaction rollback, private timeline pagination, rejection of a client-supplied author and independent decryption of the synthetic text. The browser test uses both UI languages and keyboard submission. [WF-04 execution record](../review/m1-manual-memory.txt)

The local screening checks exercise T-03 and T-23. The standard test covers queue integrity, record parsing and scope changes, including revocation while the scanner is running. A controlled clock tests signature expiry between two polls and records how many times the broker was invoked. The additional `screening-test` requires a real positive-path scanner receipt under Windows isolation. Database fixtures can exercise the result transaction independently. [Screening evidence and host acceptance](../review/m1-malware-screening.txt)

The catalog defines full acceptance. The [WF-01 evidence record](../review/m1-private-archive.txt) identifies the T-01/02/11/19/21/23 cases exercised against the local application. The [WF-02 intake record](../review/m1-quarantine.txt) covers the local T-03 quarantine subset and its access, language and retry checks. The package checker validates packaging separately.

The [validation queue test](../../tools/test_validation_queue.py) uses the broker role against uploads submitted through the API. It covers competing claims, expiry, retry exhaustion, revoked membership and a changed media version. The runner also compares the encrypted quarantine object's decrypted bytes with its original fixture. Its browser test observes both parser outcomes. Broker tests exercise integrity failures, result-event rollback and visibility after revocation. See the [integration record](../review/m1-validation.txt).

The [PCM decode record](../review/m1-pcm-decode.txt) covers the WF-02 full-track hash, bounded decoder output, incompatible launcher and conditional commit. T-03 and T-23 remain partial.

## Test environments and fixtures

The [custody test](../../tools/test_validation_custody.py) exercises WF-02 and D-11. Its one-profile mode checks restart continuity, refusal of a missing key, cancellation after revocation, and rejection of an overbroad configuration ACL. The dedicated-account run on 2026-12-11 verified those upload outcomes across service restarts and confirmed both a native access denial on the key file and a cross-profile DPAPI denial on a disposable test key. [Execution record](../review/m1-key-custody.txt)

The [Windows media sandbox fixture](../../tools/test_media_sandbox.py) checks file, process, memory and time boundaries on the actual host. The same loopback listener must be reachable by its control process and unreachable from the worker. After these checks, a separate executable evaluates a narrow PCM WAV format. Read the [host evidence](../review/m1-media-sandbox.txt) for the observed network outcome and limits.

Use synthetic media and fictional people, including two unrelated workspaces, overlapping user memberships, a living subject, a historical subject without an account, three conflicting perspectives, an inactive room member, expired invitation, accepted/unaccepted stewards, disputed claim, sealed capsule, a declined recipient, unresolved public rights and an expiring grant. Include accented/Unicode names, unknown/approximate dates, DST transitions, very long German text, unsupported media and malicious fixtures. Never copy real family archives, death certificates or production tokens into tests.

Unit tests cover policy evaluation/state/recipe/schema logic; integration tests use real PostgreSQL with actual RLS roles, object-store semantics, queue/outbox and local identity test issuer; API contract tests validate documented DTO/error/idempotency behavior; end-to-end tests exercise user outcomes; device/accessibility tests verify native and shared-screen behavior; resilience/recovery tests validate operations. Do not infer cloud S3 behavior from a local emulator alone.

## Acceptance catalog

| ID | Required scenario and observable pass condition |
| --- | --- |
| T-01 | Two workspaces with guessed IDs, lists/search/counts/thumbnails/exports. No private information crosses tenants; account recovery/MFA/invitation replay does not bypass authority; context resets on pooled DB connections |
| T-02 | Create living/unknown subject without death date/account; approximate date ranges round-trip; relation adds no rights; unauthorized self-claim and life_status patch fail; inactivity cannot activate anything |
| T-03 | Resumable multipart, retry/reorder/partial completion, incorrect bytes/hash/MIME, traversal filename, malware/bomb and oversized file. Quarantine never delivers; original SHA-256 unchanged through derivatives; expired/orphan parts/reservations cleaned exactly once |
| T-04 | Every enabled adapter: selected scope, expired/revoked token, API restriction/rate-limit, partial import, retry deduplication and missing metadata. Unsupported adapters clearly disabled. GEDCOM parser limits, living privacy, merge preview and no account linking; local/scan fallback remains usable |
| T-05 | Timeline/search/filter/pagination with hidden entries/people/tags and approximate dates. Stable ordering; no invisible-title/count leak; metadata corrections retain raw original values |
| T-06 | Three authors disagree on one event. Separate perspective and attribution persist; one cannot rewrite another's text; edits create attributed revisions; moderation/erasure do not fabricate replacement testimony |
| T-07 | Answer/skip/pause guided questions with text/audio/video using AI disabled. No penalty or disclosure from skipped questions; answer remains creator-restricted until explicitly shared |
| T-08 | Accept/reject/expire invitation with matching verified identity; no content before acceptance. Room roles and memberships do not open restricted items; removal/role change invalidates effective room grants and active sessions |
| T-09 | Manually render a multi-source film/slideshow with captions/credits and licensed audio. Original hashes unchanged. Source version change yields stale render; any source right lost blocks full stable playback/export; no hidden source segment delivered |
| T-10 | Core complete with AI disabled. Per-feature consent absent/withdrawn/stale, processor disabled, budget exceeded, malicious OCR instructions and impersonation prompts. No request without authorization, no invented source/fact/persona, no original replacement; reviewed output labeled, graceful manual fallback |
| T-11 | Canonical capability matrix below, inherited denies/restricted boundaries, expiry/room/move races, direct invite without ancestor-title leak, step-up and delegation ceilings. Revoke during render/export/cast; next gateway request denied and active session authorization refresh <=30 s. No claims about already-buffered bytes |
| T-12 | Fixed-time and verified-death capsules, DST ambiguity, clock skew and repeated eligibility events. No early release/no inactivity trigger. Notice contains no title/media; snooze/decline respected; explicit bound-recipient opening only; archive export and room grants cannot open sealed payload; withdrawal after opening blocks future delivery |
| T-13 | Exact accepted mandate, missing/forged/conflicted evidence, stale instruction, two independent reviewers, notice/challenge window, dispute and appeal. No activation before every condition; disputed activated claim freezes derived rights; third-party restrictions/capsule choice survive; replay cannot resurrect revoked authority |
| T-14 | Submit sanitized historical exhibition with sources/claim labels/rights; self-approval and changed-hash approval rejected. Unresolved/expired rights block publication. Private edit never auto-publishes; source removal suspends dependent public delivery; public API leaks no private IDs/location/tokens |
| T-15 | Browse editorial/theme/date/title results; no likes/followers/trending/popularity sorting or grief-driven notifications. Submit correction/contribution/report; receive safe receipt, editorial review and visible approved correction/appeal outcome |
| T-16 | Full authorized export includes original hashes, graph, uncertainty, citations, provenance, presentation recipes and safe exclusions. Open HTML after extraction with no account/network; no remote requests, unsafe HTML or path traversal. Round-trip into empty workspace defaults restricted; no live grants/legacy/capsule/publication reactivation. Large split-volume export/download resumes and checks hashes |
| T-17 | Simulate primary object loss/corruption and credential isolation; detect mismatch, repair only verified copy, restore DB/object versions/keys. Measure RPO/RTO, reapply deletion tombstones before service. Cancellation never sends deletion; continuity/exit export exercise works within cost/capacity budget |
| T-18 | Meaningful free plan, over-quota downgrade/payment failure, out-of-order webhooks, idempotent quotas and payer transfer. Read/basic export/privacy controls work; no automatic deletion/private ads/pay-to-erase or extra content rights from payment |
| T-19 | All R1 critical paths/notices/errors/export viewer in DE/EN, German expansion, plural/date/Unicode/timezone correctness; language switch preserves work and user-authored text is not silently translated |
| T-20 | Real supported Flutter iOS/Android, desktop and TV/cast/AirPlay combinations. Pair wrong device, device asleep/network change, expired credential, sender departure, source revocation and stop/disconnect. Receiver sees only selected presentation, never whole archive/notifications; unsupported environments disclosed |
| T-21 | Keyboard-only and screen-reader upload/share/presentation/capsule/export/privacy paths; zoom/reflow/large text/reduced motion, focus order, semantic labels, captions and remote focus. Automated scans plus manual users/devices; no unresolved blocking AA issue in R1 scope |
| T-22 | Processing/consent inventory, authenticated rights intake/alternative verification, request due handling, erasure/holds/backups/third-party contribution assessment. Trace sensitive strings across logs/analytics/AI outputs: absent outside authorized storage. Breach tabletop and notification decision evidence |
| T-23 | Build from clean checkout, schema expand/contract, expired worker lease/replayed outbox, dependency outage, queue backlog, secret/key rotation, failed deploy/rollback and isolated restore. No duplicate grant/notification/bill or resurrected deletion. Load test measures p95/service targets and cost with specified workload |
| T-24 | Abuse/rights/privacy report, urgent public suspension, correction, erasure and appeal. No private exposure through report receipt. Retained metadata/historical annotations are minimal and lawful; withdrawn public delivery stops and external-cache limitation is explained |

## Minimal capability matrix — expand with generated cases

| Actor/scenario | View | Export | Manage access | Activate legacy | Publish public |
| --- | --- | --- | --- | --- | --- |
| Resource controller on own ordinary item | Yes, subject to denies/holds | Yes, subject to holds | Yes within scope | Only through independent process | Submit only; independent reviews required |
| Workspace/billing owner on another's restricted contribution | No | No | No | No bypass | No |
| Accepted room viewer with explicit room view grant | Ordinary included items only | Only explicit export grant | No | No | No |
| Expired/revoked/non-member account | No | No | No | No | No |
| Designated but unactivated steward | No new right | No new right | No new right | Can submit claim | No |
| Activated steward | Exact scope only | Exact scope only | Only if explicitly mandated | Cannot self-approve | No automatic right |
| Capsule recipient before opening | Neutral invitation only | No payload | No | No | No |
| Capsule recipient after explicit opening | Capsule-bound scope only | Explicit capsule export grant only | No | No | No |
| Curator/rights reviewer | Submitted review material only | Review evidence only as scoped | No private grant power | No | Independent workflow only |
| Job service/TV receiver | Task/session scope only with recheck | Export job only | No | Scheduler cannot self-approve | Publication job only after reviews |

Parameterize capability × principal × resource kind × policy mode × ancestor deny × membership/time × domain state. Include adversarial combinations: closest restricted boundary under inherited deny; room becomes inactive between preview and commit; a direct child invitation with invisible parent; resource controller blocked by hold; source grant expires mid-manifest; staff role expires mid-review; revoked consent after processor return.

## Failure injection and meaningful evidence

For local M1, exercise D-11 rotation and isolated key recovery with synthetic originals. Require matching original hashes and current revocations/tombstones before reopening access. Under D-15, verify that a stale lease cannot publish after reassignment. From the actual media sandbox, check denial of network and loopback, credential and cross-job reads, out-of-scope writes and resource-limit violations. Fail closed if the sandbox cannot start. The [G0 record](../review/m0-review.txt) lists the platform probes already run and the still-pending T-03/16/22/23 product evidence.

Use a controllable clock for scheduling and challenge periods, plus real-time integration checks. Inject crashes between state transaction and enqueue, after object creation before metadata commit, after grant activation before notice and before export delivery. Assert bounded cleanup and idempotent replay. Validate actual cloud provider multipart/checksum/versioning/retention semantics in isolated staging.

Archive tests use independent hash verification and a clean offline browser, not the same code path generating and “checking” its own output. Restore exercises must recover from independently controlled storage, including keys and object versions, not merely read the production bucket again. Record measured data loss window and recovery time rather than repeating targets.

For performance, declare dataset size, media distributions, concurrency, regions/network, warm/cold cache, duration, queue depth and cost. Initial target: metadata p95 <500 ms at the specified 100 concurrent authenticated-user synthetic workload; RPO/RTO <=24 h. Change targets only through documented decision and truthful product claims.

## Evidence and defect policy

Each test record: ID, requirement/workflow, commit/build, environment/version/device, synthetic fixture, method, expected/observed result, artifacts, reviewer/date and follow-up. Redact secrets and personal data from screenshots/traces. Failed/blocked/not-run are distinct from pass. Link evidence in ROADMAP gate records; run only affected checks plus required release suites, broadening when failures/new risk justify it.

Zero unresolved critical/high security findings and no blocking accessibility/rights/capsule/legacy/export-integrity defects in R1. Known lower-severity issues need owner and transparent mitigation, without waiving invariants. Product owner cannot convert unrun tests into passes. A feature flag is not an excuse to leave reachable unsafe endpoints.
