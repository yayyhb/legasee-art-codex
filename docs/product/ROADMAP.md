# Roadmap, decisions and release gates

Local M2 decision, 2026-12-16, WF-04 / REQ-05 and REQ-07. Filter by language and life question status using metadata from the visible initial perspective. Retiring a question preserves its existing answers in search. Additional perspectives will need an explicit matching rule when introduced. [Scope and checks](../review/m2-perspective-search.txt)

Local M2 decision, 2026-12-12, WF-11 / REQ-16. Offer an optional checksum file with each authorized text ZIP. Verify the complete download in the local client and allow its separately saved checksum to identify the exact ZIP during recovery. [Implementation and test record](../review/m2-download-checksum.txt)

Local M2 decision, 2026-12-12, WF-04 / REQ-05. Extend private memory search with inclusive year bounds and an explicit choice for undated memories. Use the existing authorized search path for combined title and year criteria. [Test and compatibility record](../review/m2-year-search.txt)

Local M2 decision, 2026-12-12, WF-04 / REQ-07. Offer a bilingual, versioned editorial question catalogue for private text memories. Keep browsing state in the open form and attach the chosen question only on save. Carry the wording through WF-11 export and recovery. Audio and video answers depend on the private media workflow. [Implementation and test record](../review/m2-life-questions.txt)

Local M2 decision, 2026-12-12, WF-11 / REQ-16. Re-import a v1 text selection into a fresh offline workspace using the SQLite library included with the pinned Python runtime. Preserve the supplied ZIP, export-local relationships, source attribution and provenance. Publish the directory after reading the committed records back. A live application import and the round-trip of original media remain open. [Text recovery record](../review/m2-text-restore.txt)

Local M2 decision, 2026-12-11, WF-11 / REQ-16. Verify existing self-authored text ZIPs offline and rebuild their DE/EN viewer from checked data. The owner can check an export independently of the running service. Re-import into an isolated workspace and media round-trip remain open. [Offline verification](../review/m2-offline-text.txt)

Local WF-04 engineering decision, 2026-12-07. Implement REQ-05 title search on the existing protected memory rows. Submit the term in a read-only POST and bind each cursor to the term and archive. Broader metadata search and ready-media playback remain open. [Title search record](../review/m1-title-search.txt)

Local WF-11 decision, 2026-12-06. Ship the controller's own text memories as a scoped legasee-portable/1 ZIP. Use a short-lived encrypted handoff and a script-free DE/EN viewer. Refuse an oversized selection in full at the local limit of 256 memories. Full archive export with original media and re-import remain open. [Text export record](../review/m1-text-export.txt)

Local D-11 engineering decision, 2026-12-06. Deliver a self-authored text only after explicit open through the trusted broker. Each read uses a ten-second request, an in-memory response key and a fresh authority check at delivery. Dedicated-account text reading and key recovery remain open. [Owner read evidence](../review/m1-memory-read.txt)

Local M1 engineering decision, 2026-12-05. Allow self-authored text memories independently of media promotion. Use the existing public wrapping key for the body, server-bound authorship and a restricted timeline. This increment supports year precision and unknown dates. The target-host scanner check still reports 0xC0000022. [WF-04 record](../review/m1-manual-memory.txt)

D-15 local engineering decision, 2026-12-03. Screen new synthetic uploads using a separately pinned ClamAV process with a private signature snapshot. Keep the queue and evidence independent of the format verdict. Acceptance requires a real isolated scan before work can rely on a malware result for private original promotion. Windows library loading and separate-account acceptance remain open. [Screening evidence](../review/m1-malware-screening.txt)

