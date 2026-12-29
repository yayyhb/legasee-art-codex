# Digital legacy and portable preservation

Status: required behavior and proposed mechanisms; legal rules and long-term funding are not settled. This document governs WF-07, WF-08 and WF-11 together with SECURITY_PRIVACY. No death verification or archive service is implemented.

## Life first, bounded succession later

An archive can be created by and about a living person, grow through ordinary life and remain private. Self-authorship, documenting another person, stewardship and legal inheritance are distinct. A `Person` need not have an account; an account need not represent the subject of every archive it manages. Being named in a family tree establishes no authorization.

The creator chooses exact archive roots/resources, allowed capabilities, exclusions and future stewards in a versioned LegacyInstruction. A steward accepts the exact revision/scope hash. Material changes, new capabilities or new recipients require renewed acceptance. A successor is not given the creator's password, account identity or blanket ownership of other contributors' material.

The proposed default powers after activation are preservation administration and export only where explicitly granted, with any read/edit/share/delete power separately selected. Public publication and sealed capsules are excluded unless separately and lawfully configured. There is no wildcard right to all future uploads. Newly added resources must be explicitly placed within a reviewed inheritable scope or newly approved instruction; restricted contributions remain excluded.

## Activation and dispute procedure

1. Accepted steward submits a claim against an active instruction, using a protected evidence upload.
2. Case system records submitted → under_review. Apply jurisdiction-specific evidence policy D-06, including identity, authenticity and conflict checks. A death certificate alone does not establish a right to every resource.
3. Two qualified independent legacy reviewers are the engineering proposal. Neither is claimant, designated beneficiary/steward nor conflicted reviewer. Exact legal procedure remains D-06; do not activate for real users until approved.
4. Notify the creator through existing verified channels and affected designated parties using neutral wording; set an approved challenge window. No numeric window is promised until legal review. Do not send intimate content or disclose unrelated designations.
5. Any relevant dispute/hold freezes claim-derived delivery and capsule eligibility. Under_review ↔ disputed requires documented resolution; approved/activated → disputed freezes delegated access until reviewed. A rejected or superseded claim cannot be revived by replaying a queued event.
6. After approval, elapsed challenge period and a fresh instruction/rights/hold check, activate exact LegacyDelegation rows transactionally with audit/outbox. `Person.life_status=verified_deceased` is descriptive and never an authorization shortcut.
7. Revocation or proven error blocks future access, receiver sessions, export downloads and pending notifications. Record which bytes may already have been delivered; do not claim remote recall.

Creator revocation while alive invalidates future activation. Inactivity, missed payment, cancelled plan, account closure or an algorithmic inference must never substitute for this process. If there is no valid mandate, do not release automatically; use a legally reviewed case procedure, export rights assessment and retention handling. The system must support multiple stewards, an ordered fallback and unresolved conflicts without silently choosing a winner.

## Time capsules: release is not forced viewing

Capsules support `at_time` (UTC instant plus display timezone) or `verified_death` tied to a specific instruction. Do not combine ambiguous OR conditions or inactivity triggers in R1. A future complex rule engine needs its own review.

The creator builds a dedicated restricted payload, chooses verified recipients and sees a release/audience preview. On seal, store exact payload source versions, hashes, recipients, rule and instruction reference. Each recipient's release capabilities default to `view`; `export` needs explicit additional authority. These domain grants are inert until that bound recipient voluntarily opens under the current release checks. Email recipients first accept a verified workspace invitation, gaining membership only. Recipients are pending; no family or archive grant can cross this boundary. Content copied into the capsule is a dedicated private copy with independently checked rights. Do not destroy original attribution or let a mutable outside reference alter a sealed message.

The creator can unseal only before any availability/opening, invalidating the old seal. A new rule or recipient set requires a new sealed version. Before anyone opens, cancellation moves draft/sealed to cancelled. After opening, withdrawal stops future access and moves the capsule to withdrawn, while explicitly acknowledging delivered copies. Completion means every recipient is terminal and does not erase the ability to revoke future delivery.

Eligibility processing atomically checks current time/claim, instruction version, release authority, holds, payload integrity and recipient binding. Only then change that recipient pending → available. A neutral notice says a personal message is available; its title, thumbnail and text remain hidden. Notices can be disabled. Never attach a private message, autoplay a video, surface it as a surprise anniversary feed or require opening to dismiss a notification.

