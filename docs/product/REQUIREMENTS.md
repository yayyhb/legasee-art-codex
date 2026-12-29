# Requirements and workflows

Status: normative product behavior. REQ identifiers are stable. A first local WF-01 subset implements synthetic sign-in, private workspaces and creator-controlled archive creation. See [implementation evidence](../review/m1-private-archive.txt) for coverage and outstanding requirements. R1 means first public release; C means a later independently gated capability.

## Traceable requirements

| ID | Requirement and acceptance outcome | Scope | Workflow | Required test |
| --- | --- | --- | --- | --- |
| REQ-01 | Verified account, recovery, private workspace; unrelated accounts cannot discover private titles, counts or objects | R1 | WF-01 | T-01 |
| REQ-02 | Living-person life archive; uncertain dates, relationships and self-claim handled explicitly; no presumed death | R1 | WF-01 | T-02 |
| REQ-03 | Local photo/video/audio/document/text intake; resumable quarantine; original bytes/checksum preserved and derivatives linked | R1 | WF-02 | T-03 |
| REQ-04 | Provider/scan/GEDCOM intake, capability-gated; preserve available provenance, dates and album information; duplicate suggestions never auto-delete | Local/scans R1; direct adapters and GEDCOM C | WF-03 | T-04 |
| REQ-05 | Timeline, search, labels, uncertain places/dates, multiple people and collections, all permission-filtered | R1 | WF-04 | T-05 |
| REQ-06 | Multiple attributed perspectives of one event remain distinct and editable by their respective controllers | R1 | WF-04 | T-06 |
| REQ-07 | Optional guided life questions, skip anytime; text, audio or video answer; no generative AI required | R1 | WF-04 | T-07 |
| REQ-08 | Family rooms and accepted invitations, per-object grants and explicit rights to contribute/manage/share/export | R1 | WF-05 | T-08 |
| REQ-09 | Manual film/slideshow/story presentation with genuine sources, captions, ordered segments and source credits | R1 | WF-06 | T-09 |
| REQ-10 | Minimal opt-in AI suggestions; separate provenance/review, withdrawable consent, no deceased simulation | Optional after G5 | WF-10 | T-10 |
| REQ-11 | Granular, expiring, revocable rights, ancestor constraints, restricted boundaries and separately scoped export | R1 | WF-05 | T-11 |
| REQ-12 | Time capsules with explicit recipient and release condition; neutral availability notice and recipient-controlled opening/declining | R1 | WF-07 | T-12 |
| REQ-13 | Versioned legacy instructions, accepted steward mandate, evidence review/dispute, bounded activation and revocation | R1 | WF-08 | T-13 |
| REQ-14 | Curated public historical exhibitions; rights/source review and distinction between fact, recollection and interpretation | R1 | WF-09 | T-14 |
| REQ-15 | No social-media rankings/likes/followers; corrections, reports and editorial contribution queue | R1 | WF-09 | T-15 |
| REQ-16 | Complete authorized portable archive, original media, metadata, relationships, provenance, presentation recipes and offline HTML | R1 | WF-11 | T-16 |
| REQ-17 | EU redundancy, integrity checks, tested restore, accountable exit plan; no unfunded indefinite guarantee or automatic cancellation deletion | R1 | WF-11 | T-17 |
| REQ-18 | Meaningful freemium; no private advertising, grief targeting or sale of memories; privacy/basic export not premium | R1 | WF-12 | T-18 |
| REQ-19 | German/English complete at public release, including notices/errors, accessibility labels and rights explanations | R1 | WF-01–WF-12 | T-19 |
| REQ-20 | Responsive desktop/mobile, Flutter iOS/Android proposal; intentional Chromecast/AirPlay and supported TV viewer | R1; native TV C | WF-06 | T-20 |
| REQ-21 | Accessible calm experience; WCAG 2.2 AA web target, native semantic parity, manual assistive/device testing | R1 | WF-01–WF-12 | T-21 |
| REQ-22 | Security/privacy program, documented processing grounds, rights handling, incident response, data minimization | R1 | WF-12 | T-22 |
| REQ-23 | Reproducible operations, asynchronous consistency, monitoring without content, rollout/rollback and restoration | R1 | WF-02/WF-12 | T-23 |
| REQ-24 | Source-preserving moderation, abuse/rights takedown, deletion and dispute controls without silently rewriting history | R1 | WF-09/WF-12 | T-24 |

