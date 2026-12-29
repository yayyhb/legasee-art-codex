# Proposed API contract

Malware screening is internal to the broker. The public upload DTO still reports the quarantine phase and optional format verdict. A client cannot submit a scan receipt or obtain file bytes from a scan result. This increment requires no mobile or offline schema migration. [Screening scope](../review/m1-malware-screening.txt)

The [local OpenAPI 3.1 contract](../../packages/contracts/private-archive.yaml) describes the implemented account, private archive, upload, memory, search and text export operations with DE/EN problem responses. The larger surface below remains the target. DATABASE owns entity/state names; SECURITY_PRIVACY owns effective rights.

Version 0.10.0 adds two criteria to the archive search POST. For example, `{"language":"de","hasQuestion":false}` selects German free recollections. The author sets `language` to `de` or `en` when writing. A Boolean `hasQuestion` selects answers (true) or free writing (false). Omitting it allows both. Each new criterion requires a visible initial perspective. Supply at least one of `q`, `years`, `language` and `hasQuestion`. The server intersects all supplied criteria on every page. [Search checks](../review/m2-perspective-search.txt)

Version 0.8.0 extends the archive's read-only search POST. For example, `{"q":"Sommer","years":{"from":1980,"to":1989}}` matches titles containing “Sommer” in the 1980s. Either year bound can be omitted. Both must be integers from 1 through 9999 in ascending order. Send `{"years":"unknown"}` for undated memories. Invalid criteria or a cursor from a different search yield 422. Title-only requests and their continuation tokens retain their existing contract. The response still uses `MemoryPage`. [WF-04 year filter record](../review/m2-year-search.txt)

Version 0.6.0 adds read-only POST `/v1/workspaces/{workspaceId}/archives/{archiveId}/search`. Send a nonblank `q` of up to 200 Unicode code points in JSON, optionally with an integer `limit` (1–100, default 25) and a `cursor` from the same search. Title matching uses a Unicode case-folded literal substring. Send the original query when paging. Leading/trailing whitespace and canonical Unicode equivalents are accepted. Each response uses the timeline page DTO. An invalid query or mismatched cursor yields 422, a hidden archive yields 404. The browser gateway requires the session CSRF header and matching origin. Mobile callers can adopt the new route independently. [WF-04 contract checks](../review/m1-title-search.txt)

Version 0.7.0 adds public GET `/v1/question-prompts`. Its `items` array contains enabled editorial entries with `id`, `de` and `en` in ID order. The endpoint accepts no query parameters. For guided writing, send the optional `perspective.questionPromptId` when creating a memory. An invalid or retired key on a new answer yields 422. A visible linked perspective includes `questionPrompt` in the creation, timeline and search responses. Free memories omit the field. Mobile writers can keep using the earlier request shape. Strict decoders of guided answers need the optional response field. [Life question contract](../../packages/contracts/private-archive.yaml)

In the local 0.5.0 contract, POST to the archive's `memories` collection creates the memory and the initial perspective atomically. Send `title`, `datePrecision` and `perspective: {body, language}`. For `year`, send the first and last date of the same year. For `unknown`, omit both bounds or send null. The server assigns the author from the verified session and records the claim as a recollection. GET on the archive's `timeline` returns summaries ordered by year and then ID with undated entries last. Each summary has a `perspective` field containing authorized attribution metadata or null. Both operations omit the sealed text. The additive GET path `memories/{memoryId}/perspectives/{perspectiveId}/body` under the same archive returns verbatim text in a JSON `body` field. Clients should fetch on explicit open and discard the response on close. It uses no-store, 401 for a closed identity session, 404 for a hidden path and 503 for unavailable key service or integrity failure. The first scoped export is available below. Physical-device acceptance remains open.

Completing an upload also queues its validation inside the quarantine transaction. The response still reports `quarantined`. The job ID, attempt and lease are private database data. The decoder recipe is private worker evidence. The upload DTO adds optional, nullable `validation`. A matching canonical WAV yields `pcm_match`; other file structures yield `unsupported`. A pending or invalidated result yields null. Existing state values and export formats are unchanged. Strict mobile decoders must accept the extra field before release.

## Transport and identity

