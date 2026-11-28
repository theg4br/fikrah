# FIKRAH

**An applied LLM backend for turning personal notes into connected, retrievable knowledge.**

FIKRAH lets users capture text or review a voice transcript, organize notes into
projects, discover shared concepts, search by meaning, and ask questions grounded
in their own content. Flutter is the primary client; this repository owns the
backend, LLM workflows, persistence, workers, and Azure deployment.

The engineering focus is the complete path from model output to a reliable
application: validated generation, authorized retrieval, recoverable background
work, citation checks, and explicit client state.

## What the backend delivers

| Capability | Application behavior |
| --- | --- |
| Note understanding | Generate a missing title, propose a rewrite in the original language, and extract up to eight concepts. Saved content changes only through a user action. |
| Semantic search | Retrieve completed notes within the selected project using Gemini embeddings and Qdrant, then validate candidates against PostgreSQL. |
| Grounded chat | Answer from retrieved notes with source references, retain conversation history, and support incremental responses over SSE. |
| Knowledge graph | Connect notes through normalized shared concepts; return nodes and edges for the client to visualize. |
| Voice capture | Transcribe uploaded recordings through Gemini SMART mode and return editable text. Saving it as a note is a separate action. |
| Workspace and identity | Private projects, protected General project, note favorites, display names, email/password login, Google ID-token exchange, and email OTP activation/recovery. |

## System architecture

A **layered modular monolith** with independent API and worker processes:

```mermaid
flowchart LR
    Mobile[Flutter client] -->|HTTPS · JSON / SSE| API[FastAPI]
    API --> Services[Application services]
    Services --> PG[(PostgreSQL)]
    Services --> Retrieval[RAG retrieval]
    Retrieval --> Vectors[(Qdrant)]
    Retrieval -->|Validate ownership and revision| PG
    Services --> Models[LLM use cases and provider ports]
    Models --> Providers[Gemini / DeepSeek / OpenRouter]
    Services -->|Notify committed work| Redis[(Redis)]
    PG -->|Durable jobs and outboxes| Workers[Celery workers + Beat]
    Redis --> Workers
    Workers --> Models
    Workers --> PG
    Workers --> Vectors
```

PostgreSQL owns application state and recovery records. Qdrant is a derived
retrieval index. Redis carries tasks and request-budget counters. The
[architecture guide](docs/architecture/layered-modular-architecture.md) defines
module boundaries, transaction ownership, and the two processing paths.

```text
app/                  Layered application and LLM implementation
migrations/           Database schema history
static/emails/        Account email templates
infra/                Azure Bicep, production Compose and release tools
scripts/              API exploration and performance summaries
tests/                Backend, provider and concurrency coverage
docs/                 Architecture, integration and feature references
```

## Applied AI engineering

### Structured generation and provider boundaries

Prompts and serialization live in `app/llm/prompts.py`; model workflows live in
`app/llm/use_cases.py`. Provider adapters handle transport and structured output.
Pydantic contracts validate note analysis and chat results before application
services consume them.

| Capability | Provider selection |
| --- | --- |
| Text analysis and chat | DeepSeek, Gemini, or OpenRouter through `LLMProviderFactory` |
| Document/query embeddings | Gemini with separate retrieval task types; default dimension: 768 |
| Recorded-audio transcription | Gemini through the asynchronous audio port |

Deployment configuration selects providers and model identifiers. Changing the
text provider keeps the embedding space unchanged. Changing the embedding model
or dimensions requires a deliberate index migration/reindexing plan.

### Processing and retrieval

1. **Save:** commit the note and its processing job together. A stable
   `Idempotency-Key` makes an uncertain create request retryable.
2. **Understand:** a worker claims the job, runs structured analysis, and embeds
   the saved text. Revision, generation, and attempt checks fence stale results.
3. **Index and connect:** write the note vector and refresh concept relationships
   before completing the current result. Clients poll the saved processing state.
4. **Retrieve and answer:** embed the question, retrieve project-scoped candidates,
   validate current PostgreSQL records, generate a grounded answer, and recheck
   its cited notes before committing the conversation exchange.

The current retrieval unit is one whole note with one vector. Grounding uses
note-level references; semantic relevance and factual entailment remain model
quality concerns. This implementation does not include a reranker or a published
retrieval/answer-quality benchmark.

### Reliability, scope, and cost controls

- Note text and conversation history are treated as untrusted data in prompts.
- Short greetings and assistant identity replies use local handling; substantive
  questions remain constrained to project evidence.