All tests above are required future application tests. See [TESTING.md](../engineering/TESTING.md) for executable acceptance intent. Documentation review does not satisfy them.

## Common domain rules

“Account” is an authenticated user. “Person” is an archive subject and may have no account. A “workspace” is an authorization tenant; a “family room” is a circle of accepted users inside it. A relationship edge is descriptive and confers no rights. “Controller” below means the product's content-control account, not a conclusion about GDPR controller status. Legal processing roles are D-05.

Every private resource has a workspace, controller, one authorization parent (except archive roots), and `policy_mode = inherit | restricted`. All roots start restricted; new items start creator-only/restricted. Sharing requires an explicit reviewed action. A memory's perspectives and a presentation's sources each retain their own policy. A room or collection is not a second authorization parent. The full evaluation is in SECURITY_PRIVACY; do not use UI visibility as a substitute.

## WF-01 — account and living archive

Entry: authenticated, verified account; consent to applicable terms separately from optional processing. Create workspace and a private archive transactionally. Create a person record with `life_status=unknown` or `living` only as supplied, plus optional approximate dates. A verified self-link requires an explicit self-claim process, not a name/email match. Initial controller is creator. Profile completion and family invitation are optional. Exit: only creator sees the archive and can add genuine content. Account recovery must not automatically bypass MFA or capsule policies.

## WF-02 — local intake and preservation

Each new synthetic upload also enters the local malware queue regardless of declared MIME or format verdict. The service checks its private signature snapshot before requesting each job so that an expired daily database does not consume queued retries. Any scanner error, stale lease or changed authority leaves the source in quarantine. Positive acceptance on the target Windows isolation profile and promotion to private original storage remain open. [Screening evidence](../review/m1-malware-screening.txt)

A separate host fixture exercises a structural validator for canonical 8 kHz, mono, 16-bit PCM WAV. The authorized broker runs this check on a staged input under Windows isolation. For a structural match, it renews the lease and launches FFmpeg in a fresh AppContainer. A new positive verdict requires the SHA-256 of every decoded sample to match the canonical WAV payload. A decoder error leaves the job eligible for the existing bounded retry. [Validation fixture](../review/m1-media-sandbox.txt)

The local synthetic increment reaches encrypted quarantine. An archive controller can reserve a file, submit its bytes, inspect the session status, retry or cancel an incomplete upload. Completion queues one validation job. A broker claim or heartbeat requires the original controller's current rights and matching versions. The browser reports a pending result, a matching canonical PCM WAV or an unsupported format in German and English. A structural match keeps the original bytes in quarantine. Only the current uploader with the matching authority snapshot can read a verdict. Promotion remains open. [Intake scope and tests](../review/m1-quarantine.txt)

Entry: `contribute` on destination archive/collection and quota reservation. Client selects files and sees privacy and size limits. API creates `UploadSession` and a restricted `MediaAsset` in `quarantined` state, reserves bytes, gives scoped multipart upload instructions. Client sends bytes to a quarantine bucket; completion verifies actual size/hash/type and part manifest, never trusting client MIME. Malware/type/bomb checks run in an isolated worker before media processing. Keep validated original bytes and source metadata immutable; unsafe bytes remain inaccessible for a short retention period before deletion under D-07.

Create deterministic thumbnails, playback variants, optional captions and metadata candidates as separate objects. Review extracted EXIF/location before sharing. Only sanitized preview metadata can appear before `ready`. Exact duplicates within the same authorized workspace are suggestions; cross-tenant hashes must never reveal other users' holdings. Failed/cancelled/expired uploads release quota reservations and remove orphaned parts. Exit: `ready` media, with provenance and no broad audience. See the DATABASE state machine and T-03.

## WF-03 — providers, scans and genealogy

Entry: provider capability is approved/enabled, least-privilege user authorization, explicit item selection and a destination. Show available scopes and limitations. Import to staging, record `provider`, stable provider item/version where available, acquisition time and granted scopes, then follow WF-02. Retry with backoff; avoid logging provider URLs/tokens. Disconnect revokes/retires tokens and stops future jobs; imported lawful copies follow their own retention/deletion policy. Do not promise import of unavailable albums, metadata, DRM media or entire libraries.

