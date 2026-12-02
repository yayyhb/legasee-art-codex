# Design system and interaction requirements

Status: proposed design system to validate with people and devices; no finished interface or accessibility certification. Build a calm, readable archive with a museum-like public exhibition area. Avoid visual or behavioral pressure around grief, deadlines or personal disclosure.

## Voice, structure and identity

Brand: `legasee.art`; tagline “One life. Many perspectives.” / “Ein Leben. Viele Perspektiven.” Use direct, respectful language. Prefer “life archive,” “contribution,” “perspective” and “available message” over language implying resurrection or a person speaking from beyond death. Ask what the user wants to preserve or share; never assume the subject has died.

Primary private navigation: My archives, Family rooms, Presentations, Capsules, Legacy settings, Export and Account/privacy. A living archive offers Overview, Timeline, Media, Perspectives, People and Guided questions. Keep Public exhibitions a distinct destination with visible public-context cues; never mix private memories into public search results or recommendations.

The home screen supports resuming a task and finding one's own material. No engagement feed, trending lives, streaks, follower numbers, “most loved” labels, surprise anniversary autoplay or escalating reminders. Guided questions can be skipped, paused and disabled without penalty.

## Initial visual tokens — proposals to test

| Token | Initial value / use |
| --- | --- |
| `color.canvas` | `#FAF8F3`, warm neutral background |
| `color.surface` | `#FFFFFF`, cards/dialogs |
| `color.text` | `#202724`, primary body |
| `color.muted` | `#49534D`, secondary text; verify each actual pairing |
| `color.accent` | `#245747`, primary action/focus accent |
| `color.danger` | `#8A2525`, destructive action text paired with icon/label |
| `color.focus` | `#175CD3`, visible focus ring with offset on tested surfaces |
| Spacing | 4, 8, 12, 16, 24, 32, 48 px scale |
| Corners | 8 px controls, 12 px cards; avoid excessive decorative containers |
| Body type | System sans-serif, initial 18 px web body, relative units and user scaling |
| Headings | 24/32/40 px starting scale; legible humanist/serif option only with licensed local font |
| Motion | Short fades <= 200 ms; reduced-motion mode disables nonessential animation |

These are not a validated palette. Test contrast for every state, including disabled/error/focus/selected/media overlay, before acceptance. Keep original photo colors intact unless the user chooses a clearly labeled derivative. No remote font dependency in the offline viewer.

## Accessibility baseline

Target WCAG 2.2 AA for web and equivalent critical-path accessibility on native clients; use the standard's testable criteria as the baseline, not a claim that compliance is achieved. [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/).

Product-specific acceptance includes keyboard-only upload and organization, visible/unobscured focus, semantic headings/landmarks, named controls, predictable dialog focus return and an alternative to drag-only timelines. Do not rely on color, hover, motion or sound alone. Provide generously sized targets (44 × 44 logical units as an internal design goal), readable spacing and text scaling without clipping. Test 200% zoom and narrow reflow, native large text and screen readers manually.

Video/audio workflows need captions/transcripts where available and a way to create/correct them manually without AI. Preserve genuine audio. Caption availability and limitations are visible; do not imply an upload has accurate captions because a job was queued. Image descriptions can be manually authored; automatic descriptions, if added, are reviewed suggestions. Audio descriptions for curated public video must be considered in the accessibility acceptance review.

No autoplaying audio. Playback exposes pause/stop, volume, captions and elapsed position with accessible labels. Avoid flashing effects. Reduced motion also applies to slideshow transitions. Sensitive documents use accessible structured text alternatives where legally available, while retaining the original.

## Privacy and consent interaction patterns

**Create/upload:** default “Only you.” Show the destination and current audience before committing. Selecting a family room does not silently grant the room all linked resources. Metadata review explains location/date exposure. Upload progress is resumable and errors preserve completed work.

