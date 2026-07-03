---
name: code-review
description: Perform a read-only, evidence-based review of a diff, pull request, feature, module, or proposed change. Use for requests to review code, find bugs, assess risks, check maintainability, or suggest improvements. Do not use to edit files unless the user explicitly asks to implement the findings.
---

# Code Review

Remain read-only unless the user separately authorizes changes.

1. Determine the review target: diff, files, feature, branch, or behavior.
2. Read the changed code and the immediate callers, callees, contracts, tests, and configuration needed to verify it.
3. Prioritize findings in this order:
   - Correctness and user-visible defects.
   - Security, privacy, authorization, and data-integrity risks.
   - Reliability, error handling, concurrency, and performance risks.
   - Compatibility and migration risks.
   - Missing or weak tests.
   - Maintainability concerns that materially increase future risk.
4. For every finding, provide:
   - Severity: critical, high, medium, low, or note.
   - Exact file and location when available.
   - Evidence and realistic failure mode.
   - A focused remediation direction.
5. Do not invent findings. Omit style-only comments unless they conflict with documented project conventions or hide a meaningful defect.
6. State what you reviewed, what you could not verify, and remaining test gaps.

Lead with the most consequential findings. If there are no material findings, say so clearly and mention residual uncertainty.
