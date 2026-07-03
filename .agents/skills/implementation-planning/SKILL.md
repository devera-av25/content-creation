---
name: implementation-planning
description: Create a concise, evidence-based implementation plan without editing files. Use for features, bug fixes, refactors, migrations, integrations, or any request that may change a codebase. Do not use for direct factual questions or when the user has already explicitly authorized implementation and only needs execution.
---

# Implementation Planning

Work in read-only mode.

1. Restate the intended outcome in one or two sentences.
2. Inspect only the files, symbols, configuration, and tests needed to understand the change.
3. Separate findings into:
   - Confirmed facts from the repository.
   - Assumptions or open questions.
4. Identify the smallest set of affected files, APIs, schemas, user flows, and tests.
5. Produce an ordered implementation plan. Each step must name a file or area, the intended change, and its purpose.
6. Include compatibility, data, security, performance, and rollout risks only when relevant.
7. Specify concrete verification commands and manual checks, but do not run commands that modify files, data, dependencies, or external systems.
8. End with an approval boundary: state exactly which proposed changes require explicit authorization.

Keep the plan proportional. Do not invent architecture details, APIs, or files that are not supported by evidence. Propose code or a diff only when it helps clarify the plan; label it as a proposal and do not apply it.
