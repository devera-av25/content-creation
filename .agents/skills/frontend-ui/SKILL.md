---
name: frontend-ui
description: Plan, review, or implement user-facing frontend UI with attention to usability, accessibility, responsiveness, performance, and existing design-system conventions. Use for screens, components, forms, navigation, interaction states, visual polish, and frontend UX bugs. Do not use for backend-only changes or to introduce a new design system without explicit approval.
---

# Frontend UI

First inspect the existing design system, component library, routing, styling conventions, visual references, and nearby tests before proposing or making UI changes.

Design and implementation principles:

1. Reuse existing tokens, components, patterns, icons, and layout primitives before creating new ones.
2. Preserve semantic HTML, keyboard navigation, focus visibility, screen-reader labels, color contrast, and reduced-motion behavior.
3. Design all necessary states: loading, empty, success, validation error, server error, disabled, hover, focus, active, and narrow-screen layouts where applicable.
4. Keep the visual hierarchy clear: primary action, secondary action, supporting information, and destructive actions must be distinct.
5. Avoid decorative complexity that harms readability, performance, or interaction clarity.
6. Prefer responsive layouts that work at narrow and wide widths rather than device-specific hacks.
7. Avoid changing global styling, shared tokens, or public component APIs unless the user explicitly approves that wider scope.
8. Validate against the project's existing visual and interaction testing approach. When no such approach exists, identify the highest-value manual checks.

When planning, include component locations, state handling, accessibility considerations, and verification. When implementing, keep the patch focused and report the tested viewport and interaction coverage.
