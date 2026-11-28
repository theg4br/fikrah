# Layered modular architecture

FIKRAH is a modular monolith organized by technical layer, deployed as an HTTP
API and separate Celery processes. Business workflows stay in the backend;
Flutter owns presentation, device recording, graph layout, and platform sign-in.

This document defines implementation boundaries. The [README](../../README.md)
provides the product overview and local setup; the
[API reference](../mobile/api-reference.md) defines the public contract.

## Module responsibilities

| Location | Owns |
| --- | --- |
| `app/main.py` | Application construction, lifespan, middleware and router registration. |
| `app/api/` | HTTP parsing, authentication dependencies, status/error mappings, request limits and SSE framing. Service instances are exposed through `api/deps.py`. |
| `app/schemas/` | Pydantic HTTP request/response models and validation; nullable and omitted fields retain their API meanings. |
| `app/services/` | Use-case orchestration, account/project authorization, state transitions, application errors and service ports. |
| `app/contracts/` | Internal commands, result values and immutable processing snapshots, without HTTP or adapter dependencies. |
| `app/llm/` | Capability protocols, model-output contracts, prompts, generation workflows, provider selection and transport adapters. |
| `app/rag/` | Query embedding, vector candidate retrieval and current PostgreSQL record validation. |
| `app/repositories/` | SQL queries, persistence operations, explicit locking and shared ownership-query construction. |
| `app/models/` | SQLAlchemy tables, relationships, indexes and ownership constraints. `app.models` loads the model catalog for Alembic. |
| `app/db/` | Declarative base, API/worker session factories, advisory locks and SQL timing. |
| `app/workers/` | Celery app, routing, Beat schedule and task entry points. |
| `app/infrastructure/` | API/worker composition roots, bounded execution, SMTP, Google verification, Redis, Qdrant and worker persistence adapters. |
| `app/core/` | Typed settings, security primitives, shared knowledge/input policies, deadlines and telemetry interfaces. |
| `static/emails/`, `migrations/` | Branded email templates and versioned Alembic schema history. |
| `infra/`, `.github/workflows/` | Azure resources, runtime packaging/installation and CI/CD. |

### Three kinds of contract

- **HTTP schemas** in `app/schemas/` describe client input/output.
- **Application contracts** in `app/contracts/` carry internal workflow data.
- **LLM contracts** in `app/llm/contracts.py` validate generated structures and
  describe model context. Pydantic validation here is independent of HTTP.

Keep each contract at the boundary it serves. Do not duplicate a simple scalar
in another wrapper or reuse a public request model as a provider response schema.

## Dependencies and construction

```text
HTTP router -> application service -> repository -> SQLAlchemy models/database
                         |
                         +-> RAG retriever -> embedding port + vector-search callable
                         |               -> repository candidate validation
                         +-> LLM use case -> generation port

Celery task -> worker composition root -> processing service
                                      -> persistence and vector-store ports
```

`infrastructure/container.py` wires API services to external adapters;
`infrastructure/worker_container.py` constructs the note-processing workflow.
`llm/factory.py` is the provider composition point. Imports of concrete provider
classes belong there and in adapter modules, not in application workflows.

Services, retrieval and shared policies must not import HTTP entry points,
worker entry points or concrete infrastructure. Routers use `api/deps.py` rather
than constructing clients. Provider transports do not import prompts/use cases.
The existing [architecture boundary tests](../../tests/test_architecture_boundaries.py)
protect these rules.

This is a layer-first implementation: application services use SQLAlchemy
sessions and feature repositories directly. It does not claim complete ORM
independence or introduce an interface for every database method.

## Persistence and consistency

### HTTP transactions

Application services own API commits and rollbacks. Repositories execute queries
and flush when required; they do not commit. Ownership filters use the authenticated
account ID and selected project. Composite project/user foreign keys additionally
protect note/conversation writes; they do not authorize reads.

Search and chat release read transactions before external embedding/generation
work, then revalidate state in a new transaction. This limits connection and lock
occupancy while remote providers run.

### Worker transactions

Worker persistence adapters under `infrastructure/persistence/` deliberately own
short `session.begin()` scopes for claiming, completion, failure and outbox work.
Preserve those boundaries when moving code. API service transaction rules do not
implicitly apply to these adapters.

Note completion currently holds the project/note locks across the Qdrant upsert,
then saves analysis and refreshes relationships. This fences concurrent deletion
and stale writes, but a slow vector operation can extend the transaction. PostgreSQL
and Qdrant do not participate in one distributed transaction; a separate vector
upsert outbox/reconciliation design remains future work.

## Note processing path

1. The API saves the note and a durable processing job in the same transaction.
   Creation uses a per-account idempotency key; a best-effort notification wakes
   the dispatcher, while Beat provides recovery.