Apple Photos/device picker and user-exported iCloud files are fallback paths, not a promise of general server-side iCloud access. Google Photos requires a current capability review; selected-item Picker access is the candidate, not an unrestricted historical Library API integration. Drive, OneDrive and Dropbox are separate adapters, each requiring D-04. Scans support manual orientation/date annotation and optional OCR as a separate consented suggestion. GEDCOM imports stage people/relationships with parser limits, private living people, provenance and explicit merge preview; never auto-link accounts or grant family access. Exit: reviewed restricted items, or an actionable partial-failure report.

## WF-04 — event, perspective and life questions

The local REQ-05 search can narrow results by the author's recorded text language and by whether a life question was linked at save time. Either filter requires access to the initial perspective. A hidden perspective qualifies for neither selection, even when its memory title remains visible. Turning off both filters restores the usual title and year search. [Perspective filter checks](../review/m2-perspective-search.txt)

The local REQ-07 text flow offers three editorial life questions in German and English. Questions start closed. The author can skip, pause, resume or write freely. Only saving with a question displayed links it to their restricted perspective. Both translations travel with an authorized text export. Audio and video answers depend on ready private media. [WF-04 life questions](../review/m2-life-questions.txt)

The local synthetic slice creates a restricted memory and one self-authored text perspective together. The creator chooses the text language and can supply an approximate year or leave the date unknown. The archive timeline displays authorized metadata and attribution. With a key service attached, the controller can explicitly open their own text. The service checks the complete archive path before opening the stored body and rechecks access before delivery. Ready-media links, revisions and multiple contributors remain open. [Local WF-04 record](../review/m1-manual-memory.txt)

The controller can search the selected archive by a literal fragment of a memory title. Every page includes only currently visible matches, in timeline order. The query stays in the request body. Opening a recollection and exporting the archive remain separate actions. [Local title search](../review/m1-title-search.txt)

The local REQ-05 search also accepts either or both inclusive year bounds, or a request for memories with an unknown year. The controller may combine these criteria with a title. Each page checks current access and applies all submitted criteria before counting out its results. [Year filter evidence](../review/m2-year-search.txt)

Entry: `contribute` to an archive. Create an event/memory with approximate temporal range, uncertainty and linked people/media. Record the event separately from one or more `Perspective` entries, each with author account or documented historical attribution. Contributors can correct their own perspective; editors can annotate or restrict for safety but cannot silently rewrite another author's testimony. Version substantive text and retain attribution; lawful erasure can remove versions. Link conflicting accounts without claiming adjudicated truth. A question library offers optional prompts such as childhood memories, influences, achievements, music and messages for future generations. Answers are normal restricted perspective/media resources; skipping creates no missing-profile penalty. Exit: attributed, searchable, authorized accounts with no inferred factual certainty.

## WF-05 — room membership and object sharing

Entry: resource controller or delegated `manage_access` within the allowed boundary. Invite a specific address/user to a workspace/room with purpose, expiry and proposed role; acceptance binds a verified account and creates membership. Invitations confer no content access before acceptance. Membership alone does not grant archive access. Select resources/capabilities, preview effective audience (including nested boundaries), explicitly confirm and create grants. `share` permits suggestions/approved contribution submission, not unrestricted grant management; only `manage_access` can create/revoke private grants and never broader than its delegation permits.

Contributors retain restricted personal submissions until they approve inheritance or explicit sharing. Revocation increments `policy_version`, invalidates sessions/receivers/manifests, cancels jobs and blocks subsequent delivery immediately at the gateway. Already downloaded data cannot be recalled. No email attachment of private content. Exit: audited grant and audience summary. Restricting or moving content must not accidentally broaden it; moves require audience diff and explicit confirmation.

## WF-06 — presentation and shared playback

Entry: `view` on every included source and `contribute` to the presentation destination. Manually choose/order genuine photos, video, text and audio; select transitions, captions and licensed music if permitted. Store a versioned recipe; render through FFmpeg using source/version hashes. Rendered video is a derivative, not an original. Before preview, playback, export and publication, recompute intersection of presentation and all included source rights for the particular action. Do not silently omit hidden segments from a published stable render: refuse with a non-leaking “presentation unavailable” outcome; author may create a new accessible version.

