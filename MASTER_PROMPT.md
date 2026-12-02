# Master development assignment

Build **legasee.art**, a private-first platform for authentic life archives and respectful memory presentations: **One life. Many perspectives.** The product supports living people, families, designated successors and separately curated public historical exhibitions. Preserve real originals and people's control over their stories. Follow [AGENTS.md](AGENTS.md).

## Read before implementation

Read all 15 files listed in [README.md](README.md), starting with PRODUCT_VISION, REQUIREMENTS, SECURITY_PRIVACY, DIGITAL_LEGACY and ROADMAP. Then read DATABASE, API_SPECIFICATION and ARCHITECTURE together. Apply the local stack and version decisions in the [M0 review](docs/review/m0-review.txt). Production hosting and worker deployment remain subject to their gates.

Read the current implementation status in README and the evidence register before extending a slice. M1 began with the synthetic private archive flow. The [M0 review](docs/review/m0-review.txt) records the owner's reconciliation of the earlier conversation gap.

## First assignment — M0

1. Inventory files and summarize the product invariants, current executable state and missing prerequisites.
2. Run the package checker if Python 3 is available, and review the traceability/report data. Distinguish documentation checks from product tests.
3. Create a reviewable M0 plan tied to D-01 through D-16 and G0. Record owner, decision, evidence, date and downstream impact for each resolution. Do not make private archival data available to external services to conduct discovery.
4. Propose the M1 vertical slice: synthetic user authentication, private workspace, living-person archive, local upload quarantine, original preservation, deterministic derivatives, manual memory creation, owner-only playback and a portable export. Design the policy engine early, including future restricted/capsule boundaries.
5. Define proposed folder/command choices, dependencies, contract artifacts, threat assumptions and test fixtures before creating executable scaffolding. Get human resolutions for blocking product/legal/service decisions; make routine reversible technical choices within the approved slice autonomously.
6. Stop the M0 report at an explicit G0 assessment. Do not label implementation authorized for paid services or public deployment merely because this prompt describes them.

## Work after M0

Implement approved milestones in ROADMAP sequence. For each slice:

- State its REQ and WF identifiers, entry gate and acceptance tests.
- Build the API/policy/model path with synthetic data before polishing clients. No UI-only privacy.
- Implement contracts, database constraints, audited state transitions and queued-job idempotency together.
- Verify successful use and boundary failures: second workspace, non-member, revoked recipient, stale worker, locked capsule and withdrawn public publication as applicable.
- Demonstrate DE/EN and keyboard/screen-reader operation for the changed flow.
- Record exact commands actually introduced and run. Commit no secrets or real family material. Provide migration/rollback notes for data-affecting changes.
- Present actual behavior and evidence, list remaining gaps and update affected documentation. Do not mark later milestone checkboxes complete by inference.

## Deliverables expected from future development

Proposed client/service source; validated OpenAPI 3.1 contracts; migrations and policies; synthetic fixtures; meaningful unit/integration/end-to-end and real-device tests; reproducible local environment; infrastructure definitions; secret-variable inventory without values; deployment/rollback/restore runbooks; accessible DE/EN UI; portable archive schema and offline viewer; risk/decision register; release evidence.

These are **future deliverables**, not files asserted to exist now. A production release additionally requires every applicable gate in ROADMAP, including legal review, funding, recovery exercise, rights review and device/accessibility acceptance.

## Required reporting format

Explain the achieved behavior first, then evidence, limitations and the next dependency. Separate completed implementation from documented intent. Include requirement/test IDs and the file paths reviewers need. If blocked by a decision, continue independent authorized work and ask only for the specific missing decision. Never fill a gap with an unsupported promise.
