---
name: playwright-interactive
description: Verify running web applications through interactive browser inspection, responsive checks, screenshots, and functional UI validation. Use after implementation approval when a local app and browser automation are available.
---

# Playwright Interactive

Use this skill to validate a running web application through browser-based inspection. Code review alone cannot confirm layout quality, responsive behavior, interaction behavior, or user-visible state transitions.

## Scope

Use this skill when you need to:

- inspect a locally running application after frontend changes
- verify responsive behavior across relevant viewport widths
- exercise navigation, forms, controls, menus, dialogs, keyboard interactions, and error states
- collect screenshots or browser evidence for visual review
- reproduce and diagnose a browser-visible UI defect
- confirm that an approved UI implementation behaves as intended

Do not use this skill to install Playwright, browser binaries, test frameworks, or other dependencies unless that change is explicitly authorized.

## Operating Rules

- This skill supplements repository guidance and does not override `AGENTS.md`, Plan Mode, approval boundaries, privacy rules, or safety constraints.
- In Plan Mode, identify the existing browser test setup and propose verification steps. Do not start commands that can modify the repository, generate artifacts, or write caches.
- In Implementation Mode, use existing application scripts and existing browser tooling whenever available.
- Do not send private repository content, credentials, user data, or secrets to external services.
- Do not use production credentials, real user data, destructive actions, or irreversible workflows unless the user explicitly authorizes them.
- Do not claim a visual or functional check passed unless it was actually observed in the browser or reported by an executed test.

## Preflight Checks

Before browser verification, confirm:

1. the intended route or page to inspect
2. the local command used to run the application
3. the expected local URL and available environment configuration
4. whether Playwright or another browser-test setup already exists
5. whether the test uses mock, development, staging, or production-connected data
6. which user-visible states and viewport widths matter for the approved scope

If the app cannot be run or browser tooling is unavailable, report that limitation and identify the smallest next step needed to enable verification. Do not install dependencies without approval.

## Verification Workflow

### 1. Start from the task outcome

Translate the approved scope into observable browser checks:

- route rendering and navigation
- primary task completion
- visible hierarchy and action clarity
- interaction feedback
- form validation and submission behavior
- loading, empty, error, and disabled states
- responsive layout behavior
- keyboard navigation and visible focus behavior
- rendering under long or edge-case content

### 2. Check relevant viewports

Use widths appropriate to the product, typically including:

- a compact mobile viewport
- a tablet or medium-width viewport when the product supports it
- a desktop viewport
- any breakpoints directly affected by the implementation

Do not use a fixed viewport checklist blindly. Select widths that stress the actual layout.

### 3. Inspect interactions

Where applicable, test:

- buttons, links, menus, tabs, dialogs, drawers, tooltips, and navigation
- keyboard access, focus movement, Escape behavior, and focus restoration
- forms, validation messages, disabled states, and submit feedback
- loading transitions, empty states, errors, retries, and long content
- scrolling, sticky regions, overflow, and viewport changes

### 4. Capture evidence

When useful and allowed by the approved scope:

- take screenshots of the relevant states and widths
- preserve concise notes about observed behavior
- isolate defects with reproducible steps
- compare the output with the approved visual direction or specified acceptance criteria

Avoid producing unnecessary screenshots or artifacts.

### 5. Report accurately

Include:

- pages and states checked
- viewport widths or device categories checked
- actions performed
- observed results
- defects found, with concise reproduction steps
- checks not run and why
- any limitations caused by unavailable tools, runtime issues, or missing data

## UI Quality Gate

Do not treat UI work as complete merely because a route loads. For applicable tasks, verify that:

- the main action is obvious and usable
- interactive elements work with keyboard and pointer input
- focus styles are visible
- the layout remains usable on relevant widths
- text does not become clipped, unreadable, or accidentally hidden
- empty, loading, error, and disabled states behave intentionally
- the implementation matches the approved visual and functional direction
