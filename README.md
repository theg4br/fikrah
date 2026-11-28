# FIKRAH

**An Applied AI backend for connected personal knowledge.**

FIKRAH helps people turn scattered thoughts into knowledge they can organize,
connect, and revisit. Users capture notes, explore relationships between ideas,
search by meaning, and ask questions grounded in their own content.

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

## Applied AI approach

FIKRAH combines retrieval-augmented generation with structured LLM workflows.
The focus is integrating model capabilities into a coherent application with
clear data ownership, predictable state, and recoverable failures.

### Context and grounding

Retrieval is scoped to the user's selected project. Candidate information is
checked against current application data before it becomes answer context.
Source references connect generated answers to the user's knowledge.

### Controlled generation

Model outputs are validated before they enter application workflows. Rewrite
suggestions remain separate from saved content until the user accepts them.
Prompt definitions, business rules, and model integrations have distinct
responsibilities.

### Reliable processing

Background processing separates note saving from enrichment. The system tracks
processing state, protects newer content from stale work, and supports recovery
when a dependency fails. Resource controls and operational measurements support
ongoing reliability and performance work.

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

## Azure

FIKRAH is hosted on **Microsoft Azure** using a containerized deployment and an
automated delivery workflow. Cloud deployment supports the same backend and
knowledge-processing capabilities consumed by the mobile application.

## Engineering and documentation

The project includes automated coverage for application behavior, account
isolation, background processing, and integration boundaries. Maintainable
modules, explicit contracts, and observable workflows guide development.

- [Architecture](docs/architecture/layered-modular-architecture.md)
- [Development configuration](docs/features/local-environment-configuration/overview.md)
- [Product and user journeys](docs/mobile/product-and-user-journeys.md)
- [API reference](docs/mobile/api-reference.md)
- [Mobile integration](docs/mobile/flutter-integration.md)