Recipient chooses open, snooze or decline. Opening requires explicit acceptance and verified identity; a forwarded link alone is insufficient. A declined recipient cannot be silently re-enrolled. Snooze re-notifies only according to recipient preferences; it does not change content authority. Recipient export is permitted only after voluntary opening and an explicit capsule export grant. Creator management/export of their own sealed payload is distinct and cannot open it on behalf of someone else. Unopened capsules are excluded from normal room/archive exports and all public submissions.

Deletion requests, disputed rights or recipient safety cases can block release. Sealed must not mean legally undeletable. Do not use object retention locks that prevent the approved erasure procedure.

## Portable archive format — proposed `legasee-portable/1`

The implemented local `self_authored_texts` selection packages memories, perspectives, author references and manual-entry provenance. The two linked HTML pages can be opened from disk. [Manifest schema for the local text selection](../../packages/contracts/portable-text-manifest-v1.schema.json) and [implementation evidence](../review/m1-text-export.txt). This is the first local v1 profile. Its fixed file set and schema describe this selection. Future profiles and incompatible versions require explicit handling by readers.

Full export means a complete, intelligible copy of everything the requester is currently authorized to export: originals, available derivatives, temporal uncertainty, people/relationships, memories/perspectives, provenance, source/license information, presentation recipes and human-readable presentation. Exclude credentials, internal death evidence, other users' private data and inaccessible capsule payloads. Keep a machine-readable list of exclusions with generic reasons; never disclose hidden names/IDs to unauthorized recipients. A legitimate content-level archive export is distinct from a statutory personal-data portability response, whose legal scope must be assessed separately.

```text
archive/
  manifest.json
  checksums.sha256
  schema/manifest.schema.json
  data/people.json
  data/relationships.json
  data/memories.json
  data/perspectives.json
  data/collections.json
  data/media.json
  data/provenance.json
  data/rights-and-citations.json
  data/presentations.json
  data/legacy-instructions.json       # Only requester's authorized instructions
  data/capsules.json                  # Safe authorized records; payload separately scoped
  media/originals/<export-id>/<safe-name>
  media/derivatives/<export-id>/...
  presentations/<export-id>/recipe.json
  presentations/<export-id>/film.mp4  # If rendered/authorized; absence explained
  viewer/index.html
  viewer/assets/...
  README.txt
```

Manifest schema fields:

| Field | Type / invariant |
| --- | --- |
| `format` | constant `legasee-portable` |
| `schemaVersion` | string `1`; explicit forward/backward compatibility rules |
| `exportId`, `createdAt` | random UUID, UTC timestamp |
| `scope` | authorized archive label/export-local ID, selection mode, safe exclusions summary |
| `locale`, `timezones` | viewer locale and IANA values used in display |
| `entities` | map of type → `{path,count,sha256}` for data files |
| `files` | array `{path,bytes,sha256,role,originalFilename?,mediaType?,sourceExportId?}` |
| `relationships` | export-local references whose endpoints are included or explicitly redacted |
| `omissions` | safe `{category,reason,count?}` without disclosing inaccessible resources |
| `viewer` | entryPoint, supported playback formats and no-server/offline declaration |
| `producer` | application version, schema version, media-recipe versions; no secret infrastructure |
| `integrity` | algorithm SHA-256, path to checksums; no claim that hashes prove historical truth |

Stable export-local IDs preserve relationships without leaking internal storage keys. Structured files include original author attribution, source acquisition and approximate dates, not only flattened slides. Separate raw preserved metadata from corrected display metadata. Include original bytes even where previews are unsupported. Supply open/readily portable derivatives when legally/technically possible, with licenses and rendering history. Do not convert an original merely to make every file look uniform.

`checksums.sha256` covers every payload file except itself and the manifest; manifest lists hashes for all payloads and checksum file, avoiding a circular self-hash. A separately delivered hash/signature of the final package can protect transport integrity. File paths are relative, normalized, traversal-safe, with no executable auto-run entries. Large exports may be split into numbered volumes plus one manifest; all volumes must be validated and explained, with resumable gateway download. D-10 fixes practical limits.

