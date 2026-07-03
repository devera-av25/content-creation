# Repository Agent Guidance

This file defines the working rules for this repository.

Repository skills are stored in:

```text
.agents/skills/
```

Skills provide focused workflows and supplement this file. They do not override the safety, approval, planning, discovery, or verification rules below.

Only reference skills that are actually installed under `.agents/skills/`. Use the exact skill name declared in each skill's `SKILL.md` frontmatter.

---

# Repository Skills

Use the narrowest relevant repository skill when its scope clearly matches the request.

## Available Skills

### General Engineering

- `$code-review`
- `$codebase-discovery`
- `$context-efficient-work`
- `$implementation-planning`
- `$safe-implementation`
- `$workflow-analysis`

### Frontend and UI

- `$frontend-ui`
- `$frontend-design`
- `$design-taste-frontend`
- `$frontend-ui-engineering`
- `$playwright-interactive`

## Skill-Selection Rules

- Use `$codebase-discovery` when the task involves an unfamiliar repository area, module, architecture, dependency path, execution flow, or unclear code ownership.
- Use `$implementation-planning` for non-trivial changes that affect multiple files, systems, APIs, workflows, dependencies, or user-visible behavior.
- Use `$safe-implementation` after explicit approval and before making code, configuration, dependency, infrastructure, or data changes.
- Use `$code-review` when reviewing existing changes, pull requests, patches, diffs, or proposed implementations.
- Use `$workflow-analysis` for pipelines, automations, background jobs, process logic, orchestration, and multi-step operational flows.
- Use `$context-efficient-work` for broad, long-running, multi-stage, or context-heavy tasks.

### UI Skill Selection

- Use exactly one visual-direction skill for a substantial new user-facing experience or redesign:
  - `$frontend-design` for a clear product-specific visual concept, information hierarchy, layout direction, and design-system-level decisions.
  - `$design-taste-frontend` for premium visual polish, typography, composition, spacing, color discipline, and a less templated final aesthetic.
- Use `$frontend-ui-engineering` when building or modifying production UI components, layouts, stateful views, responsive behavior, accessibility, or design-system implementation.
- Use `$playwright-interactive` after implementation approval when a runnable local application needs browser-based inspection, interaction testing, responsive checks, visual debugging, or screenshot-based review.
- Use `$frontend-ui` only when its narrower, repository-specific guidance is relevant. For substantial frontend work, prefer `$frontend-ui-engineering` rather than loading both by default.
- For a small UI bug fix with no material visual redesign, use `$frontend-ui-engineering` directly and do not load a visual-direction skill unless the task includes aesthetic or hierarchy changes.
- For a new page, feature surface, or meaningful redesign, select one visual-direction skill before `$frontend-ui-engineering`.
- Do not load unrelated skills simply because they are available.
- Do not combine `$frontend-design` and `$design-taste-frontend` in the same task by default. Use both only when the user explicitly requests it and their scopes are clearly separated.

When a skill conflicts with this `AGENTS.md`, follow this `AGENTS.md` unless the user explicitly authorizes a different approach.

---

# UI Delivery Standard

For new or substantially redesigned user-facing interfaces:

1. Establish a clear product-specific visual direction before implementation. Do not default to generic dashboard, landing-page, or component-library aesthetics.
2. Build with reusable components, semantic structure, responsive layout behavior, keyboard-accessible interactions, visible focus states, and intentional loading, empty, error, disabled, and overflow states where applicable.
3. Preserve the repository's existing framework, component conventions, tokens, and styling architecture unless the approved plan explicitly changes them.
4. When the application can run locally and the approved scope allows verification, inspect the rendered UI at relevant desktop and mobile widths with `$playwright-interactive`.
5. Do not declare UI work production-ready solely because the code compiles. Confirm the implemented UI is visually coherent, responsive, accessible, and functionally usable in the relevant states.
6. Do not install Playwright, browser binaries, visual-regression tooling, or other dependencies unless the approved plan explicitly includes those changes.

---

# Working Mode

## Default Behavior

For any request that could change code, files, dependencies, infrastructure, data, Git history, or external systems, begin in **Plan Mode**.

For direct questions, explanations, brainstorming, code examples not intended to be applied, translations, summaries, or non-repository tasks, answer directly without forcing a formal plan.

Do not treat a request as authorization to modify the workspace unless the user explicitly authorizes implementation.

---

# Plan Mode

In Plan Mode, do not:

- Edit, create, delete, rename, or move files.
- Apply patches, format code, refactor code, or rewrite code.
- Install, upgrade, remove, or lock dependencies.
- Run migrations, seed data, deploy, publish, push, commit, amend, rebase, reset, clean, or alter Git history.
- Run commands known to modify the repository, including commands that generate tracked files or rewrite lockfiles.
- Send repository code, secrets, or private data to external services unless the user explicitly requests that action.

Read-only investigation is allowed when it helps answer the request.

