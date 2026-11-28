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

### Capture an idea

Write a note or record a thought while it is fresh. Voice is transcribed into
editable text, so users can review it before saving. Projects keep different
areas of knowledge organized, and favorites make important notes easy to revisit.

### Make it easier to revisit

Notes are saved while processing runs in the background. FIKRAH suggests titles
and clearer wording, leaving users in control of whether to accept a rewrite.
Extracted concepts help connect related notes within the same project.

### Find and explore

Search by meaning when the exact words are hard to remember. Follow connections
between related notes, or ask the project chat to summarize and explain saved
knowledge. Answers include references to relevant notes, and the assistant
indicates when the available content cannot support an answer.

## Built around your knowledge

FIKRAH keeps retrieval and conversations within the selected project. A study
workspace can hold revision plans and explanations, while a separate project
collects ideas for something new. Each becomes a collection users can build on
over time, rather than a list of notes they have to remember to search manually.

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

## Documentation

- [Architecture](docs/architecture/layered-modular-architecture.md)
- [Development configuration](docs/features/local-environment-configuration/overview.md)
- [Product and user journeys](docs/mobile/product-and-user-journeys.md)
- [API reference](docs/mobile/api-reference.md)
- [Mobile integration](docs/mobile/flutter-integration.md)