The offline HTML viewer must open after extraction with no account, internet, remote fonts, analytics, CDN scripts or platform API. Avoid browser `file://` fetch/CORS assumptions: bundle safe static pages or embedded escaped data and test in supported desktop browsers with network physically blocked. All text is escaped; scripts cannot execute imported HTML. Relative local media, captions, transcripts and a readable timeline/credits remain available. No DRM-locked or time-limited link may be the only archived representation of an exportable source.

Server-side export storage is encrypted and expires under D-07. The extracted archive is readable local data, not automatically password encrypted. Explain local custody and shared-device risks plainly. An optional encrypted wrapper would need a documented standard, independent tools and recovery/usability testing under D-11; do not invent cryptography or promise recovery without keys. A portable archive outlives platform access controls; recipients are responsible for copies they lawfully obtain.

## Round-trip and portability acceptance

The local text export now offers a SHA-256 checksum file for the complete ZIP. Comparing against a separately retained, trusted copy of that checksum establishes byte equality with the selected download. The checksum contains only the digest and a neutral filename. Establishing who supplied either file requires independent evidence. [Local download and recovery checks](../review/m2-download-checksum.txt)

For the scoped text profile, a recipient can restore the source ZIP and its relational graph into a new local directory. The database preserves the exporting author's role and source recording time. The resulting copy is governed by local filesystem access. Import into a live application workspace and original-media round-trip remain open. [Offline text recovery](../review/m2-text-restore.txt)

The local offline reader checks the v1 self-authored text selection and can rebuild the DE/EN pages from its linked records. It reads the ZIP without extracting its entries. A successful check establishes internal consistency. Independent evidence is needed to authenticate the source. [Reader and workflow](../../README.md#run-the-private-archive)

For a synthetic archive containing uncertain dates, three perspectives, relationships, captions, an unsupported-original format and exclusions: export, verify hashes, disconnect network, open the viewer, inspect attribution and media, and re-import structured data into an empty isolated workspace. Compare original hashes, entity graph, uncertainty and provenance. Imported permissions default restricted; never automatically recreate live email invitations, public publications, successor activation or capsule releases. Preserve those configurations as historical data requiring explicit reconfirmation.

The local text selection includes a versioned JSON Schema, offline HTML and an independent ZIP verifier. Other content types still require export and reader implementations. Migration tools must keep older exports readable; contract tests exercise schema v1 as the baseline. If a proprietary source cannot be previewed, preserve its original plus a clear explanation and available derivative.

## Preservation operations and economic boundaries

- Record an ingest checksum for each original, verify transfer, and retain versioned storage references. Application updates cannot overwrite originals.
- Use redundant EU storage and independently protected backups with distinct credentials/accounts where feasible. Replication alone propagates mistakes and is not a backup.
- Complete a monthly inventory plus rotating object reads covering all archival objects every 90 days as an initial target; verify application SHA-256 rather than relying solely on ETag. Sample restoration additionally tests the full pipeline.
- Quarantine any mismatch, compare independent replicas, repair only from a verified copy and record the repair's provenance. Notify affected users factually; do not quietly substitute an AI reconstruction for missing material.
- Maintain format inventory and planned migration to portable derivatives without deleting originals. Document codec, software and music-license limitations.
- Keep an approved retention schedule, restoration/tombstone procedure, successor-account rotation and annual continuity/cost review.

Suggested Legacy 10/25/50/Generation plans from the concept are **ideas only**. They are disabled products until actuarial cost, reserve funding, insolvency/custody arrangements, legal terms and periodic revalidation are approved. “Generational” can describe transferable administration; it cannot imply guaranteed infinite storage. See BUSINESS_MODEL and D-08/D-09.

## Cancellation, closure and shutdown

Plan cancellation never triggers automatic deletion. If over quota, stop new uploads/renders as needed while preserving authorized reading/basic export under disclosed terms. This is not an unlimited storage guarantee. D-07/D-09 must settle funded custody, user notices, support, retention/closure process and lawful erasure before launch; uncertainty cannot be concealed in marketing.

Shutdown runbook: declare a funded exit period and freeze new long-term sales; notify creators/stewards through established channels; keep privacy/request handling and authorized export available; verify download capacity; offer assisted export for accessibility needs; publish archive schema/viewer source under approved licensing; never transfer private archives to a third party without a lawful, communicated basis; complete final retention/erasure and backup expiry; record completion. Exact notice periods, escrow and alternative custody remain D-09. Run a synthetic shutdown exercise before G3 and review annually. No unlimited service or unknown successor organization is promised.
