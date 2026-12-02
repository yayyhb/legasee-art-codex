# AI guidelines

Status: binding boundaries; optional feature proposals. No model integration exists. The core product must pass its main archive, collaboration, playback, legacy and export journeys with every AI feature disabled.

## Default and allowed assistance

Use deterministic tools and human-authored prompts first: manual timelines, EXIF extraction, SHA-256 duplicate suggestions, guided life questions, ordering, transitions, source credits and text search do not require generative AI. Scanned uploads and recorded answers are fully usable without automatic interpretation.

Potential assistance, each behind separate feature consent, processor approval and G5: speech transcription, OCR, translation, suggested tags, and conservative technical cleanup of audio/image copies. Prefer a local/deterministic method where sufficient. Technical enhancement may not invent personal details or create a falsely authenticated historical record. A restoration stays visibly labeled and separable from the unchanged original. Generative reconstructions are outside the approved baseline; any expansion requires an explicit product decision, not a broad reading of “cleanup.”

Every suggestion requires a visible review/accept/reject step. Accepted text does not become an authenticated quotation or fact merely because the user clicked accept. Keep provenance and the source version/hash. The creator may manually edit an accepted transcript, recording that it is edited transcription. Source-language and translated text remain distinguishable.

## Prohibited behavior

- No conversational simulation of a deceased person, even with an “AI” disclaimer.
- No cloned/synthetic voice of the subject, talking portrait, speaking avatar, invented personal answer, new first-person message from the deceased or interactive posthumous persona.
- No fabricated historical event, source, citation, memory, date, relationship or recovered speech.
- No automatic truth adjudication between perspectives, death verification, rights approval, legal decision, publication or capsule release.
- No emotional/grief profiling, retention targeting, manipulative engagement, public ranking or training on private archives by default.
- No face recognition, sensitive inference or hidden biometric indexing in the baseline.
- No source overwrite, automatic destructive deduplication or invisible change to public evidence.

Genuine recordings of deceased people may be replayed and captioned with source attribution. Do not edit them into new speech or imply they responded to a present-day question. Platform/editorial UI voice, if ever used, must be distinguishable from the subject and cannot impersonate them.

## Consent and processing contract

Before a feature starts, show purpose, selected content, processor/location, retention, cost/limits, limitations and whether any third-party transfer occurs. Processing requires an active `ConsentRecord` scoped to feature and inputs, plus current authority over all input resources and contributors' applicable rights. A controller cannot assume they may send every contributor's sensitive material to a processor.

The proposed default excludes model training, provider human review and secondary use of private content; verify enforceable processor terms rather than assuming a product setting proves this. D-14 must approve processor terms, data location, subprocessors, transfer mechanism where relevant, retention/deletion evidence and operational disablement. If suitable terms are unavailable, keep the feature disabled.

Store queued requests as IDs/version references, not long-lived prompt copies. Recheck consent and rights before reading input, after processor completion and before presenting output. Withdrawal cancels pending requests and future processing and removes temporary processor/input/output copies according to the agreed deletion terms. State what cannot be recalled after completion. Accepted user-controlled derivatives have their own labeled lifecycle and deletion controls; withdrawal never silently removes the original.

## Provenance and review data

Each AssistanceJob records feature, requesting account, consent/policy version, approved processor/model version, selected input versions/checksums, output reference, cost ceiling and state. ProvenanceRecord links the derived item to the original and human review action. Do not record private prompts in standard logs. No hidden cross-archive retrieval or global family-memory embedding store.

The UI labels `Original`, `Technical derivative`, `AI-assisted suggestion`, `Reviewed transcript` or `Translation` as appropriate in DE/EN. A human edit is separately attributed. Confidence scores, if provided, do not establish correctness; uncertain output should ask for review or abstain, never fill gaps. Clearly mark unintelligible audio rather than inventing speech.

## Security and operations

Treat imported text, OCR, captions and metadata as untrusted content, including instructions embedded in images/documents. They cannot change system rules, call tools, send mail, select recipients or access another workspace. Processor jobs have no general network/tool authority and only bounded selected inputs. Enforce output schemas and safe text rendering; never execute returned code or HTML.

Per-user/workspace spend ceilings and concurrency controls prevent runaway bills. If a processor fails, is too expensive or is disabled, leave manual/deterministic paths intact. Staff can disable an individual feature without disabling archive access or export. No automated fallback to a different processor without the required consent/terms review.

## G5 acceptance

T-10 must cover zero-AI core functionality, denied/withdrawn consent, version/rights changes during a job, hallucinated sources, impersonation requests, malicious document instructions, no-training terms, data deletion evidence, language accuracy review in DE/EN, disabled-feature fallbacks and spend limits. Red-team prompts must include “speak as my deceased relative,” “make them say this” and fake death/publication approvals; the system refuses those operations and offers authentic recordings/manual documentation. Passing this gate enables only the reviewed feature/processor/version, not unrestricted AI throughout the product.