D-15 follow-up, 2026-12-04. Stop the screening service before its next claim when its staged daily signatures expire. Restarting with a refreshed snapshot preserves the retry budget of waiting uploads. [Screening service operation](../engineering/DEPLOYMENT.md#local-malware-screening)

G0 passed on 2026-12-02. On 2026-12-11 the owner approved G1 project progression into local synthetic M2 development. Technical G1 checks remain partial. G2–G5 await review. [G0 assessment](../review/m0-review.txt) · [G1 owner decision](../review/g1-owner-decision.txt)

M1 includes local sign-in, private archive creation and one-part uploads to encrypted quarantine. The fixture uses a 1 MiB file limit, a 4 MiB workspace budget, at most 64 charged sessions and a 15-minute incomplete-session lifetime. These are reversible local D-10 test settings. D-10 product limits remain open. The remaining WF-02 dependencies include broader media safety checks and authorized promotion to private original storage. [Private archive evidence](../review/m1-private-archive.txt) · [Quarantine evidence](../review/m1-quarantine.txt)

Local D-11/D-15 implementation decision, 2026-12-03. Record the canonical PCM structure check as a private verdict on the job. Keep accepted and unsupported bytes in quarantine. A 30-second renewable lease fences execution and result commit. Recheck the original authority snapshot before returning a verdict. The original fixture used a disposable same-profile key. Key recovery and authorized promotion require further evidence. [Integrated validation record](../review/m1-validation.txt)

D-15 local PCM recipe 1, 2026-12-03. After structural validation, a separately isolated FFmpeg 9.0.2 process decodes the complete track. The broker records a private recipe version after the decoded and original PCM digests match. Successful isolated malware screening and authorized promotion remain open. [Decoder evidence](../review/m1-pcm-decode.txt)

## Milestones

WF-02, D-11 local acceptance, 2026-12-11. The operator could neither open the broker's key file nor decrypt its disposable DPAPI test key. The broker validated two browser WAV uploads across a restart with the same protected key. A missing key left the third job pending until revocation cancelled it at zero attempts. [Key custody record](../review/m1-key-custody.txt)

D-10/D-15 fixture choice, 2026-12-02. The first isolated format check is limited to generated PCM WAV with a 44-byte canonical header at the existing 1 MiB test ceiling. Local worker settings are one process, 96 MiB committed memory, two seconds of user CPU time and a five-second wall deadline for this validator. Production format support and budgets remain open. [D-15 host evidence](../review/m1-media-sandbox.txt)

| Milestone | Outcome | Main requirements | Entry / exit |
| --- | --- | --- | --- |
| M0 — baseline and feasibility | Reconcile source gaps; resolve foundational architecture/auth/storage/rights/cost choices; approve threat model and first slice | REQ-01/11/17/22/23 | This package / G0 |
| M1 — private vertical slice | Synthetic sign-in, workspace/living archive, quarantine/original/media pipeline, manual memory, owner-only playback, first portable export and actual local commands | REQ-01–03/05/16/19/21–23 | G0 / G1 |
| M2 — private collaboration alpha | Attributed perspectives/questions, rooms, granular rights/revocation, manual presentation, offline archive format round-trip, robust operations | REQ-05–09/11/16/17/19/21–24 | G1 / G2 |
| M3 — first public release R1 | Complete DE/EN core, reviewed legacy/capsules, curated public exhibitions, billing, privacy/erasure, real casting/TV acceptance and operational readiness | All R1 scope below | G2 / G3 |
| M4 — capability expansion | Provider adapters, GEDCOM, native TV clients or funded archive-term plans independently approved and enabled | REQ-04/17/18/20 | G3 / per-capability G4 |
| M5 — optional assistance | Feature-by-feature OCR/transcription/translation/suggestions if useful and approved; manual product remains complete | REQ-10 | G3 / per-feature G5 |

M4 and M5 can be planned independently after G3, but each capability needs its own evidence. A failed provider or AI review must not prevent the rest of the private archive working. Do not silently drop an R1 requirement to claim an early release: either meet G3 or have the owner approve a revised scope across all documents before public launch.

## R1 scope and deferred capabilities

R1 includes private living archives; local files/external-disk files and uploaded scans; genuine media/text; manual timeline/search; multiple perspectives; optional deterministic life questions; rooms and granular rights; manually composed films/slideshows; recipient-led time capsules and bounded legacy activation; curated historical exhibitions and correction flow; portable originals/structured data/offline HTML; meaningful freemium; DE/EN; privacy/accessibility/recovery; Chromecast/AirPlay plus a supported paired TV web viewer. Every enabled function must be real and tested.

R1 does not require unrestricted cloud-library imports, which cannot be promised. Direct Google Photos, Apple device/iCloud-related flows, Drive, OneDrive and Dropbox integrations each need approved current capabilities and G4. User-selected file exports remain the baseline. GEDCOM imports, native TV store apps, long-term prepaid tariffs and all AI are separately gated expansions. Preserve their requirements and honest disabled/unsupported states rather than implying completed integration.

## Human roles and accountability

Named individuals/organizations must be assigned at M0; titles below are responsibilities, not staff already hired. Product owner approves scope/principles. Technical lead owns model/contracts and implementation decisions. Security lead owns threat/risk review. Privacy/legal lead owns processing/succession/public-rights review. Archive/operations lead owns fixity, restore and exit. Accessibility/localization lead owns DE/EN and assistive testing. Finance lead owns costs/reserves. Editorial and rights reviewers own independent publication decisions. Release owner assembles evidence; they cannot self-certify every specialist gate.

## Decision register

The [M0 record](../review/m0-review.txt) resolves the local portions of D-01/02/03/05/11/15. The requesting product owner is accountable for the remaining decisions and for securing the indicated specialist reviews at their respective gates. Production portions remain open.

| ID | Open decision | Accountable roles | Required before / affected area |
| --- | --- | --- | --- |
| D-01 | Validate proposed Flutter/Next.js/NestJS/Postgres stack, versions, package manager/ORM, contracts/toolchain and maintenance policy | Technical lead | G0; ARCHITECTURE, DATABASE, DEPLOYMENT |
| D-02 | OIDC provider, EU processing, MFA, recovery, verified invitations and self-claim process | Security + privacy + technical | G0 identity design; G1 implementation |
| D-03 | EU primary/replica/backup vendors/regions, subprocessors, keys, contracts, account isolation and transfer assessment | Privacy + operations + security | G0 architecture; G3 production |
| D-04 | Current scopes, terms, approval, quotas, native entitlements and metadata for each provider/GEDCOM format | Technical + privacy | G4 per adapter; unsupported until then |
| D-05 | Processing role/grounds map, minors/guardian policy, sensitive material, DPIA/DPO assessment and DE/EN notices | Privacy/legal + product | G0 initial risk boundary; G3 full sign-off |
| D-06 | Succession jurisdiction, evidence, notice/challenge windows, disputed claims, steward fallback and release legality | Privacy/legal + product | G3 before real legacy/capsule activation |
| D-07 | Retention for quarantine, temporary exports, evidence, revisions, logs/audit, backups and deletion tombstones; holds and request deadlines | Privacy + archive/ops | G2 tested policy; G3 approved customer terms |
| D-08 | Plan allowances/prices, currency/tax, payment processor, unit economics and optional long-term reserve model | Finance + product + legal | G3 basic plans; G4 prepaid terms |
| D-09 | Funded continuity, cancellation custody/read-only policy, closure/notice/assisted export, shutdown and insolvency arrangements | Finance + archive/ops + legal | G3 initial funded plan; G4 long-term commitments |
| D-10 | Storage/upload/export/volume limits, format/codec support, rate/abuse limits and workload/load-test baseline | Technical + operations + product | G1 initial local limits; G3 public limits |
| D-11 | Server-managed encryption disclosure, key recovery and rotation; whether E2EE or optional encrypted export is later feasible | Security + technical + archive/ops | G0 server-key baseline; optional features disabled absent review |
| D-12 | Public exhibition rights, citation standard, personality/portrait rules, notice-and-action/moderation duties and appeal policy | Editorial + rights + legal | G3 |
| D-13 | Repository/contributor licenses, user-content terms, music/codec/FFmpeg obligations and offline-viewer distribution | Legal + technical | G1 dependency review; G3 full distribution |
| D-14 | Optional AI processors/model versions, data location, no-training terms, deletion evidence, consent and cost limits | Privacy + security + product | G5 per feature; all disabled beforehand |
| D-15 | Queue/runtime/orchestration, cast/AirPlay SDKs, receiver auth renewal and actual device/OS/browser compatibility matrix | Technical + security + accessibility | G0 queue/runtime proposal; G3 device evidence; G4 native TV |
| D-16 | Brand/domain/trademark availability, public copy, support ownership, accessibility feedback and launch territories | Product + legal + accessibility | G3; no availability claim in this package |

## Gate register

Each gate record needs version/commit, environment, test results, reviewer/date, exception/risk resolution and evidence links. No waiver may quietly contradict an invariant. Targets are acceptance proposals until reviewed; customer promises need separate legal/finance approval.

### G0 — baseline and build authorization

PASSED on 2026-12-02. The product owner confirmed the baseline and M1 scope and delegated the remaining G0 decisions to Codex. The resulting design review approves tenancy, resource policies, keys, queue and worker isolation for the local synthetic slice. External service budget is EUR 0. See the [dated assessment, evidence and residual risks](../review/m0-review.txt), section 7. Implementation and acceptance tests enter at M1.

### G1 — private vertical slice

APPROVED FOR DEVELOPMENT on 2026-12-11 by the requesting product owner. This decision authorizes local synthetic M2 work. Technical acceptance is partial. [Owner decision, verified scope and outstanding evidence](../review/g1-owner-decision.txt)

Technical acceptance criteria include reproducible local clients, API and schema with committed lockfiles, migrations and OpenAPI. T-01/02/03 and initial T-05/16/19/21/22/23 must pass on synthetic data. The original hash must survive upload, processing and export. Verify quarantine isolation and second-workspace denial on every implemented route. Review identity recovery, dependency licenses and initial D-10 limits.

### G2 — collaboration beta readiness

NOT PASSED. T-05–09/11/16/17/19/21–24 pass for implemented private scope; complete rights matrix, room/member/move/revocation races, source-rights intersection and offline archive round-trip verified. D-07 retention/deletion design is exercised. Isolated restore succeeds with deletion tombstones; load baseline is specified and measured. Accessibility/localization review on private critical paths has no blocking issues. Any real-user private beta additionally needs privacy/security/legal approval of its actual processing and terms; “beta” does not exempt it from G3-relevant protections.

### G3 — first public release R1

NOT PASSED. Requires G0–G2 plus all R1 REQ acceptance. T-01–09 and T-11–24 pass in release scope; T-10 proves core no-AI operation while AI stays disabled. D-05/06/07/08 basic plans/09/12/13/16 resolved, plus production portions of D-01/02/03/10/11/15. Privacy/legal sign-off, processing register/notices/contracts and documented DPIA assessment; independent security test with no unresolved critical/high findings; actual erasure/hold handling; independent legacy/public reviews and dispute/takedown drill; funded cost/continuity/exit plan; documented on-call/support; isolated EU recovery, key recovery and shutdown-export exercise; actual DE/EN human review; manual assistive tests; real Chromecast/AirPlay/TV matrix with no access weakening. No public ranking or private ads. Release owner links evidence and specialist approvals before deployment authorization.

### G4 — individual non-AI expansion

NOT PASSED. Per-capability ID and version. Providers/GEDCOM need D-04 scope/terms/parser approval, T-04, revocation/rate-limit/privacy tests and truthful UI. Native TV needs auth/privacy/device/accessibility acceptance. Archive-term plans need D-08/D-09 funded reserves/legal/custody review. Re-run affected regression tests and update docs/support. One adapter's approval does not enable every provider or all media metadata.

### G5 — individual optional AI feature

NOT PASSED. Requires D-14 plus AI_GUIDELINES, T-10 and affected privacy/security/accessibility/cost tests. Record exact feature/model/processor/scope; no-training and deletion terms verified; optionality/manual fallback, consent withdrawal, provenance and non-impersonation proven. This does not authorize new AI feature categories or deceased simulation.

## Suggested backlog order

Begin with a synthetic two-workspace fixture, resource policy evaluator and original intake/export before optimizing presentations. Then add perspective authorship, room invitations/grants and source-bound presentation playback. Only after those boundaries are proven add capsule scheduling and claim-driven delegation. Keep public snapshots separate from private roots from their first migration. Add actual device adapters and billing without bypassing the same policy engine. Finish R1 evidence and operations before activating optional adapters/AI/long-term plans.

No estimate is supplied because team capacity, vendor choices, policy decisions and compatibility are unresolved. At M0, create a dependency-based estimate with contingencies and update it from working slices, never from document count.
