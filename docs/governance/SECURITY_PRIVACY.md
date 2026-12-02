# Security, privacy and rights

Status: mandatory design requirements and review tasks; no assertion of compliance or tested protection. GDPR applicability, legal bases, provider terms and national succession/personality rules need qualified review before G3. EU infrastructure alone is insufficient to establish compliance.

## Data classification and minimization

For local M1 the owner delegated D-05 on 2026-12-01. Use generated fixtures, a local Keycloak realm and private local database and object storage. The [M0 processing map](../review/m0-review.txt) records destinations, allowed operational fields, excluded data and the reviews required before any real-user pilot.

The local WF-01 client retains tokens in memory and checks origin and CSRF tokens on writes. The API verifies bearer tokens, queries the issuer for active status and binds verified issuer/subject to a preseeded active account. The [first acceptance record](../review/m1-private-archive.txt) lists the tenant and object boundaries exercised. This fixture uses loopback HTTP and synthetic credentials. MFA/recovery, real-user processing and production session security require their later reviews.

| Class | Examples | Required treatment |
| --- | --- | --- |
| Public approved | Sanitized exhibition snapshot/credits | Separate publication path, rights review, takedown and bounded caching |
| Private personal | Archives, perspectives, relationships, original media, location | Authenticated policy-checked storage/delivery; exclude from public indexing/telemetry |
| Highly sensitive | Death evidence, claims, disputes, private messages, special-category content | Separate encrypted evidence/payload storage, narrow case access, step-up and audit |
| Secrets | Session/receiver tokens, OAuth refresh tokens, keys | Vault/hash as appropriate, rotation and least privilege; never narrative/log fields |
| Operational | Job IDs, timings, error codes, checksums | Minimize and retention-limit; hashes/IDs can still be personal in context |

Collect only needed information. Precise location is optional; do not infer relationships, health, religion, grief state or biometrics. No face recognition in the baseline. A historical/public subject may still involve living relatives and rights holders.

## Canonical private authorization algorithm

Evaluate at every list/detail/search/thumbnail/playback/segment/export/job/publication path. A preliminary “can see archive” check is insufficient.

1. Authenticate account/service; require active account and active workspace membership for private user operations. Validate workload identity and exact job scope for workers. Billing ownership, staff employment, family relationship and an unactivated legacy designation provide no content capability.
2. Load resource and ancestor chain in the same workspace. Reject deleted/blocked resources and applicable ancestor blocks, legal delivery restrictions and revoked sessions. Prevent ancestry cycles and uncontrolled cross-links.
3. Resolve the requested capability (`view`, `contribute`, `edit`, `share`, `manage_access`, `export`, `delete`, `manage_legacy`, `publish`). Resolve direct account and active room principals at the current time. Explicit applicable denies on the resource or inherited from any ancestor take precedence over allows and controller/delegation defaults. Restricted boundaries do not suppress a valid ancestor deny.
4. Determine the nearest restricted boundary between the resource and root. Ignore ancestor **allow** grants above that boundary. Collect direct allows and applicable descendant-inheritable allows from that boundary down, together with the target controller's implicit rights and valid, exact LegacyDelegation scope. An `opened` CapsuleRecipient can supply only its exact sealed-version release capabilities (view and optional explicit export), subject to step 6; available/snoozed/declined recipients supply none. A controller of an ancestor has no implicit capability on someone else's restricted child. A grant without `inherit_to_descendants` applies only to its own resource.
5. Check expiry, not-before, issuer/delegation ceiling and active principals. `manage_access` delegation cannot exceed the issuer's scope or cross a restricted boundary without that resource controller's approval. `share` only permits a proposal. `publish` permits editorial submission, not public activation. Resource controller defaults remain subject to explicit denies and domain/hold gates; do not permit self-lockout without a recoverable warning/confirmed support procedure.
6. Apply domain gates: quarantine not deliverable; capsule recipients need release eligibility **and their own explicit opening**; only creator can manage sealed payloads before release; disputed legacy claims freeze derived rights; published output requires approved current snapshot/rights. Steward powers do not override third-party controllers or capsule opening.
7. For composite content, evaluate the same action on every dependency: a collection view needs visible items; presentation playback requires `view` on every source; export requires `export`; publication requires cleared `publish` plus editorial rights. Redact invisible labels in mixed lists. Do not return a stable render containing hidden segments. Citation/evidence metadata has its own safe disclosure rules.
8. Recheck current policy epoch/version at async execution **and** delivery, including render/export download and live receiver refresh. Log decision metadata, not content. On uncertainty, deny safely.

