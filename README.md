# legasee.art — Codex development package

**One life. Many perspectives.** / **Ein Leben. Viele Perspektiven.**

Specification baseline 1.0 · **M1 in progress, 2026-12-02.** The first local application flow supports sign-in, workspace creation and a private archive for a living person.

This repository contains the 15 agreed development documents, a package checker, M0 decision evidence and tools for installing the local development environment. **G0 passed on 2026-12-02 for local M1 development using synthetic data and EUR 0 in external services.** Product acceptance starts at G1. [G0 assessment](docs/review/m0-review.txt)

## Start in Codex

1. Extract the ZIP. Open the extracted `legasee-art-codex` folder as the project folder in Codex.
2. Read [AGENTS.md](AGENTS.md), then [MASTER_PROMPT.md](MASTER_PROMPT.md). The master prompt is the reusable development assignment.
3. Read the G0 assessment and the scope and acceptance cases for the local M1 slice in the [M0 record](docs/review/m0-review.txt).
4. When starting M1, implement the approved slice in small, reviewable increments. Record what actually runs, test evidence and remaining gaps.
5. Before each later milestone, check its prerequisites and the [release gates](docs/product/ROADMAP.md). Do not infer permission to create paid accounts, send invitations, upload personal data or publish a service from this specification.

## Run the private archive

From the repository root on the prepared Windows x64 workstation:

```powershell
. .\tools\windows-toolchain.ps1
npm.cmd ci --prefix services/api --ignore-scripts --no-fund
& "$env:LOCALAPPDATA/Python/pythoncore-3.14-64/python.exe" -B tools/run_private_archive.py demo
```

Set two **disposable test passwords** at the hidden prompts. Open the printed loopback address, sign in as `fixture-a`, create a workspace, then an archive. Use a separate private browser window to sign in as `fixture-b`. The client supports German and English. Use generated test data only. Ctrl+C ends the demo and removes its temporary PostgreSQL database and Keycloak realm. Each run starts empty.

Replace `demo` with `test` for the automated API and browser checks. Test mode generates its credentials and uses the installed Edge or Chrome. The runner compiles the service and applies the first SQL migration on every run. See the [toolchain setup](docs/engineering/DEPLOYMENT.md), [implemented API contract](packages/contracts/private-archive.yaml) and [acceptance evidence](docs/review/m1-private-archive.txt). The full M1 media and export path remains open at G1.

## Document map — the agreed 15 files

| File | Purpose |
| --- | --- |
| [MASTER_PROMPT.md](MASTER_PROMPT.md) | Development assignment and first work order |
| [AGENTS.md](AGENTS.md) | Repository rules and product invariants |
| [PRODUCT_VISION.md](docs/product/PRODUCT_VISION.md) | Purpose, audiences, boundaries and source provenance |
| [REQUIREMENTS.md](docs/product/REQUIREMENTS.md) | Requirements, acceptance criteria, traceability and workflows |
| [ARCHITECTURE.md](docs/engineering/ARCHITECTURE.md) | Proposed stack, boundaries, media and integration design |
| [DATABASE.md](docs/engineering/DATABASE.md) | Canonical entities, fields, invariants and state machines |
| [API_SPECIFICATION.md](docs/engineering/API_SPECIFICATION.md) | Proposed HTTP contract, payloads and authorization |
| [DESIGN_SYSTEM.md](docs/product/DESIGN_SYSTEM.md) | Interaction, accessibility, localization and television |
| [AI_GUIDELINES.md](docs/product/AI_GUIDELINES.md) | Optional assistance, provenance and prohibited simulation |
| [SECURITY_PRIVACY.md](docs/governance/SECURITY_PRIVACY.md) | Rights, threat model, GDPR work and legal decisions |
| [DIGITAL_LEGACY.md](docs/governance/DIGITAL_LEGACY.md) | Succession, capsules, portable archives and exit |
| [BUSINESS_MODEL.md](docs/product/BUSINESS_MODEL.md) | Sustainable freemium and cost gates |
| [ROADMAP.md](docs/product/ROADMAP.md) | Milestones, decision register, owners and release gates |
| [TESTING.md](docs/engineering/TESTING.md) | Required tests and evidence; none run for the application |
| [DEPLOYMENT.md](docs/engineering/DEPLOYMENT.md) | Proposed environments, delivery, recovery and operations |

## Repository structure

```text
legasee-art-codex/
  README.md, AGENTS.md, MASTER_PROMPT.md
  docs/
    product/          # Six product specifications
    engineering/      # Five implementation/operations specifications
    governance/       # Two privacy/legacy specifications
    review/           # Package review report and traceability data (JSON)
  apps/               # Reserved for web, mobile and future TV clients
  services/api/       # NestJS API, SQL migration and local browser client
  packages/contracts/ # OpenAPI 3.1 subset and generated client types
  infra/              # Reserved for future infrastructure definitions
  tools/check_package.py
  package-manifest.json
```

The local browser client exercises the API. The Next.js and Flutter product clients and worker services remain future increments.

## Specification authority and unresolved matters

User-approved principles take precedence over proposed implementation choices. AGENTS contains the invariants; REQUIREMENTS owns requirement identifiers and workflow outcomes; DATABASE owns entity/state names; API_SPECIFICATION owns transport behavior; SECURITY_PRIVACY owns authorization rules; DIGITAL_LEGACY owns succession and archive behavior; ROADMAP owns scope, decisions and gates. A contradiction must be resolved explicitly across affected files before implementation.

The [M0 decision record](docs/review/m0-review.txt) fixes the local synthetic toolchain, identity provider, storage and privacy boundary. Production providers, quotas, prices, age policy, retention and jurisdiction-specific legal rules remain open. Suggested service targets are engineering acceptance targets.

## Source coverage and limits

The requested file list was recovered from the referenced conversation `6b0f3a06-43a4-83ed-88ef-a2d3fc5ae3f5`, assistant message `cbb0e430-2a6b-410f-a8c9-b86704d84728`. The available conversation reader returned only its last five exchanges; an additional older-page attempt returned no turns. Earlier detailed discussions could therefore **not** be independently checked. This package incorporates every principle explicitly restated in the current request and the recoverable decisions on perspectives, imports, archives and public exhibitions. It does not claim verification of unavailable earlier wording. See the provenance table in PRODUCT_VISION. M0 must reconcile any later-supplied earlier decisions before treating this as the final approved baseline.

Official references were consulted on 2026-12-01 for GDPR, accessibility, provider limitations, PostgreSQL authorization and media delivery. Links sit next to the relevant guidance. They are review inputs; this package is not legal advice or a compliance certificate.

## Review evidence

The [historical package review](docs/review/review-report.json) covers the original specification. [Traceability](docs/review/traceability.json) records current implementation and test scope. The manifest covers source, lockfiles, generated contract types and documentation. Run `python tools/check_package.py` to check package integrity.

No software or content license is granted or selected by this package. Select an appropriate repository license and contributor terms under D-13 before external distribution of future code or third-party material.