TV/cast begins only after an explicit device selection and a privacy warning about the shared screen. A short-lived receiver session is limited to the selected presentation and rechecks access. Stop/disconnect/revoke closes it. No archive browsing on a shared receiver. Notifications, capsule previews and unrelated photos are excluded. Fallback supported web/HDMI viewing is documented honestly, not labeled Chromecast/AirPlay support. Exit: source-attributed playback or safe denial.

## WF-07 — voluntary capsule delivery

Entry: creator controls all included resources, possesses rights to schedule them, chooses named recipients, a fixed UTC time (displayed with IANA timezone) or verified-death condition, and sees a release preview. Seal an immutable payload version plus release rule; explicit future-release grants apply only through this workflow. Capsule content remains under a restricted boundary and is excluded from archive/room exports and public publication. Creator can reopen/unseal a draft by invalidating the seal and reseal; a material change to rules/recipients requires a new sealed version. Before availability the creator may cancel; after an opening content cannot be recalled.

Scheduler marks only eligible recipients `available` after rechecking rule version, rights, holds and claim resolution. Sends neutral localized availability notice with no title/media or auto-preview. Recipients can snooze, decline or explicitly open; opening checks identity/rules and atomically records acceptance before issuing playback. Creator/export rights do not override a recipient's voluntary opening: another account must never open on their behalf. A recipient may revoke their acceptance for future delivery; downloaded copies remain. Exit: per-recipient state; notification success is not opening. No inactivity-trigger release.

## WF-08 — legacy mandate and claim

Entry: living creator configures versioned instructions and explicitly scoped resources/capabilities, nominates successors and alternatives, and successor accepts responsibility without immediate content access. Claimant submits evidence through a protected channel. Independent authorized reviewers check the applicable D-06 policy, conflicts and disputes; no AI verdict. Freeze release while contested. Notify creator and affected designated parties without leaking unrelated material, allow documented challenge period, then activate only the accepted mandate and rule version. Death verification is not a global person flag that grants access.

Existing third-party controller rights, erasure restrictions, capsule rules and legal holds survive. No password transfer. Reject/revoke claims reverses future delegated access and invalidates delivery, while recording irreversible prior downloads. Exit: bounded `activated` mandate or rejection/dispute. Unfunded or unverified arrangements stay disabled. Detailed state machines are in DIGITAL_LEGACY.

## WF-09 — public exhibition

Entry: creator voluntarily submits an explicit selection of authorized sources; private archive remains private. Build a sanitized public publication snapshot with source citations, historical attribution, dates, licenses, uncertainty and claim type (`fact`, `recollection`, `interpretation`). Remove precise private locations and third-party information unless cleared. Submit for independent editorial and rights review; reviewers cannot approve their own submission. Publication requires all source rights and consents, an approved snapshot hash and a second approval before activation. A changed snapshot invalidates approval.

Visitors browse themes, chronology, title or editorial selections without popularity signals. Community additions enter a review queue. Correction/report creates a trackable case; urgent rights/safety issue suspends the publication and removes public media delivery while investigated. Withdrawal stops future public delivery and indexing requests, with an explicit warning that copies/search caches can remain. Private source edits never silently update public snapshots; source removal/rights loss suspends dependent publication pending review. Exit: published, rejected, suspended or withdrawn snapshot with accountable history.

## WF-10 — optional assistance

Entry: an enabled consented feature, selected inputs and approved processor/cost boundary. Use deterministic guidance by default. AI output is a private suggestion linked to exact input versions, model/processor and consent record. User reviews and accepts into a separate derivative or annotation. Never accept invented facts, impersonation or rights decisions. Revocation cancels queued jobs and future processing and purges temporary inputs per policy; accepted derived edits are separately labeled and manageable. Exit: attributed suggestion/accepted derivative, or graceful fallback with all core functions intact. See AI_GUIDELINES.

## WF-11 — export, integrity and continuity

The local REQ-16 text export lets the recipient keep a separate checksum of the delivered ZIP. When the recipient supplies that file for offline verification, viewer regeneration or recovery, the tool checks the exact ZIP bytes and the archive's internal structure before publishing output. [Download checksum evidence](../review/m2-download-checksum.txt)