Directory traversal may show an authorized child through a direct invitation without exposing a hidden ancestor's title. It does not grant ancestor browsing. “Complete export” means all objects within explicit lawful export authority, with non-leaking exclusions. A copy already downloaded or shown on a shared screen cannot be recalled.

RLS and composite foreign keys add tenant containment. All API and worker DB roles are non-owner/non-BYPASSRLS, with FORCE RLS and transaction-local verified context. Administrative tools use separate identities and audited workflows. Test service roles, pooled connections, background jobs and restore scripts, not just HTTP controllers. PostgreSQL explicitly documents owner/superuser bypass behavior. [Row security reference](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).

## Role and authority matrix

| Role | Intended powers | Explicit limitation |
| --- | --- | --- |
| Resource controller | Manage own resource, audience, edit/delete/export within domain rules | Does not control restricted contributions owned by others |
| Workspace owner | Workspace membership and settings | No blanket content read/export, no sealed capsule override |
| Billing owner | Subscription and receipts | No content capability from payment |
| Room admin | Room membership/settings within granted authority | Membership never overrides item policies |
| Contributor | Create restricted contributions when granted `contribute`; edit own material | Cannot publish or broaden other people's audience |
| Viewer | Current `view` for specified content | No automatic original download/export |
| Designated steward | Accept mandate, submit claim | No content access until bounded activation |
| Activated steward | Exact accepted LegacyDelegation | No password takeover, automatic public release or third-party/capsule override |
| Curator / rights reviewer | Review sanitized publication submissions and rights evidence | Cannot browse unrelated private archives; independent approvals |
| Legacy reviewer | Case-bound evidence and decision | Cannot be claimant/steward or grant themselves content access |
| Privacy/security operator | Assigned request/incident and scoped exceptional action | Break-glass read needs documented necessity, time limit and audit |
| Ops / worker | Service health or exact task scope | No general private browser or reusable end-user token |

## Threat model and required controls

| Threat | Design control | Required evidence |
| --- | --- | --- |
| Cross-tenant ID guessing, search/count leaks | Composite tenant FKs, RLS, capability checks and non-leaking DTOs | T-01/T-11 negative matrix |
| Stolen account/invite/receiver | OIDC/PKCE, MFA, step-up, one-time bound invitations, token hashing/expiry/revocation | Recovery, replay and pairing tests |
| Grant widening through tree moves/room membership | Audience-diff preview bound to versions, restricted boundaries, active-principal check | Move/member-change race tests |
| Fake death claim or malicious steward | Accepted versioned mandate, independent review, challenge period, dispute hold | T-13 with forged/revoked/stale claim |
| Media parser exploit, malware, archive bombs | Quarantine, type/hash validation, isolated workers, allowlisted protocols and resource budgets | T-03 malicious corpus |
| SSRF/token theft via import or citations | No arbitrary import URL fetch, allowlisted provider origins, redirect verification, safe citation rendering | Provider and network isolation tests |
| CSRF/XSS/injection | BFF CSRF tokens, safe text, CSP, parameterized DB queries, schema validation | Dependency/DAST and manual critical-path tests |
| Render/export bypass after rights loss | Source dependency graph, epoch checks, gateway delivery and invalidation | T-09/T-11/T-16 revocation races |
| Public accidental release | Separate sanitized snapshots, two independent review types, hash-bound approval | T-14 source-change/takedown tests |
| Ransomware/insider/storage loss | Independent backup credentials, EU replicas, encryption, fixity and isolated restore | T-17/T-23 restore drill |
| Secret/content leakage in telemetry/AI | Allowlisted logs, no narratives, isolated optional processor, consent/version checks | Log scanning and T-10/T-22 |
| Offline package attack/leak | Safe local HTML without remote code, validated paths, explicit export authority, temporary encrypted packages | T-16 traversal/XSS/network-off tests |