- Citation IDs and current source revisions are checked by backend code. Streamed
  text is provisional until the final persisted `complete` event.
- Dedicated worker queues separate note generation, dispatch, email, and vector
  cleanup. PostgreSQL records support recovery after broker or worker failure.
- Request budgets, bounded SDK execution, deadlines, and worker retry limits
  constrain resource use. Timing events distinguish queue wait, generation,
  retrieval, persistence, and first answer delta.

See [provider workflows](docs/features/note-processing/llm-provider-factory.md)
and [performance telemetry](docs/features/performance-observability/request-and-stage-timing.md).

## Run locally

Prerequisites: Docker Engine with Compose. Python **3.12** matches CI and the
runtime image when using host-side tooling.

```bash
# Preserve an existing local configuration.
test -e .env || cp .env.example .env
```

Before starting, edit the local `.env`:

- Replace `FIKRAH_JWT_SECRET` with a private random value of at least 32 characters.
- Set `LLM_TEXT_PROVIDER`, its model identifier and provider key. Set
  `GEMINI_API_KEY` for embeddings/transcription, including when another provider
  generates text. Use models available to your provider account.
- For the bundled Mailpit service, use `SMTP_HOST=mailpit` and `SMTP_PORT=1025`.
  Configure a real SMTP provider separately when external delivery is needed.
- Set `GOOGLE_CLIENT_ID` when enabling Google token exchange.

```bash
docker compose up -d --build
docker compose ps
```

Compose runs migrations before the API and workers. Open
[Swagger](http://127.0.0.1:8000/docs) and
[Mailpit](http://127.0.0.1:8025/). Mailpit captures local email.
`GET /health` checks process liveness; `GET /ready` checks PostgreSQL, Redis,
and Qdrant. Neither confirms model or SMTP availability.

For the full environment inventory, see
[configuration](docs/features/local-environment-configuration/overview.md).

## Azure deployment and delivery

The committed deployment targets an **Azure Ubuntu VM in Austria East** with
Docker Compose. Caddy terminates HTTPS and forwards SSE without buffering.
PostgreSQL, Redis, and Qdrant use persistent volumes and private container
networking. Bicep defines the VM/network resources under `infra/`.

GitHub Actions installs hashed dependencies, lints, builds the image, runs the
suite with PostgreSQL/Redis, and checks migrations, startup, and Celery task
registration. **Only a successful push to `main`, including a PR merge, deploys.**
The tested image is packaged with checksums and installed through Azure Run
Command using GitHub OIDC; runtime credentials remain on the VM.

This is a single-VM deployment with no automated backups or high-availability
guarantee. Releases pause writers during migration. Hosting in Azure does not
move LLM inference to Azure: requests use the configured external providers.

[Deployment design](docs/features/azure-vm-deployment/deployment-design.md) ·
[Operations](docs/features/azure-vm-deployment/operations-runbook.md) ·
[CI/CD](docs/features/continuous-delivery/main-only-deployment.md)

## Development and validation

Reuse an existing `.venv`, or create one with Python 3.12 if absent. Install the
hashed development lock:

```bash
test -d .venv || python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python -m ruff check app tests scripts infra
.venv/bin/python -m pytest -q
```

PostgreSQL and Redis integration cases need isolated test-service URLs; the
PostgreSQL database name must end in `_test`. CI supplies these and rejects skips
in required suites. Provider substitutes make tests reproducible; they do not
establish real-provider latency or answer quality. See
[CI and dependency locks](docs/features/reproducible-backend-checks/dependency-locks-and-ci.md).

Explore a local API one operation at a time:

```bash
.venv/bin/python scripts/test_api_endpoints.py --base-url http://127.0.0.1:8000
```

## Integration reference

- [Mobile integration guide](docs/mobile/integration-guide.md): responsibilities and reading order.
- [API reference](docs/mobile/api-reference.md) and [models/errors](docs/mobile/data-models-and-errors.md): authoritative client contracts.
- [Flutter integration](docs/mobile/flutter-integration.md): token rotation, OTP, polling, uploads, and SSE recovery.
- [Acceptance checklist](docs/mobile/integration-acceptance.md): client/backend validation scenarios.

Categories and extended onboarding remain unfinished; PDF ingestion, note-version
history, and paginated collection APIs are not implemented. Google platform setup
and real native sign-in acceptance require separate verification. Client work
must follow the documented available operations.