The local WF-11 text selection exports the initial self-authored perspectives of the current archive controller. It preserves their verbatim bodies, attribution, language, manual-entry provenance and date precision. Execution and delivery require the same current eligible selection. [Text export evidence](../review/m1-text-export.txt)

The recipient can verify a downloaded text selection locally. After checking package hashes, entity links, attribution and provenance, the offline tool can render both viewer languages into a new directory. A missing or inconsistent record stops the rebuild. [M2 verification record](../review/m2-offline-text.txt)

A recipient can restore that selection into a fresh offline workspace. It keeps the original ZIP and preserves the source author's role, linked records, recording timestamps, date uncertainty and verbatim text. An existing target stays intact. The browser opens static pages generated from the restored records. [Local recovery acceptance](../review/m2-text-restore.txt)

Entry: `export` authorization; owner selects full authorized archive or a smaller scope. Display exclusions and explain that full means complete within lawful, current authorization. Worker rechecks policy at start and delivery, writes an archive manifest and offline viewer, tests checksums and stores encrypted package temporarily. A separate export of a capsule payload requires its explicit creator authority; unopened recipients cannot export it. Export URLs are expiring and gateway-authorized. A revoked grant or deletion between creation and download invalidates package delivery. Authorized full export includes originals, metadata, relationships, citations and recipes; redactions are machine-readable. Restore/import of that portable format is validated with synthetic fixtures before R1.

Integrity/restore jobs compare stored checksums against original ingest checksums and retain audit outcomes; repair from a verified independent replica. User receives a factual incident notice if preservation is affected. Operational exit provides notice, self-service and assisted export and documented final handling; no promise of automatic custody by an unknown third party. See DIGITAL_LEGACY and DEPLOYMENT.

## WF-12 — subscription, rights and account lifecycle

Entry: authenticated requester, current authority and separate step-up verification for destructive or high-impact actions. Downgrade/cancellation moves to storage-over-quota/read-only where needed; existing material stays readable/exportable subject to rights. No automatic deletion caused by payment failure or cancellation. Explain limits before purchase and cancellation. The separately approved retention/closure policy must distinguish voluntary erasure, lawful retention, non-payment and business shutdown.

Privacy requests are authenticated without excessive evidence and tracked by case. Erasure first blocks delivery and queued work, enumerates objects/derivatives/public copies/indexes/exports/tokens and applies holds with narrow scope and explanation. Active copies are purged under D-07; backups age out on a published schedule and must reapply deletion tombstones on restore. Shared contributions are assessed individually; account deletion never claims ownership of other contributors' content. Incident response is a distinct audited case and follows SECURITY_PRIVACY. Exit: evidence-backed resolution, limited lawful retention or a reasoned escalation, never an unexplained silent deletion.

## Nonfunctional acceptance proposals

| Area | Initial acceptance target, subject to M0 capacity validation |
| --- | --- |
| API responsiveness | p95 < 500 ms for metadata reads at a specified 100 concurrent authenticated-user synthetic baseline; uploads/renders excluded; measure policy latency too |
| Availability | 99.9% monthly service objective for core read/playback, to be costed before any SLA |
| Recovery | RPO <= 24 h; RTO <= 24 h for R1 archival service, verified by isolated restore; explicitly account for latest unreplicated uploads |
| Permission revocation | Gateway blocks the next request after committed policy change; live receivers/streams revalidate at most every 30 s; no promise to recall buffered/downloaded bytes |
| Storage integrity | Ingest verification for every object; monthly complete inventory and rotating object reads completing coverage every 90 days; reconcile provider checksums against application SHA-256 |
| Accessibility | No unresolved blocking WCAG 2.2 AA issue in R1 critical paths; native/manual/device evidence required |
| Localization | No missing DE/EN critical-path messages, notices or labels; pseudo-locale overflow check |
| Security | Zero unresolved critical/high findings in R1 scope, including tenant isolation and media delivery |

Workloads, file limits, quota numbers, supported codecs and device matrices must be fixed in D-10/D-15 before promising them publicly. Targets here are not implemented SLOs or legal warranties.