Encrypt transport and storage; separate application secrets from object data, protect keys with managed KMS/HSM-equivalent service and audited key access. Avoid claiming end-to-end encryption: this proposal performs server-side media processing and recovery with server-managed keys. E2EE would materially alter search, transcoding, succession and key recovery and remains D-11. Never market this as zero-knowledge without a separately verified architecture.

## GDPR and legal work register

Map purposes and legal grounds per processing activity; do not label every activity “consent.” Assess data about living contributors, relatives, minors and sensitive material separately. Establish privacy notices, processor contracts, transfer assessments where relevant, retention rules, data-subject request handling, and whether DPIA/DPO obligations apply. GDPR provides the governing framework for these reviews, including Articles 5–6, 9, 12–22, 25, 28, 30, 32 and 35. This is a review checklist, not a legal conclusion. [GDPR official text](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32016R0679).

| Decision | Required human/legal outcome | Gate |
| --- | --- | --- |
| D-05 | Processing-role map; legal grounds per purpose; notices DE/EN; sensitive data and minors policy; DPIA assessment | G3 |
| D-06 | Applicable death/succession rules, evidence standard, notice/challenge periods, multiple-country disputes and personality rights | G3 before real legacy/capsule release |
| D-07 | Retention, erasure, backup expiry, evidence/audit minimization, hold/restriction process | G2/G3 |
| D-12 | Public-source copyright, personality/portrait rights, licensing, correction/notice-and-action obligations and applicable platform rules | G3 |
| D-13 | Code/content licenses, codecs, music and contributor terms; terms do not claim rights not granted | G3 |

The source discussion's “no automatic deletion on cancellation” must be implemented alongside a funded, clearly disclosed retention/closure policy. It is not a right to retain personal data forever or a promise of unlimited free storage. Separate account erasure from plan cancellation and from shutdown; resolve actual conflicts through the documented rights case.

## Rights request and deletion implementation

Provide accessible DE/EN intake for access, correction, erasure, restriction, portability and objection where applicable, with proportionate verification and an alternative for people without an account. Track due dates, ownership and reasons for any exception. Do not expose family data to a requester merely because their name appears in it.

Deletion immediately blocks delivery and new jobs, then traverses originals, derivatives, render dependencies, search indexes, public copies, temporary exports and provider credentials. Determine third-party contribution ownership and narrow holds per case. Purge active copies and age out backups under D-07; do not silently retain erased narratives in revisions/audit. Restores reapply deletion tombstones before network access. User-directed final deletion and lawfully required erasure remain possible despite preservation safeguards.

## Incident and operational access

Detect, contain, preserve minimal evidence, assess impact and legal notification duties, document decisions, recover and review recurrence. Start the incident clock when awareness occurs. For relevant personal-data breaches, assess authority notification within 72 hours and high-risk affected-person communication without undue delay; keep a breach record even where notification is unnecessary. Confirm applicability with the privacy lead. [EDPB breach guidance](https://www.edpb.europa.eu/sme/assess-the-risks/data-breaches_en).

Use just-in-time staff access, step-up authentication, case/reason binding, time limits and reviewed audit. Production support should use metadata diagnostics first. No employee can self-approve a legacy claim or exhibition involving their own interests. Maintain staff offboarding, security updates, secret rotation, vendor register, vulnerability intake and independent pre-release penetration testing. G3 cannot pass while critical/high findings or unresolved legal blockers remain.
