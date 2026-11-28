# FIKRAH

**Your thoughts, connected.**

FIKRAH is a personal knowledge mobile app that turns notes and voice into
connected knowledge. It brings quick thoughts, study notes, and ongoing ideas
into a private workspace where users can organize them, find what matters, and
discover how they relate.

This repository contains the backend and LLM capabilities supporting the mobile
application.

## Core capabilities

- **Knowledge capture:** save written notes or review a voice transcript before
  adding it to a personal workspace.
- **Note understanding:** suggest titles and clearer wording while preserving
  the user's original meaning and control over saved content.
- **Semantic search:** find relevant information beyond exact keyword matches.
- **Grounded conversations:** explore project knowledge through conversational
  answers with source references and progressive responses.
- **Connected ideas:** discover relationships between notes and expose graph data
  for visualization.
- **Personal organization:** manage projects, favorite notes, and private accounts.

## How FIKRAH works

**Capture → Understand → Organize → Connect → Retrieve → Discover**

Users save a written note or review a voice transcript before saving it.
Background processing enriches the note without blocking capture. Projects
separate areas of knowledge, while search, connections, and chat provide
different ways to revisit and build on saved ideas.

## LLM and retrieval pipeline

### Note understanding

LLM workflows produce structured outputs for title suggestions, refinement
proposals, and concept extraction. Outputs are schema-validated before use, and
proposed rewrites require explicit acceptance. Revision and generation checks
prevent stale processing results from overwriting newer content.

### Semantic retrieval and grounded chat

Note embeddings support vector similarity search. Retrieval filters candidates
by account and project, then validates ownership, processing state, and content
revision against the application database before building context.

Retrieval-augmented generation (RAG) combines relevant notes with conversation
history to answer project questions. The backend validates source references
and supports streamed answers over Server-Sent Events (SSE), with a final
persisted response as the authoritative result.

### Connections and integration boundaries

Shared normalized concepts create relationships between notes; graph edges
represent concept overlap. Prompt
composition, output contracts, and provider adapters are separate, allowing
model integrations to change without embedding business rules in SDK calls.

## Architecture

The backend follows a **layered modular architecture** with separate
responsibilities for request handling, application workflows, knowledge
processing, persistence, and external integrations.

```mermaid
flowchart LR
    Client[Mobile Application] --> API[Backend API]
    API --> Application[Application Layer]
    Application --> Knowledge[Knowledge Processing]
    Application --> Data[(Application Data)]
    Application --> Background[Background Workflows]
    Background --> Knowledge
    Knowledge --> Retrieval[Semantic Retrieval]
    Knowledge --> Generation[LLM Workflows]
    Retrieval --> Index[(Knowledge Index)]
```

The mobile application owns presentation and device interaction. The backend
owns authorization, persistence, retrieval, and LLM orchestration.

## Containers and Azure deployment

The backend runs on **Microsoft Azure** as Docker containers orchestrated with
Docker Compose. API requests, background workers, and scheduled dispatch run
as separate services. Workers isolate note processing, email delivery, and
vector maintenance so these workloads do not share a single execution queue.

The deployment uses persistent storage for application and vector data,
private networking for supporting services, and an HTTPS reverse proxy for
public traffic. The application image runs as a non-root user; runtime
credentials are supplied separately from the image.

## CI/CD

**GitHub Actions** validates changes before release:

- Install locked dependencies, lint the code, and build the runtime image.
- Run the test suite with database and queue integrations.
- Check migrations, API startup, and background task registration.
- Deploy the tested image to Azure only after checks pass on a push to `main`,
  including a pull request merge.

Pull requests and `dev` run CI without deploying. The delivery pipeline verifies
release artifacts and checks application readiness after installation.

## Documentation

- [Architecture](docs/architecture/layered-modular-architecture.md)
- [Development configuration](docs/features/local-environment-configuration/overview.md)
- [Product and user journeys](docs/mobile/product-and-user-journeys.md)
- [API reference](docs/mobile/api-reference.md)
- [Mobile integration](docs/mobile/flutter-integration.md)
