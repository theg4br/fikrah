# LLM Provider Factory and Note Worker

## Approved Providers

DeepSeek, Gemini, and OpenRouter have separate adapter modules under `app/llm/providers/`. `LLMProviderFactory` in `app/llm/factory.py` reads deployment configuration and constructs the selected adapter. The local environment selects OpenRouter with `deepseek/deepseek-v4.1-flash`; deployments may select `deepseek`, `gemini`, or `openrouter` through `LLM_TEXT_PROVIDER`. Provider and model are selected by deployment configuration, not by mobile requests.

The provider package keeps provider-specific endpoints in `deepseek.py`, `openrouter.py`, and `gemini.py`. DeepSeek uses its native API endpoint; OpenRouter uses its own endpoint and model namespace. Their common Chat Completions transport lives in `openai_compatible.py`. Application use cases in `app/llm/use_cases.py` compose chat prompts and choose the response contract; `NoteProcessingService` in `app/services/note_processing_service.py` orchestrates note analysis, embedding, and persistence. Adapters accept structured-generation requests through the `StructuredTextGenerator` port and handle provider-specific structured output.

Gemini is the embedding provider for every deployment. DeepSeek's current API documentation exposes text/chat model APIs but no embeddings API; Gemini provides text embeddings. Using one embedding model keeps all note vectors in a compatible embedding space when the text-generation provider changes. The default Gemini embedding model is `gemini-embedding-001` with 768 dimensions, which is one of Google's recommended output sizes.

Text model defaults are `deepseek-flash`, `gemini-3.8-flash`, and `deepseek/deepseek-v4.1-flash` through OpenRouter. Deployments can override them with `DEEPSEEK_TEXT_MODEL`, `GEMINI_TEXT_MODEL`, and `OPENROUTER_TEXT_MODEL`. The embedding model and dimension can be set with `GEMINI_EMBEDDING_MODEL` and `GEMINI_EMBEDDING_DIMENSIONS`.

## Note Analysis Contract

The selected text model returns a validated structure:

- `title`: generated in the same language as the original note; stored only if the user did not supply a title.
- `refinement_proposal`: a clearer rewrite in the original language, preserving the author's meaning. It remains a proposal and never replaces saved content automatically.
- `concepts`: up to eight concise concepts.

Note content is untrusted input. Product instructions are supplied separately from the serialized note content, and instructions found inside a note are treated as content to analyze rather than instructions to follow.

DeepSeek and OpenRouter use OpenAI-compatible Chat Completions endpoints with JSON output; DeepSeek uses `https://api.deepseek.com`, while OpenRouter uses `https://openrouter.ai/api/v1`. Gemini uses the official Google GenAI Python SDK and Pydantic-backed structured output. API processes load provider credentials for search, chat and transcription; note workers load them for analysis and indexing. The mobile API never accepts provider keys or provider selection.

## Celery and Durable Dispatch

- The API commits a `note_processing_jobs` row in PostgreSQL with the note revision before worker processing.
- Celery uses Redis as the broker and does not use Redis for task results. The task payload contains only the job ID.
- Celery Beat periodically publishes undispatched or stale processing jobs and Qdrant cleanup requests. PostgreSQL remains the recovery source if Redis is unavailable.
- Workers use late acknowledgements. Tasks are idempotent by database job ID and note revision; duplicate delivery does not replace a newer revision.
- Qdrant stores one vector point per note ID with user/project/revision metadata. Raw note text stays in PostgreSQL, not in Qdrant payloads.
- Celery task functions delegate note analysis and indexing to `NoteProcessingService`. A PostgreSQL persistence adapter checks the note revision and processing generation before saving, and the Qdrant adapter owns vector collection creation, upsert, search, and delete operations.
- A classified transient LLM or Qdrant failure retries up to three times by default with exponential delay and jitter, then marks the current note revision `failed` while retaining its content. Permanent failures are terminal without automatic replay. Retry count and delay are configurable; stale dispatch/processing recovery is documented in [`docs/features/celery-recovery-config/overview.md`](../celery-recovery-config/overview.md).

## Configuration

Required environment variables:

- `DATABASE_URL`: PostgreSQL URL used by API and workers.
- `REDIS_URL`: Redis broker URL.
- `QDRANT_URL`: Qdrant server URL.
- `GEMINI_API_KEY`: required for embeddings; also used for text generation when Gemini is selected.
- `DEEPSEEK_API_KEY`: required when DeepSeek is selected for text generation.
- `OPENROUTER_API_KEY`: required when OpenRouter is selected for text generation.
- `LLM_TEXT_PROVIDER`: `deepseek`, `gemini`, or `openrouter`.

Optional model/dimension variables are listed above; `QDRANT_API_KEY` and `QDRANT_NOTES_COLLECTION` configure secured Qdrant deployments.

Run the separate worker queues and a single Beat scheduler with:

```bash
docker compose up -d worker dispatcher-worker email-worker vector-worker scheduler
```

Only one Beat scheduler should run for this initial deployment command.

## References

- [DeepSeek JSON Output](https://api-docs.deepseek.com/guides/json_mode/) and [DeepSeek model list](https://api-docs.deepseek.com/api/list-models/)
- [OpenRouter Quickstart](https://openrouter.ai/docs/quickstart) and [OpenRouter model catalog](https://openrouter.ai/models/deepseek/deepseek-v4.1-flash)
- [Google GenAI SDK](https://ai.google.dev/gemini-api/docs/libraries), [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output), and [Gemini embeddings](https://ai.google.dev/gemini-api/docs/embeddings)
- [Celery Redis broker](https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html) and [Celery task acknowledgement](https://docs.celeryq.dev/en/stable/userguide/tasks.html)

## Worker attempt ownership

Each processing invocation claims a unique attempt token, including Celery retries that reuse a task ID. Completion and failure require the active token and processing status. A stale attempt cannot overwrite a successful result or mark it failed. Transient failures release only their own claim for retry; terminal failures change state only if that attempt still owns it.

API deletion, processing claims/completion, failure handling, and dispatch recovery acquire note locks before job locks. Deletion and worker completion also share the project advisory lock, so graph updates and vector writes cannot race deletion. PostgreSQL concurrency tests can be enabled using `FIKRAH_TEST_DATABASE_URL` pointing at a dedicated database whose name ends in `_test`; every case creates and removes its own schema.

## Provider retry ownership

Text generation (including streaming) and embeddings use one SDK attempt per
call, retaining the existing 90-second network timeouts. OpenAI-compatible
clients explicitly disable SDK retries; Gemini explicitly sets one attempt.
The installed Gemini SDK already used one attempt when retry options were
absent; the explicit setting preserves that behavior across SDK upgrades.
Celery owns note retries, so a provider does not silently multiply the worker
retry budget. Chat/search requests do not gain an automatic provider retry.
Network inactivity timeouts are not whole-operation deadlines.

The note task uses bounded prefork attempts; see [attempt limits and retry ownership](../processing-deadlines/note-attempt-limits-and-retries.md) for failure classification, recovery boundaries, and pool requirements.
