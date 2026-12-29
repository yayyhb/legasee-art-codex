# legasee.art — Codex development package

**One life. Many perspectives.** / **Ein Leben. Viele Perspektiven.**

Specification baseline 1.0 · **M2 local development, 2026-12-16.** A synthetic account can sign in, create a private archive for a living person, upload a file to encrypted quarantine and add and find self-authored memories in a private timeline.

The product owner granted G1 project approval on 2026-12-11 for continued local development with synthetic data. Technical G1 acceptance remains partial. The G0 scope sets the external service budget at EUR 0. [G1 decision and open checks](docs/review/g1-owner-decision.txt) · [G0 assessment](docs/review/m0-review.txt)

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

Under **Write a memory** / **Erinnerung festhalten**, select your archive, enter a title, your recollection and optionally an approximate year. The private timeline lists memories in year order and puts undated entries last. It shows authorship when the perspective is visible. The service encrypts the submitted text. To read your original text in the single-profile synthetic demo, start `tools/run_private_archive.py demo --fixture-reader` with the same Python interpreter. Select **Schilderung lesen** or **Read recollection** next to its title. Closing the text removes it from the page. A dedicated service can also handle reads as described in the deployment guide. [Memory intake](docs/review/m1-manual-memory.txt) · [Owner read evidence](docs/review/m1-memory-read.txt)

Under **Erinnerungstitel durchsuchen** or **Search memory titles**, enter part of a title and press Enter. The timeline shows matching titles from the selected archive in date order. **Alle Erinnerungen anzeigen** or **Show all memories** returns to the full timeline. Title search also works with the text reader offline. [Search evidence](docs/review/m1-title-search.txt)

To find a period in the timeline, enter a start year, an end year or both under **Zeitraum (optional)** / **Year range (optional)** and submit the search. Both ends are inclusive. Select **Nur Erinnerungen ohne Jahresangabe** / **Only memories with an unknown year** to find undated entries. Either filter can be combined with a title fragment. [Year filter checks](docs/review/m2-year-search.txt)

For a writing prompt, select **Lebensfrage anzeigen** or **Show a life question** in the memory form. Skip to another question or pause and keep writing freely. Saving while a question is visible links it to your private recollection. The timeline and the offline text archive show the question in the reader's chosen language and preserve your own words. [Life questions and acceptance tests](docs/review/m2-life-questions.txt)

To find your answers, choose **Mit Lebensfrage** / **With a life question** in the timeline and press **Suchen** / **Search**. Choose **Ohne Lebensfrage** / **Without a life question** for free writing. **Textsprache** / **Text language** filters by the language you selected when saving your text. You can combine these filters with a title and year range. [Search and privacy checks](docs/review/m2-perspective-search.txt)

With the reader attached, select **Eigene Texte als ZIP herunterladen** or **Download my texts as ZIP** under the timeline. The download includes the archive's eligible texts even when a title search is active. Extract the ZIP and open `viewer/index.html`. It includes the verbatim texts, their attribution and approximate dates, structured JSON and SHA-256 checksums. Anyone with the downloaded file can read it. The local text-only selection supports up to 256 memories per archive. [Export evidence](docs/review/m1-text-export.txt)

To check a downloaded text archive offline, run the following command from this checkout. Supply the actual ZIP path. Omit `--viewer text-viewer` for verification alone or use a new directory name to rebuild both pages. Open `text-viewer/index.html` to read the result. Add `--lang en` for English messages. Python's standard library suffices. The checks verify consistency within the archive. Establishing its origin requires independent evidence. [Offline text archive checks](docs/review/m2-offline-text.txt)

```powershell
& "$env:LOCALAPPDATA/Python/pythoncore-3.14-64/python.exe" -B tools/read_text_archive.py legasee-texts.zip --viewer text-viewer
```

To restore the texts into a fresh offline workspace, run the command below with a new folder name in an existing local directory. Open `recovered-texts/viewer/index.html` when it finishes. The folder contains the exact source ZIP, a SQLite database with the texts and their original attribution and dates, and the two viewer pages. It holds a readable local copy. Restoration creates no account or sharing grants in the application. [Recovery checks](docs/review/m2-text-restore.txt)

```powershell
& "$env:LOCALAPPDATA/Python/pythoncore-3.14-64/python.exe" -B tools/read_text_archive.py legasee-texts.zip --restore recovered-texts
```

After a ZIP download, select **Prüfsumme für diesen Download speichern** / **Save checksum for this download**. Keep the small `.sha256` file separately. Add `--checksum legasee-texts.zip.sha256` to either offline command to compare the selected ZIP with that exact download before opening or restoring its records. Use the checksum from the same download, even if a later export contains the same memories. [Download checksum checks](docs/review/m2-download-checksum.txt)

Select the destination archive, choose a generated file of 1 byte to 1 MiB and submit it to quarantine. After an interrupted transfer, selecting the same file and destination again in the same tab resumes the session. The status shows when the bytes have reached SeaweedFS. Closing the demo discards its temporary database and objects. A separately provisioned service keeps its key in its own profile.

Replace `demo` with `text-test` to exercise sign-in, the private timeline, search, text reading, export and recovery without starting SeaweedFS. This run omits uploads and media checks.

Replace `demo` with `test` for the automated API and browser checks including uploads. Test mode generates its credentials, compiles the service, applies the migrations and uses the installed Edge or Chrome. The test compares the stored bytes with the original fixture. The browser test checks a canonical WAV and an unsupported file using a disposable DPAPI key. Promotion to private original storage, playback and full archive export with original media remain open at G1. [Toolchain setup](docs/engineering/DEPLOYMENT.md) · [API contract](packages/contracts/private-archive.yaml) · [WF-01 evidence](docs/review/m1-private-archive.txt) · [WF-02 intake evidence](docs/review/m1-quarantine.txt)

Each completed upload queues a private validation job. With a validation service attached, use **Check last upload** or **Letzten Upload prüfen** to read the result. Both outcomes keep the file in quarantine. The default demo queues work. To attach a broker running under a separate Windows account, follow [local service setup](docs/engineering/DEPLOYMENT.md#dedicated-local-validation-service).

New uploads also queue an independent malware check. Run `python -B tools/run_private_archive.py screening-test` on a prepared Windows host to require a real ClamAV result for a generated WAV. On this workstation the restricted process encountered a Windows loader denial. Original promotion remains closed. [Scanner setup and acceptance](docs/engineering/DEPLOYMENT.md#local-malware-screening)

Run `python -B tools/run_private_archive.py custody-fixture` to exercise a service restart, missing wrapping key and membership revocation with disposable browser uploads in one Windows profile. The separate `custody-test` command requires the public descriptor from the broker account and passed on this Windows host with two accounts on 2026-12-11. [Execution record](docs/review/m1-key-custody.txt) and [two-account procedure](docs/engineering/DEPLOYMENT.md#two-account-acceptance)

On the prepared Windows x64 workstation, run the separate media sandbox check with the command below. It builds two local executables using the installed Go 1.26.4 standard library. It exercises Windows isolation, verifies generated WAV headers and uses the pinned FFmpeg build to compare every decoded PCM sample by SHA-256. [Decoder evidence](docs/review/m1-pcm-decode.txt) [Host test and scope](docs/review/m1-media-sandbox.txt)

```powershell
& "$env:LOCALAPPDATA/Python/pythoncore-3.14-64/python.exe" -B tools/test_media_sandbox.py
```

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
| [TESTING.md](docs/engineering/TESTING.md) | Required tests, local execution records and acceptance gaps |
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
