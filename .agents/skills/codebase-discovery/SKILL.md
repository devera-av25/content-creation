---
name: codebase-discovery
description: Navigate a repository efficiently using codebase-memory-mcp when it is available, then verify findings in source files. Use for locating symbols, tracing call paths, understanding architecture, or mapping dependencies. Do not use when the request only needs a literal text search, non-code file inspection, or a direct known-file edit.
---

# Codebase Discovery

Use codebase-memory-mcp when available.

1. Start with `get_architecture` only when a high-level orientation is needed.
2. Use `search_graph` to find relevant functions, classes, routes, models, and relationships.
3. Use `trace_path` to identify inbound callers, outbound callees, and likely execution paths.
4. Use `get_code_snippet` for the exact symbols that determine behavior.
5. Use `query_graph` only for relationships too complex for targeted searches.
6. Use direct file inspection or text search for:
   - String literals, error messages, feature flags, environment values, and configuration.
   - Dockerfiles, shell scripts, CI definitions, documentation, assets, and other non-code files.
   - Missing, stale, ambiguous, or incomplete graph results.
7. Treat source files as the final authority when graph information differs from repository contents.
8. Report findings as confirmed, inferred, or unknown, with concise evidence.

Do not use graph discovery as a reason to scan the whole repository when a known file and symbol answer the question.
