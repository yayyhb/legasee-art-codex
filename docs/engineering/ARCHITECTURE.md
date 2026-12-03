# Proposed system architecture

The local screening worker claims a separate job for each new quarantined upload. The broker verifies size, authenticated encryption and the source digest before sending input to the isolated scanner. It releases the authority locks while the scan runs and reacquires them to commit a result against the current scope. ClamAV's updater receives only signature files. The scanner runs with a read-only signature snapshot and zero network capabilities. [Screening implementation and host limits](../review/m1-malware-screening.txt)

For local synthetic M1 the [M0 decisions](../review/m0-review.txt) select Flutter, Next.js, NestJS, PostgreSQL, SeaweedFS S3, Keycloak OIDC and FFmpeg. D-11 selects server-managed, versioned keys protected by Windows DPAPI for the local key service. D-15 selects PostgreSQL job leases and separate Windows Less Privileged AppContainers for validation and media processing. Local PCM decoding now exercises the separate FFmpeg AppContainer. Dedicated-profile acceptance, derivative generation and production operation remain outstanding.

For WF-02 the quarantine transaction now enqueues a validation job in PostgreSQL. Broker claims and heartbeats use a 30-second lease and compare current authority with the enqueue snapshot under row locks. The broker login receives only the leased source coordinates and integrity metadata. It fetches the bounded encrypted object, unwraps the versioned DPAPI key under the current profile, authenticates the envelope and verifies the recorded SHA-256. It holds authority locks through parser execution, releases them and rechecks the full scope in the verdict transaction.

## Proposed stack and responsibilities

The Windows key service checks the owner and access rules on its wrapping key and containing directory during startup. The broker reads a bounded operator configuration through the file handle whose access rules it verified. New private fixture directories grant access to their owner and SYSTEM. [Custody test and evidence](../review/m1-key-custody.txt)

The local [D-15 host fixture](../review/m1-media-sandbox.txt) creates a suspended worker in a resource-limited Windows job with no inherited handles. It verifies the package SID, low integrity, empty capability set and loopback exemption list. It applies a mandatory write restriction to the new profile before resuming the process. The structural validator receives a read-only staged file and returns a fixed exit verdict. For canonical WAV, a second AppContainer runs the pinned FFmpeg executable with a fixed local input and a single PCM stream. Its only output to the broker is a bounded SHA-256 record on an explicitly inherited pipe. The launcher checks it against the original sample bytes. The entire WAV keeps its independent intake hash. A scoped status read hides a verdict after revocation or version drift.

| Component | Proposal | Responsibility and limits |
| --- | --- | --- |
| Mobile | Flutter, iOS/Android | Capture, guided questions, private browsing, deliberate playback and platform media/cast adapters; no local policy authority |
| Web | Next.js | Responsive desktop/tablet, archive organization, editorial workspace, public exhibitions and limited TV web viewer; private server-rendered output must not enter shared caches |
| API | NestJS modular monolith | Identity integration, capability policy, domain transitions, contracts, rate limits and audit; split services only when evidence warrants |
| Database | PostgreSQL | Tenant metadata, resource registry, grants, workflow state, outbox, search and ledger; RLS plus policy engine |
| Object storage | S3-compatible service in approved EU regions | Separate quarantine/original/derivative/export/evidence classes; private buckets, encryption, versioning and independently protected backups |
| Media | Isolated FFmpeg workers | Deterministic metadata extraction, transcoding and presentation rendering; never overwrite source objects |
| Queue | PostgreSQL outbox and leased JobExecution rows in M1 | Claim due jobs with SKIP LOCKED. Fence every completion by live attempt, lease and policy. Bound automatic retries and reauthorize replay. |
| Identity | OIDC provider selected in D-02 | MFA, recovery, verified identity binding; no ad hoc password implementation |
| Optional AI | Feature-specific approved processors | Separate network/consent boundary; disabled by default; core has no dependency |

## Trust and data flow

```mermaid
flowchart LR
  C[Flutter / Next.js / TV sender] --> A[API and policy engine]
  A --> P[(PostgreSQL and outbox)]
  C --> Q[Quarantine upload only]
  Q --> V[Isolated validation worker]
  V --> O[Private original storage]
  P --> J[Durable queue / workers]
  O --> M[Isolated media processing]
  M --> D[Private derivatives]
  A --> G[Authorized delivery gateway]
  G --> O
  G --> D
  G --> R[Scoped receiver / private viewer]
  O --> B[Independent EU backup and fixity checks]
  A --> E[Editorial snapshot / rights review]
  E --> U[Separate public publication delivery]
```

