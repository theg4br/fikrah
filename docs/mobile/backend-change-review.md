# Mobile design: backend change review

This document records the boundary between available backend capabilities,
approved future requirements, and unresolved product decisions. A mobile design
request does not itself create an API. Current operations and DTOs are defined in
the [API reference](api-reference.md), [models/errors](data-models-and-errors.md)
and [OpenAPI snapshot](openapi.json).

The backend owns persistence, authorization, business rules and LLM orchestration.
Flutter owns presentation, device capture, platform integration and OS scheduling.

## Capability status

| Request | Current implementation | Integration or remaining work |
| --- | --- | --- |
| Email activation/recovery | Six-digit OTP, resend limits, one-use validation and reset session revocation. | Use the documented OTP routes; challenge metadata is not returned. |
| Favorite notes | Explicit boolean assignment, server-side project filtering, state in note/search DTOs. | Use N11/N02; a favorite write does not process or revise content. |
| Display name | Required on new email registration, Google name fallback, nullable legacy names, GET/PATCH `/v1/auth/me`. | No username; follow the [display-name contract](../features/authentication/account-display-name.md). |
| Categories | Account ownership, cardinality, lifecycle, naming/color and concurrency policies approved. | Persistence, final routes/DTOs and LLM suggestion integration are not implemented. |
| Interests and goals | No stored preference or extended onboarding API. | Resolve the product decisions below. |
| Activity and achievements | Persisted note timestamps and relationships exist; no activity ledger or achievement API. | Define qualifying events, calendar semantics and computation. |
| Reminders | No synchronized reminder preferences or delivery API. | Decide local-only versus synchronized preferences. |
| Existing knowledge flows | Explicit saves, idempotent creation, processing polling, generation-aware proposals, project search, graph and SSE chat. | Preserve their documented state and retry contracts. |

## Implemented contract references

- [OTP activation and recovery](api-reference.md#otp-activation-and-recovery-preferred)
  specifies payloads, statuses, validity, resend and failure handling. Login remains
  password or Google; verification/recovery do not create a session. Passwords are
  5–128 characters without composition rules or trimming. Legacy link routes
  remain available, but production action-link routing is unconfigured.
- [Favorites](../features/note-management/note-favorites.md) describes metadata-only
  writes, last committed state, unchanged timestamps and account/project isolation.
- [Flutter integration](flutter-integration.md) covers session coordination,
  lifecycle recovery, uploads, polling and SSE finalization.

Do not infer challenge IDs, authoritative attempt counters, pagination envelopes,
provider selection, autosave or Undo from prototype UI behavior.

## Approved categories: awaiting implementation

- Categories are private to an account and shared across its projects. Each note
  has one optional category, separate from extracted concepts and graph links.
- Names contain 1–80 characters after trimming outer whitespace. Duplicate names
  within an account are rejected without case sensitivity for English letters.
  Color is optional `#RRGGBB`; lists are ordered by name.
- Deleting a category preserves its notes, removes their assignments and removes
  suggestions referring to that category.
- An LLM category suggestion stays separate until explicit acceptance. Manual
  assignment or removal establishes an override; an explicit reset re-enables
  suggestions. Reprocessing must preserve the manual decision.
- Manual assignment uses last completed write wins. Suggestion acceptance checks
  the latest processing generation and the displayed proposal.

Final API routes/DTOs must be documented before implementation. This approval does
not make category operations available in the existing backend.

## Unresolved product decisions

### Profile and onboarding

Define interest catalog versus free text, stored preferences versus LLM effects,
daily goal values/effective dates and onboarding completion/skip persistence.
No public profile, social lookup or avatar upload is implied.

### Activity and achievements

Define qualifying events, daily goal/streak rules, account/project scope,
authoritative timezone/day boundaries and grace periods. Specify how goal/timezone
changes, offline/backdated events, retries, edits, reprocessing and deletion affect
counts. Define thresholds, historical versus current counts, and permanent versus
recalculated unlocks. Text content does not prove voice capture; that requires
an explicit provenance contract. Graph layout proximity does not establish a
persisted relationship. Missing activity must not become fabricated zero progress.

### Reminders

Decide local-only versus synchronized preferences, defaults, timezone handling,
completion suppression and account-switch/logout behavior. Mobile owns permission
requests and local scheduling; backend push delivery is not implied.

## Delivery requirements

Implement independent capabilities on feature branches from current `dev`, with
new migrations where needed, ownership/concurrency coverage and updated API docs.
Every operation needs explicit validation, nullability, authorization, error and
retry/concurrency semantics. Keep the direct JSON/Bearer API independent of the
local testing UI.

Autosave, soft deletion/Undo, PDF upload/extraction, reset-all-data and inferred
relationships are not approved by this handoff. General protection, project
cascade deletion, local PDFs and reviewed transcript-to-explicit-save flows remain
in force.
