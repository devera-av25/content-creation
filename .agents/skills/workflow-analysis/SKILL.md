---
name: workflow-analysis
description: Analyze or design an end-to-end workflow across users, UI, APIs, services, data stores, queues, and external systems. Use for process mapping, integration planning, incident analysis, operational handoffs, and identifying bottlenecks or failure paths. Do not use for a narrow single-function code change.
---

# Workflow Analysis

Use a system-level, evidence-based view.

1. Define the trigger, actor, expected outcome, and completion condition.
2. Map the happy path in sequence:
   - User or upstream system action.
   - UI, API, service, background job, or event boundary.
   - Data reads and writes.
   - External dependencies.
   - User-visible or downstream result.
3. Map important alternate and failure paths:
   - Validation failures.
   - Authorization boundaries.
   - Retries, timeouts, idempotency, and duplicate events.
   - Partial failures and compensation.
   - Observability: logs, metrics, traces, alerts, and audit history.
4. Mark each point as confirmed, inferred, or unknown.
5. Identify bottlenecks, ownership gaps, unsafe handoffs, manual steps, and unnecessary round trips.
6. Recommend improvements in priority order with expected impact, trade-offs, dependencies, and measurable success criteria.
7. Provide validation scenarios that cover the happy path, edge cases, and failure recovery.

Use text diagrams when they improve clarity. Do not propose implementation work as completed.
