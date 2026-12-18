# Note Management API

## Status

The user approved the initial project-scoped note routes and processing states. The implementation adds text-note persistence, ownership checks, idempotent create requests, processing intents, deletion cleanup, Celery processing, and provider adapters.

## Confirmed Behavior

- Mobile sends text only to note endpoints. Audio may first be converted through the separate [transcription endpoint](../voice-transcription/recorded-audio-transcription.md); PDF handling stays local. The Backend stores only the note text.
- Notes belong to one user and one project. A user cannot read, edit, move, or delete another user's note.
- Notes are created in the selected project; General remains the default project managed by the authentication flow.
- The Backend generates note IDs. A missing title remains `null` while processing is pending; mobile can display `Processing…` without storing it as a real title.
- Each create request includes an `Idempotency-Key`. Repeating the same key and body returns the created note; using that key with another body returns `409`. If the original note has since been deleted, replay returns `410` rather than recreating it.
- Every saved edit increments the note revision, sets state to `queued`, and stores a processing intent. Old revision results must not overwrite newer edits.
- Every processing request has a monotonically increasing generation so an older LLM attempt cannot replace a newer retry or refinement regeneration for the same note revision.
- Processing states are `queued`, `processing`, `completed`, and `failed`. Mobile polls `GET /v1/notes/{note_id}`. Polling interval/backoff remains mobile integration guidance.
- User-requested retry preserves the note and adds a processing intent for the current revision.
- [Favorites](note-favorites.md) are explicit private metadata, returned in note/search responses with server-side project filtering; they do not trigger processing or change note revisions/timestamps.
- Editing note content immediately clears a proposal made for the previous content. Editing only the title keeps the proposal while starting a new processing generation.
- Deleting a note or project deletes relational note connections and queued processing rows and writes a durable Qdrant cleanup request in the same database transaction. The actual vector deletion is asynchronous.
- HTTP request models stay in `app/schemas/notes.py`; routes map them to framework-independent commands in `app/contracts/notes.py` before calling `NoteService`. The service returns immutable results from `app/contracts/note_results.py`, which routes map to public response schemas. The application service does not depend on Pydantic request or response schemas.

## API Contract

All routes require `Authorization: Bearer <access_token>`.

| Endpoint | Purpose and timing | Request | Response |
| --- | --- | --- | --- |
| `POST /v1/projects/{project_id}/notes` | Save captured text and begin processing. | `{ "content": "...", "title": "optional" }` plus `Idempotency-Key` header. | `201` with note ID, project, title, text, revision, processing state, and timestamps. |
| `GET /v1/projects/{project_id}/notes` | Load notes when opening, refreshing, or paginating a project. | Project ID in path; optional `is_favorite`, `limit` (`1..100`), and `offset` (`>= 0`, default `0`). Omit `limit` to return all notes. | `200` with `NoteView[]` ordered by most recently updated, plus `X-Has-More: true\|false` header. |
| `GET /v1/notes/{note_id}` | Load a note and poll processing state. | Note ID in path. | Current note fields, concepts, optional refinement proposal, revision, processing generation, and state. |
| `PATCH /v1/notes/{note_id}` | Save content/title edits and reprocess. | At least one of `content` or `title`. Sending `title: null` clears it so LLM can generate a title. | Updated note at a new revision and `queued` state. |
| `DELETE /v1/notes/{note_id}` | Delete a note and its links. | Note ID in path. | `204`; vector cleanup proceeds asynchronously. |
| `POST /v1/notes/{note_id}/processing-retries` | Retry processing after failure or on request. | Note ID in path. | `202` with the current note and `queued` state. |
| `POST /v1/notes/{note_id}/refinement-regenerations` | Request another proposal for unchanged note content. | `{ "expected_processing_generation": 3 }` for the result currently displayed by the client. | `202` with the proposal cleared, incremented processing generation, and `queued` state. |
| `POST /v1/notes/{note_id}/refinement-acceptance` | Permanently replace the note's text with its displayed proposal and reprocess it. | `{ "expected_processing_generation": 3 }`. | `200` with the replaced content, cleared proposal, incremented note revision/generation, and `queued` state. |
| `POST /v1/notes/{note_id}/refinement-rejections` | Reject the displayed proposal while keeping note content unchanged. | `{ "expected_processing_generation": 3 }`. | `200` with the proposal cleared and unchanged content. |

The initial schema limits user-provided titles to 240 characters and requires nonblank note content. Project and note IDs that are unknown or owned by another user return `404`.

## Persistence

The migrations add `notes`, `note_processing_jobs`, `note_connections`, `note_idempotency_keys`, and `vector_cleanup_requests`. Note content and current state are stored in PostgreSQL. Processing intents are committed with note writes before queue publication; the API never puts note content into Redis. Idempotency keys are scoped to the user and currently retained persistently.

The Celery worker uses Redis as its broker, selects DeepSeek, Gemini, or OpenRouter for text analysis through `LLMProviderFactory`, and uses Gemini embeddings for every note. Qdrant stores vectors under note IDs and metadata only; note text stays in PostgreSQL. The factory configuration and worker command are documented in `docs/features/note-processing/llm-provider-factory.md`.

## Verification

Tests cover note create/list/read/update/retry/delete, refinement accept/reject/regenerate actions, duplicate request replay and conflicts, user/project isolation, project deletion cleanup, provider selection, revision/generation-safe worker processing, durable queue dispatch, and Qdrant cleanup.

## Immediate processing dispatch

After committing a new processing intent, `NoteService` calls an injected
notification port. The infrastructure adapter publishes the existing
`app.worker.tasks.dispatch_pending_work` Celery task immediately. It does not
publish note content or run LLM work in the API process. The existing dispatcher
keeps responsibility for claiming durable rows and publishing processing tasks.

The producer runs off the event loop, disables publish retries, bounds broker
connect/socket operations to 0.5 seconds, and bounds the awaited notification to
one second. A notification failure does not undo a saved note or return an error
for an already committed write. The periodic dispatcher remains enabled at its
existing interval to recover missed notifications and stale dispatches. Existing
SQL queries, lock order, transaction boundaries, processing generations, and
worker claim rules remain unchanged.

Creation, content/title updates, explicit reprocessing, refinement regeneration,
and refinement acceptance notify only after commit. Idempotent creation replay,
already-active processing, validation errors, and failed commits do not create
additional notifications. The response snapshots the saved note before notifying
so a fast worker cannot change the initial response while it is being built.

On 2026-11-22, existing live jobs showed dispatch waits of 6.13, 18.36, and 18.97
seconds with a 30-second periodic dispatcher. Three isolated real-provider runs,
including an explicit retry, completed with Beat disabled: dispatch waits were
108.16, 27.29, and 17.11 milliseconds; HTTP save/retry responses took 70.38, 32.16,
and 20.22 milliseconds; total processing took 4.42, 2.76, and 3.05 seconds.
These synthetic short-note measurements are not a production latency guarantee.

The ignored local web tester now polls pending notes, bounds concurrent reads,
stops polling terminal states, rejects results from a previous account/project,
and preserves unsaved edits. It previously required manual refresh and could
display `Queued` after processing had already completed. This UI fix remains
local; the mobile API and its polling contract are unchanged.