Browser/mobile cannot read storage directly except upload-only scoped multipart URLs. Delivery gateway obtains bytes under its storage identity and checks current policy on each request. Export uses the same gateway with additional export authority. Private HLS segments, manifests, thumbnails, captions and original downloads are all protected resources. Direct long-lived object URLs would defeat revocation and are excluded from this design.

Public media is a separate sanitized derivative linked to a Publication and checked for active publication state. Public cache purges are best effort; bounded TTLs and an origin-state check reduce continued service, while public downloads/caches cannot be recalled. Never promote an entire private bucket to public.

## Modules and future repository layout

```text
apps/web/                    # Next.js private/public routes with separate caching
apps/mobile/                 # Flutter, platform capture and receiver adapters
apps/tv/                     # Future native TV clients only after a separate gate
services/api/                # NestJS modules below
services/media-worker/       # Quarantine, metadata, FFmpeg and rendering
services/async-worker/       # Imports, exports, capsules, notifications, fixity
packages/contracts/          # Validated OpenAPI, JSON Schema and client generation
packages/archive-format/     # Portable schema, migrations, offline viewer fixtures
packages/i18n/               # DE/EN source catalog; platform-specific generation
packages/test-fixtures/      # Synthetic multi-tenant fixtures and media
infra/                       # IaC, environment definitions and runbooks after D-03
```

The local implementation resides in `services/api` and `packages/contracts`. The reference client keeps tokens on its server. The API checks issuer, audience, session activity and local account status. PostgreSQL enforces forced row-level security under a non-owner runtime role. The API rechecks workspace membership and restricted object ownership. [WF-01 evidence](../review/m1-private-archive.txt)

The intake path hashes the source, seals its bytes and metadata with separate per-envelope AES-256-GCM keys and wraps each key to a fixture RSA-3072 public key using OAEP-SHA256. Authenticated context binds the envelope to its workspace, session and purpose. A committed finalizing row supplies identical sealed bytes on storage retries. SeaweedFS receives ciphertext under opaque identifiers and the API has only the quarantine write identity. The test supervisor holds the independent readback capability. The local host and operator are trusted, including administrative storage interfaces on loopback. Validated uploads use the D-15 process isolation described above. [WF-02 evidence](../review/m1-quarantine.txt)

Use the modular monolith first to keep transactional boundaries comprehensible. Independent worker processes have separate identities and bounded data access. Workers cannot assume that the job creator's earlier permission is still valid. Enqueue only IDs/version references; recheck current rights before reading and before making output available.

## Authorization architecture

The API policy service resolves active account, workspace membership, resource ancestry, explicit denies, restricted boundaries, grants/delegations, temporal conditions, source dependencies and domain gates. It returns an explainable internal decision and a safe external outcome. See SECURITY_PRIVACY for the canonical algorithm.

Tenant ID comes from a verified path + membership, never an untrusted client header alone. A transaction sets RLS context using server-derived IDs. Resource lookup uses `(workspace_id,id)` throughout. Jobs bind a scoped service identity, workspace, requesting actor, allowed action and state version. No shared superuser DB connection in normal request/worker paths.

Policy changes increment a workspace epoch and invalidate sessions/cached decisions through outbox events; the gateway also reads current epoch so missed invalidation cannot preserve access. Active streaming refreshes authorization within the proposed 30-second ceiling. Bytes already buffered cannot be revoked. Pin every presentation source version and recompute the full rights intersection; do not rely solely on a cached rendered file's parent grant.

## Storage and media pipeline

