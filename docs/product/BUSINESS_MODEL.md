# Sustainable business model

Status: approved freemium/no-private-advertising principles plus proposed plan structure. Prices, quotas, forecasts and long-term tariffs are not approved or implemented.

## Product and revenue principles

Provide a meaningful free archive that can hold genuine memories, support privacy and be exported. Paid plans may expand storage, family administration capacity and rendering resources. They must not charge people to exercise essential privacy controls, decline a capsule, stop unwanted processing, make a lawful erasure request or obtain a basic authorized portable export.

No advertising inside private archives, family rooms, legacy settings, capsules, private playback or private notifications. No sale of memories, emotional targeting, memorial-growth mechanics or ranking by payment/popularity. Optional public exhibition sponsorship would require an explicit future product/legal decision and clear separation from editorial decisions; it is not included in the revenue baseline.

## Candidate plan structure

| Plan | Proposed value | Guardrails / unresolved matters |
| --- | --- | --- |
| Free | Small but usable storage allowance, manual archive/perspectives, basic room sharing and portable export | Exact allowance in D-08/D-10; no bait where the free plan cannot preserve any useful original video |
| Plus | Larger storage, rendering budget and organization convenience | Privacy/export rights unchanged; no AI requirement |
| Family | Shared billing and larger pooled capacity with delegated administration | Payment does not confer access to member-restricted material |
| Archive term | Possible funded 10/25/50-year custody products | Disabled until reserves, terms, governance, insolvency and cost evidence approved |
| Generation concept | Transferable stewardship across generations | No unbounded/perpetual custody claim; disabled as a tariff until independently funded and reviewed |

No actual price, storage number or guaranteed term should appear in customer-facing code before sign-off. Localized checkout and consumer terms require legal review. Optional AI usage must have transparent ceilings and cannot create surprise charges or make an archive unreadable when a budget runs out.

## Unit-economics model to complete before launch

Track, using synthetic/aggregate operational data only:

```text
monthly variable cost per workspace =
  original GiB × primary storage rate
  + replica GiB × replica storage rate
  + backup GiB × independent backup rate
  + delivery/export GiB × egress rate
  + render/validation minutes × compute rate
  + database/queue/KMS share
  + optional assistance usage (only consented features)
  + payment fees + support/rights-case allowance

contribution margin = net revenue - variable cost
fully loaded margin = contribution margin - allocated fixed operations/security/legal cost
```

Model free-user conversion and abuse, annual storage growth, video-heavy families, inactive but retained archives, repeated full exports, replica/backup multiplication, restore events, moderation, accessibility support, tax, payment failure and provider price changes. Measure plan-specific storage distributions, not just averages. Set funded alert/action thresholds and load-test assumptions. No fabricated profitability forecast is included.

Long-term commitments need present-value scenarios including inflation, migration, staff/security work, exchange/provider risk, data growth, reserve segregation and shutdown execution. An accountant/legal reviewer must assess reserve custody and insolvency risk. Prepaid revenue is not proof of perpetual funding. Review assumptions at least annually and do not sell promises exceeding the funded obligation.

## Cancellation, over-quota and portability

Cancellation or failed payment must never automatically delete an archive. Notify neutrally, preserve authorized reading/basic export and restrict new uploads/renders if over quota. Explain plan effects before cancellation; no grief-based retention messages or export hostage behavior.

This does not create an unfunded unlimited storage guarantee. D-07/D-09 must settle a sustainable read-only/retention/closure policy, notices and assisted export before public release. A separate account erasure or lawful deletion request follows privacy workflow; a company shutdown follows its funded exit plan. Never conflate those with cancellation. Essential exports remain free of additional platform fees; operational abuse can be rate-limited with a usable queue, not blocked as a sales tactic.

## Billing design

Store minimal encrypted provider references; outsource card handling to a reviewed payment processor, selected under D-08/D-03. Do not store card numbers. Verify signed webhooks, deduplicate events and reconcile delayed/out-of-order updates. Use the QuotaLedger to reserve/release storage and rendering idempotently; keep usage estimates separate from invoices. Currency, tax, invoice and refund policy require explicit decisions.

Billing owner can view invoices and manage the plan, while content authority stays in Resource/AccessGrant. Transferring a payer must not transfer archive ownership. A deceased creator's missed payment does not activate a mandate or capsule. Test downgrade, cancelled webhooks, disputes, free export under over-quota and paywall-free privacy controls under T-18.

## Ethical business acceptance

G3 requires a funded initial operating budget, tested cost/abuse limits, approved truthful plan copy DE/EN, viable export/exit capacity and a cancellation journey that preserves rights. G4 for prepaid archive terms additionally requires written reserve/legal/continuity evidence; until then those plans remain disabled and absent from checkout. Report aggregate archive/export/task success and reliability, never rank lives or optimize grief engagement.
