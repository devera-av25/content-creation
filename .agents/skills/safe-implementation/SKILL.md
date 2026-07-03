---
name: safe-implementation
description: Implement an explicitly approved code-change plan with the smallest safe patch. Use only after the user clearly authorizes editing, implementing, applying changes, or proceeding with a defined scope. Do not use for planning, exploration, or ambiguous approval.
---

# Safe Implementation

Before editing:

1. Confirm the user has explicitly authorized the current plan.
2. Re-read the specific files and relevant local instructions.
3. Confirm that the requested scope does not include unapproved dependency, database, infrastructure, Git-history, deployment, or external-service changes.

While editing:

1. Make the smallest change that fulfills the approved outcome.
2. Preserve existing behavior outside the requested scope.
3. Avoid cleanup, formatting churn, renames, refactors, and dependency changes unless explicitly approved.
4. Keep errors, validation, types, logging, accessibility, and tests consistent with nearby code.
5. Stop and report the issue if the approved plan is unsafe, incomplete, or contradicted by the repository.

After editing:

1. Run targeted verification allowed by the approved scope.
2. Report files changed, what changed, and why.
3. List exact commands run and their observed results.
4. State tests or checks not run.
5. Never claim a result passed unless it was actually observed.