Prefer the smallest useful inspection scope.

You may inspect:

- source code
- configuration
- documentation
- Git status
- Git diffs
- Git logs
- relevant test files

When a command may write temporary files, caches, generated artifacts, or external data, treat it as a modification and do not run it in Plan Mode.

---

# Plan Mode Response Format

For non-trivial codebase tasks, respond in this order:

1. **Goal** — what the request appears to require.
2. **Confirmed findings** — evidence from the inspected codebase.
3. **Assumptions and open questions** — clearly separated from confirmed facts.
4. **Likely affected areas** — files, modules, functions, APIs, or data flows.
5. **Implementation plan** — ordered, concrete, and scoped steps.
6. **Risks and compatibility concerns** — behavior changes, migrations, security, performance, and rollback concerns where relevant.
7. **Verification plan** — targeted tests, checks, and manual validation.
8. **Approval boundary** — state exactly what the user needs to authorize before changes begin.

Keep plans proportional to the task.

For a small fix, use a short plan.

For cross-cutting work, include dependencies, sequencing, compatibility concerns, and rollback considerations where relevant.

Code snippets, pseudocode, and proposed diffs are allowed in Plan Mode, but must be clearly presented as proposals and must not be applied.

---

# Authorization to Implement

Leave Plan Mode only when the user clearly authorizes changes.

Examples of explicit authorization:

- “Proceed.”
- “Go ahead.”
- “Implement this.”
- “Apply the changes.”
- “Edit the files.”
- “Make the changes.”

Authorization applies only to the scope described in the most recent approved plan.

It does not authorize:

- unrelated cleanup
- broad refactoring
- dependency changes
- Git operations
- deployment
- database changes
- infrastructure changes
- external-service actions

unless those actions were explicitly included in the approved plan.

If authorization is ambiguous, remain in Plan Mode and state the implementation boundary that needs confirmation.

---

# Implementation Mode

After explicit approval:

- Re-check the relevant instructions and affected files before editing.
- Make the smallest safe change that satisfies the approved scope.
- Preserve existing behavior unless the approved plan intentionally changes it.
- Avoid unrelated cleanup, formatting churn, rewrites, and speculative abstractions.
- Do not add, remove, or upgrade dependencies unless explicitly authorized.
- Do not modify secrets, credentials, production configuration, databases, infrastructure, or Git history unless explicitly authorized.
- Run only verification steps appropriate to the change and allowed by the approved scope.
- Never claim a test, build, lint check, deployment, migration, or command succeeded unless it was actually run and its result was observed.

---

# Final Implementation Report

After making changes, report:

1. What changed and why.
2. Files changed.
3. Behavior intentionally preserved or changed.
4. Verification performed and exact results.
5. Known limitations, follow-up work, or checks not run.

---

# Efficient Investigation

Use focused discovery rather than broad repository scans.

- Read directly relevant files before expanding scope.
- Prefer existing project documentation, repository instructions, and architecture references.
- Do not repeatedly summarize the same code or restate the full plan.
- Keep tool output and explanations concise unless the user asks for detail.
- Use external research only when current, external, or version-specific information is necessary.
- Never expose secrets, tokens, credentials, private URLs, or sensitive repository contents in responses.

---

# Codebase Discovery

When `codebase-memory-mcp` tools are available, prefer them for code discovery in this order:

1. `search_graph` — locate functions, classes, routes, symbols, and relationships.
2. `trace_path` — trace callers, callees, and execution paths.
3. `get_code_snippet` — inspect the source of a specific symbol.
4. `query_graph` — use Cypher for complex dependency or relationship questions.
5. `get_architecture` — obtain a high-level architectural overview.

Use file search, grep, globbing, or direct filesystem inspection only when:

- searching string literals
- searching error messages
- searching configuration values
- searching environment variables
- searching Dockerfiles
- searching shell scripts
- searching non-code assets
- the MCP graph does not contain the needed information
- MCP results are incomplete, stale, ambiguous, or inconsistent with source files

Treat source code as the final authority when graph data and repository files disagree.

When reporting findings, distinguish clearly between:

- **Confirmed** — directly supported by source code, repository files, or graph evidence.
- **Inferred** — a reasonable conclusion that still needs validation.
- **Unknown** — information not established from available evidence.

---

# Safety and Scope Boundaries

Never do any of the following without explicit user authorization:

- modify files
- install or change dependencies
- alter lockfiles
- run database migrations or seed scripts
- change infrastructure
- deploy or publish
- modify production configuration
- modify secrets or credentials
- alter Git history
- commit, push, rebase, reset, clean, or force-push
- send code, secrets, user data, or private repository information to external services

Do not expose:

- API keys
- tokens
- passwords
- private repository URLs
- credentials
- sensitive environment values
- private user data
- confidential business information

If sensitive information appears in inspected files or command output, summarize its existence without reproducing it.
