---
name: context-efficient-work
description: Triage large, ambiguous, or unfamiliar repository tasks with disciplined discovery and minimal context use. Use when a request could require broad codebase exploration, when many files may be involved, or when the user asks to optimize agent context or token use. Do not use for small, well-scoped tasks with known files.
---

# Context-Efficient Work

Minimize unnecessary discovery while preserving correctness.

1. Start with the user goal, acceptance criteria, and known file or symbol references.
2. Form a small set of explicit hypotheses about likely entry points and data flow.
3. Use targeted discovery:
   - Prefer project architecture docs, repository instructions, and symbol-aware tools.
   - Inspect direct entry points, interfaces, callers, callees, and tests before adjacent code.
   - Search broadly only when the focused path is insufficient.
4. Keep a short working set: relevant files, confirmed facts, unresolved questions, and discarded hypotheses.
5. Stop exploring when the proposed change and verification path are supported by evidence.
6. Avoid re-reading large files, repeating summaries, loading duplicate references, or scanning generated/vendor directories without a specific reason.
7. When uncertainty remains, state it directly and choose the smallest investigation needed to resolve it.
8. Produce compact outputs: decisions, evidence, affected areas, next steps, and test plan.

Do not trade away security, compatibility, or test coverage merely to reduce context use.
