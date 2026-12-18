# FIKRAH: public content handoff

Draft content transferred from the removed local website. This file is for the
separate website developer to review and adapt; it is not a published website or
an approved privacy policy. Website implementation and hosting belong to that
workstream. The backend repository does not serve these pages.

## Application introduction

### Your personal knowledge space

**Your thoughts. In good company.**

Capture a thought. Give it a little structure. Find the connections that turn
scattered notes into knowledge you can come back to.

FIKRAH is a mobile application for your personal notes and projects.

### Capture: a place for the thought

Save text in your General project or organize it in a project of your own.
Review a voice transcript before choosing to save it as a note.

### Connect: ideas find their neighbours

Review LLM rewrite suggestions, discover shared concepts and explore the
relationships between your notes.

### Discover: come back with a question

Search by meaning and chat with your project's knowledge, with source notes when
an answer is supported.

### Account and identity: a simple way to sign in

You can sign in with email and password or with Google. Google Sign-In provides
your account identifier, verified email and available name so FIKRAH can create
or link your account.

FIKRAH requests basic identity information for sign-in. It does not request
access to your Gmail messages, contacts or Google Drive files.

Related content: [Privacy notice](#privacy-notice) and
[Service terms](#service-terms).

Brand lines: **Capture. Connect. Discover.** / **Your thoughts, connected.**

Contact: [xxalaagabr@gmail.com](mailto:xxalaagabr@gmail.com).

## Privacy notice

Draft version date: 27 November 2026.

### What this notice covers

This notice describes how FIKRAH handles information used by its personal
knowledge mobile application and backend services.

### Information we handle

- **Account information:** your email address and display name. For Google-linked
  accounts, we also store Google's stable account identifier. Password accounts
  store a password hash rather than a readable password.
- **Your knowledge:** saved projects, notes, extracted concepts, note
  relationships, conversations, messages and references to source notes. We
  generate and store embeddings of saved text for semantic search.
- **Service records:** authentication sessions, email verification and recovery
  records, request-limit records and operational measurements such as request
  duration and status.

### Google Sign-In

Google provides a signed identity token containing basic account information,
including a stable identifier, verified email address and available name. We use
this information to authenticate you, create or link your FIKRAH account,
display your profile and send account-related emails.

Google Sign-In does not give FIKRAH access to your Gmail messages, contacts or
Google Drive files. Google identity information is not a source of knowledge for
your note suggestions or project chat; personal information you include in your
own notes may be processed as part of those notes.

### How your content is processed

Saved notes can be processed automatically to suggest titles, rewrites, concepts
and relationships. Your questions and relevant project content can be processed
to produce chat answers.

These operations send the required content to configured LLM providers, which
may include Google Gemini, DeepSeek or OpenRouter. Embeddings are generated
through Gemini. If you choose voice transcription, the uploaded recording is
sent to Gemini; transcription returns editable text and does not itself create
a saved note or an audio record in the application database.

Hosting and email delivery providers process information needed to operate the
service and deliver account messages. Providers may process information outside
your country. Their handling of data also depends on their own policies and the
service configuration.

### Access and security

FIKRAH restricts access to private application records by account ownership.
Service operators and infrastructure providers may have operational access
needed to run and support the service. Communication with the deployed API
uses HTTPS.

Keep your password, verification codes and session tokens private. The proposed
public website does not sign you in or store your private notes in browser
cookies. The website developer must review this statement against their final
implementation.

### Retention and deletion

Account information and saved knowledge are retained to provide your workspace.
You can delete notes, projects and conversations using supported application
actions. Deleting a project removes its related notes and conversations.
Associated background cleanup can finish after the initial deletion request.

For account-data access or deletion requests, contact us using the address
below. We may need to verify account ownership before handling a request. This
notice does not promise a fixed provider retention period or immediate erasure
from every provider system.

### Changes to this notice

We may update this notice as the service changes. The date above identifies the
current version.

### Privacy questions and account-data requests

[xxalaagabr@gmail.com](mailto:xxalaagabr@gmail.com).

## Service terms

Draft version date: 27 November 2026.

### The service

FIKRAH is a personal knowledge application for capturing notes, organizing
projects, finding connections, semantic search and conversations grounded in
saved project knowledge.

### Your account and content

Keep your account credentials private and use the service only for content you
are authorized to store and process. Do not attempt to access another person's
workspace, bypass access controls or disrupt the service.

You retain rights you already hold in your content. Providing content to FIKRAH
permits the processing needed to deliver the features you use, as described in
the [privacy notice](#privacy-notice).

### Generated suggestions and answers

LLM-generated titles, rewrites, transcripts, concepts and answers can be
inaccurate or incomplete. Review them before accepting, saving or relying on
them. Project chat is designed to distinguish supported answers from cases where
there is insufficient evidence.

### Saving and deletion

Saving a note and completing its background processing are separate operations.
Processing may fail or require another attempt.

Accepting a rewrite replaces the saved note text. The current service does not
provide note-version history or a general undo function. Deleting a note or
project removes related knowledge records; deleting a project also removes its
related conversations.

### Availability

Features depend on network access, provider availability and request limits.
The service can be interrupted or changed as it develops. Keep separate copies
of information that you cannot afford to lose.

### Questions

For service questions or account-data requests, contact
[xxalaagabr@gmail.com](mailto:xxalaagabr@gmail.com).

## Google configuration handoff

The domain `fekraa.tech` was supplied for Google authentication configuration.
Its Google Search Console ownership verification is complete. Preserve the
existing verification TXT record.

The website developer will provide the final public homepage, privacy notice
and terms URLs. Their paths and hosting are not chosen by this document. The
backend must not advertise removed or unavailable pages as completed branding.

The production mobile API remains at
`https://fikrah-api-23107c84.austriaeast.cloudapp.azure.com`.
Flutter exchanges its Google ID token through `POST /v1/auth/google` and uses
this Web application client ID as its server client ID / backend audience:

```text
109535867594-0gok833v4j10mtedhee5146g8r8dcgtn.apps.googleusercontent.com
```

This client ID is public configuration; no client secret belongs in Flutter.
Google production publishing and a real Android token exchange still need
verification. Domain ownership alone does not establish that those steps have
been completed.