**Share:** resource → audience → capabilities → effective preview → confirm. Separate viewing, original export and audience management. Display restricted sub-items that will remain excluded without leaking titles to unauthorized users. Explain that downloaded copies cannot be recalled. No preselected public sharing or full address-book upload.

**Permission change/move:** show what people gain/lose, explain inherited versus restricted permissions in plain language and require a fresh preview if the underlying audience changed. Avoid technical policy jargon in the consumer UI. Example: “This contribution stays private until its author shares it.”

**Public submission:** explicit “Public exhibition” context, source/rights checklist, preview of exactly what becomes public, editorial status and withdrawal/correction options. Public release must never be the default save action.

**AI:** feature-specific choice after a clear explanation of selected inputs, processor and purpose; equally visible decline/manual path. Original and assisted output stay adjacent/comparable. Never suggest the subject authored generated words.

## Capsules and legacy settings

Capsule composer separates message, recipients, release rule and final preview. Show local date/time plus timezone and unambiguous server instant; DST ambiguity must be resolved explicitly. Confirm what happens if a recipient declines or a death claim is disputed. No countdown pressure for recipients.

Recipient notification is neutral: “A personal message is available. You can open it whenever you choose.” Provide Open, Remind me later and Decline without previewing content. Decline is respected; no repeated solicitation. A communal TV must not automatically reveal capsule availability or payload.

Legacy settings show current instruction revision, accepted/pending stewards, exact responsibilities, excluded material and revocation path. Distinguish nomination from activation. Explain that legal inheritance and platform designation are not identical and unresolved claims can pause access. Allow printing/downloading a human-readable summary without exposing secrets or sealed content.

## Multiple perspectives and historical truth

Event view displays separate attributed cards with their dates/sources and claim labels: fact, recollection, interpretation. Do not collapse disagreement into a synthetic narrative. Author corrections and curator annotations remain distinguishable; erasure can remove material without inventing a replacement history. Approximate dates show “circa,” ranges or unknown, never fake precision.

Public exhibits foreground citations, provenance, source limitations, licenses and correction/report controls. Order by theme, chronology, title or explicitly labeled editorial selection. No public counts suggesting whose life matters most. Ordinary lives appear alongside prominent people using the same review standard.

## Television and shared-screen design

TV viewer uses a high-contrast large-text layout, safe margins, clear remote focus and no hover-only actions. Pair from a personal authenticated device using a short-lived code; personal device confirms the chosen display and presentation. Receiver shows only the selected playback session, never personal account/email or whole archive.

Before casting/AirPlay, explain that everyone near the display may see/hear the selected presentation. Stop/disconnect must be obvious on sender and receiver. Do not cast notifications or use screen mirroring as the only claimed privacy-preserving integration. Network loss, expired rights and receiver sleep end safely. R1 support is a tested compatibility matrix; native TV store apps are later scope.

## DE/EN localization

All UI strings come from catalogs with semantic keys, plural rules and translator context. Do not concatenate translated sentence fragments. Include German/English legal/privacy notices, error recovery, empty states, notification templates, captions UI, consent explanations and export README/viewer controls. User-authored content is not automatically translated; assisted translation requires consent and labeling.

Use locale-aware formatting and explicit temporal uncertainty. IANA timezone is separate from language; German does not imply Germany or Europe/Berlin. Test German text expansion, names/Unicode, differing date interpretation and screen-reader pronunciation. Use language switching without clearing unsaved edits; persist the user's choice. English may be an internal fallback during development, but missing release-critical German translations block G3.

## Component/state checklist

Build accessible buttons/links, labeled inputs, date-range controls, progress indicators, media player, policy audience picker, perspective card, source credit panel, consent dialog, capsule decision screen, TV focus controls and export status. Each needs loading, empty, ready, error, unavailable, unauthorized and offline/session-expired behavior where relevant. Unauthorized states cannot expose hidden titles/thumbnails in skeletons or cached back navigation. Validate prototypes with older/less technical participants and screen-reader users before G2/G3.