In version 0.9.0, a successful text export includes a `Content-Digest` header for the final ZIP. The local profile sends one SHA-256 digest in base64. The browser gateway forwards it after its delivery check. The client compares it with a digest computed over the received bytes before offering either file. Mobile clients may adopt verification independently. The offline checksum file contains lowercase hexadecimal SHA-256, two spaces, `legasee-texts.zip` and a line feed. [HTTP digest field definition](https://www.rfc-editor.org/rfc/rfc9530.html#section-2) · [Local verification](../review/m2-download-checksum.txt)

GET `/v1/workspaces/{workspaceId}/archives/{archiveId}/exports/self-authored-text.zip` returns the controller's current own-text selection as a no-store ZIP attachment. A changed scope requires a fresh request. Missing authority returns 404, an unavailable reader returns 503, and a selection above the local 256-memory limit returns 413. Accept-Language selects the initial offline viewer. Browser sessions also require their CSRF header for this download. The route and package profile are additive. Existing mobile JSON DTOs remain compatible.

Offline verification consumes the same v1 ZIP contract after download. It resolves export-local references and uses the manifest locale for the first rebuilt page. Older v1 downloads use the same command. [Offline consumer](../../tools/read_text_archive.py)

The local `--restore` option consumes the same download and preserves its source bytes. It runs after delivery, uses no HTTP endpoint and requires no mobile client or portable schema migration. [Offline restore contract](../review/m2-text-restore.txt)

Base prefix `/v1`. JSON UTF-8 except upload bytes and streaming media. Private workspace paths start `/v1/workspaces/{workspaceId}` (abbreviated **W** in tables). Private resource IDs are UUIDs and match subtype resource_id. Editorial question IDs are versioned strings. OIDC authorization code + PKCE is proposed for mobile; web uses a secure server session/BFF with CSRF protection. No tokens in URL/query/localStorage. Final identity provider is D-02. Nonpublic endpoints require an active verified account and active workspace membership plus capabilities; staff routes additionally require the named valid StaffRole and step-up authentication.

Private responses: `Cache-Control: no-store`; no shared-cache private DTOs. Public publication DTOs have a separate cache policy with purge/suspension checks. Redact invisible resources as 404, including existence, counts, thumbnails and nested labels. 401 means unauthenticated; 403 may identify an operation denied on an object the caller can already see. Never distinguish locked hidden media from nonexistent media to an unauthorized actor.

`Accept-Language: de|en` influences human-facing strings; stable error codes are English machine identifiers. Dates/times use ISO 8601 UTC, with separate `displayTimezone` IANA identifier for release schedules. Dates with uncertainty use explicit ranges and precision. No date of death inferred from API timestamps.

List request: `?cursor=<opaque>&limit=25` (1–100); stable sorting `(createdAt,id)` unless timeline specifies `(occurredStart,id)`. Response `{ "items": [], "nextCursor": null }`. Cursor is bound to account/workspace/filter/sort; recheck current rights on each page. Lists/counts/search filter before pagination and aggregation. Do not expose counts of unauthorized items.

GET returns `ETag: "<version>"`. PATCH/DELETE/transition of an existing mutable object requires `If-Match`; absent → 428, stale → 412. Mutating POST requires `Idempotency-Key` (opaque >=16 random bytes, max 128 characters). Retain scoped key/result for a proposed 24 h; same key/different request hash → 409 `IDEMPOTENCY_CONFLICT`. A retried response must still be authorized before returned. Long jobs respond 202 plus opaque job identifier and authorized status URL; creation ordinarily 201 plus Location; successful delete/revoke 204 after immediate delivery block, even if physical erasure is asynchronous.

General object payload `{id, workspaceId, version, createdAt, updatedAt, ...permittedFields}`. Never expose storage bucket/key, provider tokens, internal evidence blob identifiers, other recipients or effective audiences to users lacking management authority. Proposed input limits: title 200 characters, narrative 50,000, recipe 500 segments, metadata 64 KiB, batch 100 items. File/codec/rate limits are D-10; exceeding effective limits yields 413/422/429, not silent truncation.

## Error contract

Use `application/problem+json`:

```json
{
  "type": "urn:legasee:problem:policy_changed",
  "title": "Access changed",
  "status": 409,
  "code": "POLICY_CHANGED",
  "requestId": "opaque-request-id",
  "detail": "Review the current selection and try again."
}
```

Codes: `VALIDATION_ERROR` 422, `UNAUTHENTICATED` 401, `FORBIDDEN` 403, `NOT_FOUND` 404, `VERSION_CONFLICT` 412, `PRECONDITION_REQUIRED` 428, `INVALID_TRANSITION`/`POLICY_CHANGED`/`IDEMPOTENCY_CONFLICT` 409, `QUOTA_EXCEEDED` 409, `UPLOAD_TOO_LARGE` 413, `RATE_LIMITED` 429 with Retry-After, `PROVIDER_UNAVAILABLE` 503, `FEATURE_DISABLED` 409. Field errors use safe field paths without echoing private input. Only a permitted management view may see why a dependency failed; a viewer gets a generic unavailable outcome.

## Accounts, workspace and content

| Method and route | Input → output | Authorization / behavior |
| --- | --- | --- |
| GET `/v1/me` | → AccountSelf + active workspace summaries | Session; no other users' accounts |
| PATCH `/v1/me` | locale, timezone → AccountSelf | Self + If-Match |
| GET `/v1/me/sessions` | → SessionSummary list | Self, step-up for sensitive details |
| DELETE `/v1/me/sessions/{id}` | → 204 | Self; revoke refresh and delivery sessions |
| POST `/v1/workspaces` | name → Workspace | Verified account; creates owner membership only |
| GET W | → Workspace | Active member; billing fields only billing owner |
| POST W`/archives` | title, optional person → Archive | Active member; creator controller; root restricted |
| GET W`/archives` and `.../{archiveId}` | → filtered list / Archive | `view`; no workspace-owner bypass |
| PATCH W`/archives/{archiveId}` | title, description → Archive | `edit`; policy fields use dedicated routes |
| POST W`/archives/{archiveId}/people` | PersonInput → Person | `contribute`; creates restricted person resource |
| GET/PATCH W`/people/{personId}` | → Person / editable person fields → Person | `view` / `edit`; no direct life_status verified/self-link patch |
| POST W`/people/{personId}/self-claims` | proof workflow reference → case | Self-claim applicant; no name/email-only matching |
| POST W`/relationships` | fromPersonId,toPersonId,type,sourceId?,confidence → Relationship | `edit` on involved people, visible source; no grant side effect |
| GET W`/archives/{archiveId}/timeline` | range?,personId?,cursor → Memory summaries | `view` on each memory and disclosed linked labels |
| POST W`/archives/{archiveId}/search` | JSON q?,years?,language?,hasQuestion?,limit?,cursor? → permitted memory summaries | Requires at least one search criterion. Perspective filters require `view` on that perspective |
| POST W`/archives/{archiveId}/memories` | MemoryInput → Memory | `contribute`; restricted by default |
| GET/PATCH W`/memories/{memoryId}` | → Memory / MemoryInput → Memory | `view` / `edit`; optimistic version |
| POST W`/memories/{memoryId}/perspectives` | PerspectiveInput → Perspective | `contribute`; author/controller creator; restricted |
| GET/PATCH W`/perspectives/{perspectiveId}` | → Perspective / body,claimType,language → Perspective | `view`; edit only own controller/delegation; record revision and attribution |
| GET W`/perspectives/{perspectiveId}/revisions` | → permitted revision list | `view` plus revision-sensitive policy; erased revisions unavailable |
| GET `/v1/question-prompts` | Enabled bilingual prompt list | Global editorial content |
| POST W`/archives/{archiveId}/collections` | title → Collection | `contribute` |
| POST/DELETE W`/collections/{collectionId}/items[/{resourceId}]` | resourceId,position / none → item / 204 | `edit` collection + `view` item; no authorization reparent |
| POST W`/resources/{resourceId}/citations` | CitationInput → Citation | `edit`, visible referenced rights/source |
| POST/PATCH W`/resources/{resourceId}/rights[/{rightsId}]` | RightsInput → RightsRecord | `edit`; verification only qualified rights reviewer |
| POST W`/resources/{resourceId}/tags` | label → Tag link | `edit`; tenant-private labels |
| POST W`/resources/{resourceId}/deletion-requests` | reason,scope → PrivacyCase | `delete`, step-up; content ownership/third-party assessment |

`MemoryInput = {title, occurredStart?: date, occurredEnd?: date, datePrecision: day|month|year|range|unknown, placeLabel?: string, certaintyNote?: string, personIds?: UUID[]}`. Unknown dates remain null, not 1 January placeholders.

`PerspectiveInput = {body, claimType: fact|recollection|interpretation, language, attributionLabel, attributedPersonId?, questionPromptId?, mediaIds?}`. Server sets authorAccountId from session. Historical quotations require provenance and must not be presented as a verified account author.

`CitationInput = {label,citationText,sourceUrl?,accessedOn?,licenseLabel?,rightsRecordId?,claimType}`. `RightsInput = {rightsHolderLabel,basis,permittedUses,territory?,expiresAt?,evidenceUploadReference?}`. Reject unsupported fields and executable markup; safe text rendering is required.

## Upload, ingestion and import

In the implemented local subset, reserve under the target archive with the source SHA-256. Send one bounded binary part to `PUT W/uploads/{uploadId}/parts/1` with its exact length, then complete with `{partManifest:[1],sha256}`. `GET W/uploads/{uploadId}` returns status. Replaying a reservation, identical received part or completion is safe within its documented state. `DELETE` releases a reserved or received session. The API issues no read URL. Target multipart instructions, broader media checks and media delivery remain outstanding. The new routes are additive for existing archive clients. Mobile and portable export compatibility require testing when those clients and schemas exist.

| Method and route | Input → output | Authorization / behavior |
| --- | --- | --- |
| POST W`/archives/{archiveId}/uploads` | filename,byteSize,mime,sha256?,destinationId? → UploadSession DTO | `contribute`; quota reserve, restricted MediaAsset; scoped expiring multipart instructions |
| POST W`/uploads/{uploadId}/parts` | partNumbers[] → upload-only URLs | Session owner, unexpired; exact object/part/size constraints; no read permission |
| POST W`/uploads/{uploadId}/complete` | partManifest,sha256 → MediaStatus + validation job | Owner; CAS once; final hash verified by server, not trusted |
| DELETE W`/uploads/{uploadId}` | → 204 | Owner; abort remaining parts, release reservations |
| GET W`/media/{mediaId}` | → safe Media DTO and derivative statuses | `view`; reject hidden/quarantined delivery |
| PATCH W`/media/{mediaId}` | approved capture range,metadata annotations → Media | `edit`; never replace original hash/blob/source metadata |
| POST W`/media-links` | containerResourceId,mediaId,purpose,position → link | `edit` container + `view` media; dependency policy persists |
| POST W`/media/{mediaId}/delivery-sessions` | variant: original|thumbnail|playback|caption, purpose: view|export → opaque session | `view` for playback derivatives; original download requires `export`; gateway checks every request; no storage key |
| GET `/v1/delivery/{sessionId}` | Range? → bytes/manifest | Opaque bounded credential + authorized session/receiver; current source/policy check; log no secret URL |
| GET `/v1/import-capabilities` | client platform → provider capability matrix | Truthful enabled/unsupported/review_required with reason and selection mode |
| POST W`/provider-connections` | provider,redirectReference → approved OAuth/device flow | Self; allowlisted callback, state/PKCE; no arbitrary redirect |
| DELETE W`/provider-connections/{id}` | → 204 | Connection owner; revoke credential and future jobs |
| POST W`/imports` | kind,archiveId,connectionId?,selectedItemReferences[] → ImportJob | `contribute`, approved scopes/capability; no arbitrary external fetch URLs |
| GET W`/imports/{id}` | → progress, safe per-item errors | Requester or scoped archive management; redact hidden duplicates |
| POST W`/imports/{id}/review` | merge/link/keep/skip decisions → updated job | Current authority on each staged target; no auto account merges |
| POST W`/imports/{id}/cancel` | → ImportJob | Requester; preserve completed originals under policy |
| GET/PATCH W`/duplicate-candidates/{id}` | → candidate / state → candidate | Authorized for both media, approved explicit choice; no automatic deletion |

Provider callback routes and webhook signatures are provider-specific implementation outputs under D-04. They must use allowlisted issuers, nonce/state, replay protection, encrypted token storage, bounded retries and redacted errors. No generic endpoint accepts a URL and downloads it server-side.

## Membership and granular access

| Method and route | Input → output | Authorization / behavior |
| --- | --- | --- |
| POST W`/archives/{archiveId}/rooms` | title → FamilyRoom | `contribute`; creator administers membership only |
| GET W`/rooms/{roomId}` | → room metadata + permitted members | `view` room; content individually checked |
| POST W`/invitations` | roomId?,email,proposedRole,expiresAt → Invitation summary | Workspace owner / room_admin as applicable; no content grants |
| POST `/v1/invitations/accept` | one-time token → membership | Verified matching account; token body, not loggable query |
| DELETE W`/invitations/{id}` | → 204 | Inviter with current authority |
| PATCH/DELETE W`/rooms/{roomId}/members/{accountId}` | role / none → member / 204 | room_admin; cannot grant content; removing invalidates room grants for member |
| POST W`/resources/{id}/access-preview` | proposed PolicyInput → effective audience diff + exclusions | `manage_access`; no hidden member content disclosure |
| PATCH W`/resources/{id}/policy` | mode,confirmedPreviewHash → Resource | Controller/valid delegation; version-bound audience confirmation |
| POST W`/resources/{id}/grants` | GrantInput,confirmedPreviewHash → Grant | `manage_access`, capability/delegation ceiling, active principals |
| DELETE W`/resources/{id}/grants/{grantId}` | → 204 | `manage_access`; epoch increment and invalidate delivery/jobs |
| GET W`/resources/{id}/effective-rights` | → caller capabilities; audience only when permitted | `view` or controller management view; no enumeration of hidden resources |
| POST W`/resources/{id}/move-preview` | newParentId → audience diff | Controller plus edit on destination; preserve restricted boundaries |
| POST W`/resources/{id}/move` | newParentId,confirmedPreviewHash → Resource | Same, transactionally re-evaluate tree and versions |

`GrantInput = {principal: {type:"account",id:UUID}|{type:"room",id:UUID}, effect:"allow"|"deny", capabilities: Capability[], inheritToDescendants:false, notBefore?, expiresAt?, delegationCeiling?}`. Canonical capabilities are DATABASE's nine values; mode is `inherit|restricted`. Preview hash binds policy epoch, proposed change and relevant versions; changed membership/ancestry requires a new preview. Never create a public/anonymous private grant.

## Presentations and television

| Method and route | Input → output | Authorization / behavior |
| --- | --- | --- |
| POST W`/archives/{archiveId}/presentations` | title,format,recipe → Presentation | `contribute` + `view` all sources; restricted destination |
| GET/PATCH W`/presentations/{id}` | → DTO / title,recipe → new revision | `view` / `edit` + source checks; immutable previous recipe |
| POST W`/presentations/{id}/renders` | revision → render job | `edit` plus source rights; dedupe by recipe/source hashes |
| POST W`/presentations/{id}/playback-sessions` | mode,receiverReference? → PlaybackSession | `view` on presentation and every pinned source; no hidden partial rendering |
| POST W`/playback-sessions/{id}/renew` | receiver proof → renewed short expiry | Original user/receiver session, all source checks; proposed <=30 s authorization refresh |
| DELETE W`/playback-sessions/{id}` | → 204 | Session owner/controller revoke; stop receiver delivery |

Recipe: `{schemaVersion:"1",segments:[{sourceId,sourceVersion,type:"image"|"video"|"audio"|"text",startMs?,endMs?,durationMs?,caption?,attribution}], transitions:{style:"none"|"fade",durationMs}, soundtrackSourceId?}`. Durations/ranges validated; source text renders as safe text; music requires cleared usage. All recipe sources and soundtrack appear in PresentationSource. No private original on a public receiver URL.

## Capsules and legacy

| Method and route | Input → output | Authorization / behavior |
| --- | --- | --- |
| POST W`/archives/{archiveId}/capsules` | CapsuleInput → draft Capsule | Creator controls all payload sources; dedicated restricted content boundary |
| GET W`/capsules/{id}` | → creator management DTO | Creator only; another user receives no management/payload metadata; recipients use their own invitation/open routes |
| PATCH W`/capsules/{id}` | draft rules/recipients/payload → Capsule | Creator; only draft, If-Match |
| POST W`/capsules/{id}/seal` | previewHash,payloadHash → sealed Capsule | Creator step-up; all source rights and rule checks; recipients pending |
| POST W`/capsules/{id}/unseal` | reason → draft Capsule | Creator; before availability/opening only, invalidate seal |
| POST W`/capsules/{id}/cancel` | reason → Capsule | Creator; cancelled before any opening; otherwise withdrawn for future access |
| GET `/v1/me/capsule-invitations` | → neutral available/snoozed summaries | Recipient; no payload/title while unopened |
| POST `/v1/me/capsule-invitations/{recipientId}/open` | explicitAcceptance:true → capsule-scoped view session | Bound recipient only, current release eligibility, atomically state opened |
| POST `/v1/me/capsule-invitations/{recipientId}/decline` | → recipient state | Recipient; no payload processing needed |
| POST `/v1/me/capsule-invitations/{recipientId}/snooze` | until → recipient state | Recipient; snooze does not grant content access |
| POST `/v1/me/capsule-invitations/{recipientId}/revoke` | → revoked state | Recipient withdraws future delivery acceptance |
| POST W`/archives/{archiveId}/legacy-instructions` | scope,stewards,exclusions,policyVersion → draft instruction | `manage_legacy` + creator control of scoped resources; no third-party expansion |
| GET W`/legacy-instructions/{id}` | → role-filtered instruction | Creator; nominated steward sees only their proposed scope and duties, not sealed content/other stewards' private details |
| POST W`/legacy-instructions/{id}/activate` | reviewedScopeHash → active instruction | Creator step-up; supersedes prior revision; at least one exact accepted designation, unaccepted alternatives remain ineligible |
| POST W`/legacy-designations/{id}/accept` | scopeHash → accepted designation | Nominated steward, exact revision |
| POST W`/legacy-instructions/{id}/revoke` | reason → revoked instruction | Creator step-up; cancel future releases/delegations |
| POST W`/evidence-uploads` | purpose, instructionId or resourceId, byteSize, mime, sha256? → EvidenceUploadSession | Bound accepted steward for legacy_claim or resource editor for rights; upload-only instructions, purpose-bound quarantine; no evidence bytes returned |
| POST W`/evidence-uploads/{id}/complete` | partManifest,sha256 → validation status | Session owner, CAS/version/idempotency; server validates hash/type/size/malware before ready |
| GET W`/evidence-uploads/{id}` | → status and one-time evidence reference if ready | Owner only; expires under D-07; reference bound to same workspace/purpose/target |
| POST W`/legacy-claims` | instructionId,evidenceUploadReferences[] → submitted claim | Bound accepted steward or documented case intake; no content access |
| GET W`/legacy-claims/{id}` | → role-filtered claim status | Claimant, creator, designated reviewer only; evidence separate |
| POST `/v1/staff/legacy-claims/{id}/reviews` | decision,policyVersion,reason → review | Valid independent legacy_reviewer + step-up; evidence permission logged |
| POST `/v1/staff/legacy-claims/{id}/evidence-sessions` | evidenceId,caseReason → short-lived case-scoped delivery session | Assigned qualified reviewer + step-up; evidence access audited, never served through public/media routes |
| POST `/v1/staff/legacy-claims/{id}/dispute` | grounds → disputed claim | Qualified case staff; affected person uses privacy case to lodge challenge |
| POST `/v1/staff/legacy-claims/{id}/activate` | expectedInstructionHash → activated claim | Reviewed decision, expired challenge window, no hold; creates bounded delegations atomically |

`CapsuleInput = {title, payload:[{resourceId,sourceVersion}], recipients:[{accountId,releaseCapabilities:["view"]}|{verifiedInvitationReference,releaseCapabilities:["view"]}], rule:{type:"at_time",releaseAt,displayTimezone}|{type:"verified_death",legacyInstructionId}, notificationMode:"neutral"|"none"}`. Only `view` and separately approved `export` are allowed releaseCapabilities; they apply to the exact sealed version and become effective only after that recipient explicitly opens and current release checks pass. The title is creator-private until explicit opening. Email recipients must first accept a verified workspace invitation; this creates membership but no payload rights. Creator management GET never bypasses recipient opening. System scheduler eligibility checks use internal authenticated jobs, not an unauthenticated “release now” endpoint.

Evidence intake follows a dedicated EvidenceUploadSession, not the MediaAsset upload/delivery path. Once validated, its one-time reference can be consumed only by the matching instruction claim or resource rights record, atomically linking the resulting protected BlobObject. Abandoned/rejected evidence is purged under D-07. Reviewer evidence delivery uses the gateway's case-scoped mode, independent from ordinary `view`/`export` grants. Documented alternative legal case intake must provide equivalent verified authority; it is not a public claim-creation bypass.

## Public exhibitions, assistance and lifecycle

| Method and route | Input → output | Authorization / behavior |
| --- | --- | --- |
| POST W`/archives/{archiveId}/exhibitions` | title,theme,sanitized selection → Exhibition draft | `contribute` + `publish` on every included resource |
| POST W`/exhibitions/{id}/submit` | snapshotHash → submitted snapshot | Controller; explicit public consent/rights coverage |
| POST `/v1/staff/exhibitions/{id}/reviews` | snapshotHash,reviewType,decision,reason → review | Independent curator or rights_reviewer; two distinct reviewers |
| POST `/v1/staff/exhibitions/{id}/publish` | snapshotHash → Publication | Qualified curator, both approvals, current rights, audit + outbox |
| POST W`/exhibitions/{id}/withdraw` | reason → withdrawn state | Controller; staff can suspend for rights/safety |
| GET `/v1/public/exhibitions[/{slug}]` | theme?,date?,cursor → public safe DTOs | Published approved snapshots only; editorial/title/date sort, no popularity |
| GET `/v1/public/media/{opaquePublicId}` | → public derivative stream | Publication still active; no private blob route; bounded cache lifetime |
| POST `/v1/public/reports` | publicationSlug,category,details,contact? → case receipt | Rate-limited unauthenticated option; safe receipt no case enumeration |
| POST W`/exhibitions/{id}/contributions` | proposedCitation/proposedText → moderation case | Authenticated volunteer; review queue, no immediate public edit |
| POST W`/consents` | purpose,processor,scope,policyVersion → ConsentRecord | Self; separate from terms, explicit choice |
| POST W`/consents/{id}/withdraw` | → 204 | Self; cancel pending/future assistance |
| POST W`/assistance-jobs` | feature,inputIds,consentId,costCeiling → job | Optional G5 enabled, view/edit appropriate, approved processor |
| GET W`/assistance-jobs/{id}` | → status and private labeled suggestion | Requester + current input rights; withdrawn consent blocks new delivery |
| POST W`/assistance-jobs/{id}/decision` | accept|reject → derivative/annotation reference | Requester/controller, version-bound; never overwrite original |
| POST W`/archives/{archiveId}/exports` | scope,format:"portable_v1",includeOriginals:true → ExportJob | Explicit `export` on every selected source; report exclusions without leaks |
| GET W`/exports/{id}` | → state,expiry,authorized download reference? | Requester/current export scope; no direct object-storage URL |
| POST W`/exports/{id}/download-sessions` | → short-lived delivery session | Recheck policy/content epoch, step-up for full archive |
| GET/PATCH W`/subscription` | → own billing DTO / requested plan → checkout proposal | Billing owner; external checkout purchase separately authorized; cancellation never deletes media |
| POST `/v1/privacy-cases` | type,scope,details → receipt and due status | Authenticated account or safe alternative verification intake |
| GET `/v1/privacy-cases/{id}` | → own role-filtered status | Requester/assigned privacy_operator; no case guessing |
| GET `/v1/staff/jobs/{id}` | → redacted operational state | Scoped ops role; no raw private content |

Future checkout/payment webhooks must verify signatures, deduplicate provider events, reconcile out-of-order state and never generate a content-deletion command. Private analytics, advertisements and ranking endpoints are intentionally outside the product.

## Async events and delivery

Internal outbox envelope `{eventId, type, workspaceId, aggregateId, aggregateVersion, occurredAt, policyEpoch, payloadReference}`. Initial types: `upload.completed`, `media.ready`, `policy.changed`, `presentation.render_requested`, `capsule.eligibility_due`, `capsule.recipient_available`, `legacy.claim_approved`, `legacy.claim_activated`, `exhibition.published`, `exhibition.suspended`, `export.requested`, `deletion.requested`, `consent.withdrawn`, `subscription.changed`. A consumer rechecks current state, rights, consent, hold and version. Late events cannot resurrect deleted resources, open a capsule or republish a withdrawn snapshot.

Use polling for job status in R1; SSE/websocket is optional later and must apply the same authorization on subscribe and every event. Never include private event payload in push/email. Contract tests must cover all documented routes, DTO redaction, error behavior, idempotency, stale versions, rate limits and authorization; generate OpenAPI/SDKs only after the actual schema is implemented and validated.