1. Reserve quota transactionally and issue bounded upload-only multipart credentials.
2. Quarantine objects are not deliverable to people, AI processors or FFmpeg rendering pipelines.
3. Validate size, actual type, checksum, archive traversal, decompression complexity and malware in a network-restricted sandbox process/container. Filename normalization never rewrites original filename metadata.
4. Promote validated bytes to write-once application-managed original keys, recording exact object version and checksum. Storage lifecycle must not expire active originals. “Write-once” means preservation against accidental edits; the operator must still support authorized erasure.
5. Generate derivatives with fixed recipe/tool versions. Separate raw source metadata from human-approved annotations. Strip sensitive metadata from shareable derivatives as configured. HEIC/RAW/proprietary files may remain preservable originals even if preview is unsupported; present that limitation honestly.
6. On success, mark ready, write provenance and audit and emit media.ready. On failure, leave original unchanged, expose safe retry/support status and clean partial output.

FFmpeg processes only allowlisted local inputs/outputs, with protocol restrictions, no ambient cloud credentials, no shell-expanded user arguments and CPU/memory/time/disk limits. Isolate parser vulnerabilities; patch media tooling promptly. Review licenses and codec patents in D-13; FFmpeg's license depends on the selected build and optional components. [FFmpeg legal guidance](https://ffmpeg.org/legal.html).

## Provider capability design

An adapter advertises `{provider, platforms, selectionMode, permittedScopes, mediaTypes, metadataFields, approvalStatus, limitations, lastReviewedAt}`. Only approved capabilities appear as working UI actions. API approval, scopes, quotas, item selection, rights to retain copies, large-library behavior and revocation must be tested separately for Google Photos, Apple device Photos/iCloud file exports, Google Drive, OneDrive and Dropbox. Local files, external disks and user-exported provider files provide a provider-independent intake route. Scans are local image/document ingestion; optional OCR remains a separate derived step. GEDCOM is a bounded parser/staging workflow, not an account-identity provider.

Google's documentation limits Library API access to app-created content and points users toward Picker for selected existing media. Do not promise unrestricted album/library migration. Review actual current scopes and terms before implementation. [Google Photos changes](https://developers.google.com/photos/support/updates), [Picker flow](https://developers.google.com/photos/picker/guides/get-started-picker).

Do not treat native Apple Photos authorization as proof that a server can read arbitrary iCloud libraries. Validate PhotoKit/device-picker behavior with Apple's current documentation and native-platform tests; file export is the baseline alternative. The [PhotoKit entry point](https://developer.apple.com/documentation/photokit) was identified, but its detailed page was not readable in the source review; exact entitlements and capabilities remain D-04.

## Presentations, Chromecast, AirPlay and TV

Use genuine source segments and a versioned recipe; generated visual effects cannot impersonate the subject. Store a portable MP4 fallback and captions where formats/rights permit, plus original recordings. Cast uses sender and receiver components; the exact default/custom receiver choice needs privacy and token-refresh testing. Google's architecture distinguishes senders and receivers; a default receiver does not remove the need for authorized media delivery. [Cast overview](https://developers.google.com/cast/docs/overview).

AirPlay requires supported native/web playback integration and real network/device testing. Evaluate protected scoped URLs and renewal behavior; never relax access controls to make playback work. Apple's [media-streaming documentation entry point](https://developer.apple.com/documentation/technologyoverviews/streaming) is a starting point, not verified compatibility evidence. D-15 must establish which versions/devices work.

TV web viewer uses a short pairing code, approved on an authenticated personal device, bound to one selected presentation, expiring automatically. No persistent family login on communal TV, no automatic discovery of private libraries. Native Android TV/Apple TV/other smart-TV apps are later capabilities; do not claim R1 store availability for them.

## Consistency, scaling and operations

Use DB transaction + outbox for writes that need async effects. Idempotency handles client retries; consumers deduplicate event IDs. Use job leases, bounded exponential backoff with jitter and dead-letter review. Schedulers operate on due rows in batches under locks; wall-clock eligibility uses server UTC plus explicit timezone display. Test clock drift, DST and replay; never infer death from missed sessions.

Start search in PostgreSQL with tenant and rights filtering, no cross-family recommendation graph. Cache public content separately and cache private policy decisions only with current epochs. Store detailed metrics about latency, errors, job age, integrity and costs without media, narrative, names or emotional classifications.

Define the workload and performance budgets before adding additional services. Prove export memory/disk bounds with large synthetic archives, paginated manifests, streaming ZIP/volume output and resumability. Exports must remain usable without proprietary servers or JS calls to legasee.art; see DIGITAL_LEGACY. Backups and replication do not replace archive exports or a funded continuity plan.
