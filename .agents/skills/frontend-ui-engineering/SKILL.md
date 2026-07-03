---
name: frontend-ui-engineering
description: Build and modify production-quality frontend interfaces with reusable components, responsive layouts, accessible interactions, complete UI states, and maintainable implementation patterns. Use for implementation of approved UI designs or functional frontend improvements.
---

# Frontend UI Engineering

Use this skill to implement or modify user-facing interfaces as production software. The result must be functional, maintainable, responsive, accessible, and consistent with the repository.

## Scope

Use this skill for:

- building pages, routes, components, form flows, dashboards, navigation, modals, menus, tables, and other user-facing UI
- implementing an approved visual direction or design specification
- fixing responsive layout, interaction, accessibility, state, and component-architecture problems
- integrating frontend UI with existing data flows and application logic
- improving consistency across related components or screens

Do not use this skill as the only visual-direction process for a major redesign. For meaningful new design direction, first use exactly one of `$frontend-design` or `$design-taste-frontend`.

## Operating Rules

- This skill supplements repository guidance and does not override `AGENTS.md`, Plan Mode, approval requirements, or scope boundaries.
- In Plan Mode, inspect the existing codebase and propose changes; do not edit files, install packages, or run modification-capable commands.
- Preserve existing framework conventions, component APIs, styling architecture, and design tokens unless the approved plan explicitly changes them.
- Do not add, remove, or upgrade packages without explicit approval.
- Do not replace stable components or rewrite unrelated code simply to make a local implementation easier.
- Prefer existing primitives and utilities over introducing parallel systems.

## Implementation Discovery

Before implementation, determine:

1. the current frontend framework and routing model
2. component, styling, token, and asset conventions
3. existing UI primitives, icons, typography, and accessibility helpers
4. the data source, loading behavior, error behavior, and mutation flow
5. expected desktop, tablet, and mobile behavior
6. relevant existing tests and browser-based verification tooling
7. the smallest set of files necessary to complete the approved scope

Distinguish confirmed facts from inferred behavior and unknown requirements.

## Production UI Standards

### Component Architecture

- Break UI into components around clear responsibilities and stable interfaces.
- Avoid both extremes: a single oversized component and excessive abstraction for one-off markup.
- Keep state ownership understandable and close to the behavior it controls.
- Prefer data-driven rendering for repeated UI patterns.
- Avoid duplicating business rules, validation, and formatting logic across components.
- Preserve predictable prop contracts and avoid speculative public APIs.

### Semantic Structure and Accessibility

- Use semantic HTML before adding ARIA.
- Ensure interactive elements use correct native controls whenever possible.
- Provide labels, accessible names, and descriptions for controls and inputs.
- Maintain logical keyboard order and full keyboard operability.
- Provide visible focus states that meet the visual system.
- Ensure appropriate contrast and do not communicate meaning through color alone.
- Support screen-reader-relevant status messages for async states when needed.
- Respect reduced-motion preferences for non-essential motion.

### Responsive Behavior

- Design for the content and task at each width, not only the desktop screenshot.
- Prevent unintended overflow, clipped controls, broken wrapping, and inaccessible horizontal scrolling.
- Recompose navigation, action groups, grids, tables, and dense information for smaller screens when needed.
- Test important breakpoints and content extremes, including long labels, empty lists, error messages, and compact viewports.
- Use responsive primitives and repository conventions rather than hard-coded one-device layouts.

### Complete UI States

For every meaningful surface, implement the states that apply:

- initial or loading
- populated or success
- empty or zero-data
- error or unavailable
- disabled or permission-limited
- pending, saving, or submitting
- hover, focus-visible, active, selected, and expanded
- overflow, truncation, or long-content behavior

Do not mark a UI task complete when only the happy path is present.

### Visual Consistency

- Follow the approved visual direction and existing design system.
- Use existing tokens for color, spacing, typography, radius, elevation, motion, and breakpoints where available.
- Avoid one-off values unless an approved design requirement genuinely needs them.
- Keep icons, illustrations, media, and empty states visually consistent with the product.
- Avoid styles that look correct only in one screenshot but fail across states or viewports.

## Verification

After implementation approval and within authorized scope:

1. run targeted type checks, linting, tests, and build commands where relevant
2. inspect the changed surface at relevant viewport sizes
3. verify keyboard behavior and visible focus states for interactive UI
4. test loading, empty, error, and long-content states where applicable
5. use `$playwright-interactive` when a local application and browser tooling are available
6. report exact checks run and exact observed results

Never state that UI work is production-ready without verifying the relevant behavior and rendered result.
