# Relay architecture

One Python process owns a shared TMS client, the conversation policy, two background loops and a SQLite database. This fits one pilot instance, keeps retries visible and avoids introducing an external AI processor for customer data.

```mermaid
flowchart TD
    Feed[Paginated TMS feed] --> Start[Deduplicate NDR]
    Eval[Evaluation API] --> Start
    Start --> State[(SQLite cases)]
    Link[Customer web chat] --> Policy[Conversation policy]
    Eval --> Policy
    Ops[Ops console] --> Policy
    State --> Policy
    Clock[Reminder loop] --> State
    Policy --> Intent[Local intent retrieval]
    Intent --> Question[Clarifying question]
    Question --> State
    Policy --> Consent[Validate and confirm]
    Consent --> Journal[Persist pending write]
    Journal --> Client[Rate-limited TMS client]
    Client --> TMS[TMS sandbox]
    TMS --> State
    State --> Ops
    State --> Link
```

## Data model

SQLite table `cases(id PRIMARY KEY, scope, status, doc)` stores one snapshot per NDR. The ID is a digest of the tenant fingerprint, NDR ID and workspace. The JSON document contains the shipment reference, language, city, reason, timestamps, ordered events, collected fields, proposed action, last accepted outcome and optional outbox. No tenant API keys are serialized. Keys for eval tenants live in server memory and must be provided again after restart.

Each event contains an actor, text and timestamp. The customer view removes internal events and shows only the last four shipment characters. Customer links carry an HMAC capability in the URL fragment. The browser passes it as a bearer token to the chat endpoint. A restart invalidates old links. Public demo and showcase are for fictional data only. Private desk access requires OPS_TOKEN. Evaluation tenants are separate from the public queue.

## Decision flow

1. Poll all open pages, following next_page, then wait two minutes. A start call for an existing NDR reuses its case.
2. Apply opt-out before takeover and terminal-state checks. Block commercial promises and abuse. Normalize language, extract structured day, slot or address fields and apply brand constraints.
3. For unfamiliar language, retrieve the nearest example by character-trigram cosine similarity. Require similarity at least 0.48 and a 0.12 margin. This heuristic may suggest a question only. Unknown input redirects to delivery. Examples are handwritten and run locally.
4. Recheck the IST date on confirmation. Validate PIN format and check TMS serviceability before offering an address update. The sandbox has no documented city matching endpoint.
5. Save the proposed request and stable key before network I/O. Retry timeouts, server errors and 429 responses, reusing the identical request. Enforce 30 calls per rolling minute per key. Mark success only on a successful response. Repeated confirmations after completion have no effect.
6. The per-case lock serializes messages, reminders and takeover. A reminder cannot race past a recorded STOP. A failed write stays in review for verification and retry. A failed opt-out remains locally suppressed. Operators use constrained reply templates.

## Failure boundaries

The sandbox deduplicates an Idempotency-Key. The client cannot guarantee exactly-once effects on an arbitrary upstream service. A lost response can leave the local journal ahead of the local timeline. Verify upstream state and retry the same saved request. Do not manufacture a replacement booking. A bad read requires investigation before reopening a case.

SQLite WAL, in-process locks and rate windows assume one process. Free ephemeral hosting can lose local history on restart, and sleeping instances delay polling and reminders. A durable rollout needs persistent storage, encrypted PII with short retention, identity-based desk access, a shared limiter, a recoverable job queue and a reconciliation worker. Channel delivery and final delivery scans must be instrumented before measuring business lift.