2. The dispatcher leases pending work in PostgreSQL and publishes job IDs to
   Redis. Redis is the broker, not the recovery source of truth.
3. A note worker claims an attempt and snapshots content, revision and processing
   generation. Provider calls run outside the claim transaction.
4. `llm/use_cases.py` composes the analysis prompt and validates `NoteAnalysis`.
   The embedding provider receives the saved content with document retrieval type.
5. Completion checks the current attempt, revision and generation before indexing
   and saving. A supplied title is preserved; the generated rewrite stays a
   proposal until accepted. Stale work cannot replace newer results.
6. The client polls `queued`, `processing`, `completed` or `failed`. Deletion
   removes application records and schedules durable vector cleanup.

Concept normalization and strongest-match selection live in `core/knowledge.py`.
Relationships use normalized concept overlap within one account/project, with at
most ten outgoing selections per processing run. Reads combine inbound/outbound
links and deduplicate undirected pairs. This is separate from vector similarity;
node degree is not capped at ten. Flutter owns graph positioning and clustering.

## Retrieval and chat path

1. Authorize the requested project/conversation.
2. Embed the query with Gemini's query retrieval type and search Qdrant with
   account/project filters. One whole note corresponds to one indexed vector.
3. `rag/retriever.py` reads PostgreSQL and rejects missing, foreign, incomplete or
   revision-mismatched candidates. Raw content and current favorite state come
   from PostgreSQL, not vector payloads.
4. `services/chat_context.py` prepares recent history and overview continuation.
   The current context window is twelve recent messages and at most eight
   retrieved notes; overview batches select at most three unseen retrieved notes.
   This is not full-project pagination or an exhaustive summary guarantee.
5. The model receives separate system instructions and serialized untrusted user
   data. Backend code validates cited IDs and rechecks current source revisions
   before saving the user/assistant pair atomically. Conversation changes during
   generation produce a conflict rather than overwrite another exchange.
6. HTTP streaming frames provisional `delta`, final `complete` and `error` events.
   The decoder gates deltas on a valid in-context citation header; final PostgreSQL
   validation can still replace a preview. A client reloads history after an
   uncertain send.

Local social replies use `supported: null` with no citations. Grounded generation
uses true/false support; no-current-evidence responses remain scoped refusals.
Citation checks establish identity, ownership and freshness. They do not prove
that every generated claim is entailed by its sources. Quality evaluation and
prompt-injection testing remain distinct from HTTP and persistence correctness.

## Provider and resource ownership

Prompts live only in `llm/prompts.py`; model-agnostic generation workflows live in
`llm/use_cases.py`. DeepSeek and OpenRouter have separate provider adapters with
shared compatible transport. Gemini implements text, embedding and audio ports.
Text selection never comes from client input.

Factories return owned clients. `llm/lifecycle.py` closes synchronous clients in
the same execution scope as their operation; transcription owns an asynchronous
audio client. Bounded executors retain capacity while cancelled calls are still
running. A coroutine timeout cannot forcibly terminate a Python SDK thread.

Celery owns classified note retries; provider SDK calls use one attempt. The API
has bounded search/text/Google execution and explicit deadlines. These controls
limit resources without promising a particular response latency.

Typed settings retain existing environment aliases/defaults and reuse immutable
snapshots while environment values are unchanged. Secrets are read in backend
processes; provider credentials never enter mobile request/response contracts.

## Azure runtime

The same application image runs the API, note worker, dispatcher, email worker,
vector-cleanup worker and one Beat scheduler. The standalone Azure Compose file
also runs PostgreSQL, Redis, Qdrant and Caddy. Caddy provides HTTPS and forwards
SSE; application/datastore ports are not exposed publicly.

See the [deployment design](../features/azure-vm-deployment/deployment-design.md)
for VM/network topology and the
[release workflow](../features/continuous-delivery/main-only-deployment.md) for
main-only delivery. The root Compose file is the development stack. Runtime
secrets and state are separate from the credential-free release bundle.

## Adding or changing a feature

1. Define client behavior, validation and errors in the API documentation before
   changing an existing public contract.
2. Add HTTP schemas/routes, then the service workflow and its application contracts
   where needed. Keep authorization and transaction ownership explicit.
3. Put SQL in the relevant repository; use a new migration for schema changes.
4. Inject external behavior through existing ports/composition roots. Put new
   prompt tasks in the LLM workflow layer and transport in provider adapters.
5. Cover ownership, concurrency, failure/retry and boundary behavior. Keep Celery
   registered names stable; historical `app.worker.tasks.*` names are intentional.
6. Update the feature reference. Keep the README an entry point rather than a
   second API specification or operations manual.
