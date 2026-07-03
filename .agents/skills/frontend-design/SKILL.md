---
name: frontend-design
description: Establish a deliberate, product-specific visual direction for new user-facing interfaces or substantial redesigns. Use when a task needs a distinctive, premium, non-generic UI concept before implementation. Do not use for isolated CSS fixes.
---

# Frontend Design

Use this skill to define the visual direction before substantial user-interface work. This skill is about intentional product design, not merely decorating existing components.

## Scope

Use this skill when the request involves one or more of the following:

- a new application surface, page, route, dashboard, or onboarding flow
- a substantial redesign of an existing interface
- a request for a premium, distinctive, modern, editorial, playful, restrained, or otherwise intentional visual identity
- uncertainty about hierarchy, layout composition, type scale, color roles, density, navigation, or interaction tone
- a need to avoid generic, template-like, or repetitive AI-generated UI

Do not use this skill for a tiny visual regression, isolated spacing fix, or purely mechanical component change unless the task also requires a new visual direction.

## Operating Rules

- This skill supplements repository guidance; it does not override Plan Mode, approval boundaries, accessibility requirements, implementation constraints, or verification requirements in `AGENTS.md`.
- In Plan Mode, inspect and propose. Do not edit files or install packages.
- Preserve the repository's established brand, design tokens, component conventions, and technical constraints unless the approved scope explicitly changes them.
- Choose one coherent visual direction. Do not combine unrelated aesthetics without a product reason.
- Do not use a design trend merely because it is popular. Every visual choice should support the product, audience, task, and information hierarchy.

## Discovery Before Direction

Before proposing a visual direction, identify:

1. **Product purpose** — what the user is trying to accomplish.
2. **Primary audience** — who uses the surface and in what context.
3. **Priority action** — the most important user action or decision.
4. **Information hierarchy** — what must be noticed first, second, and later.
5. **Existing visual system** — typography, colors, components, tokens, spacing, and patterns already present.
6. **Constraints** — framework, responsive requirements, available assets, accessibility needs, and technical limitations.

When the repository does not establish a visual system, state that as an inferred or unknown finding rather than inventing an unsupported brand history.

## Design Direction Deliverable

For a meaningful new UI or redesign, provide a concise direction that includes:

- a one-sentence design thesis
- the intended emotional and functional qualities
- layout composition and content hierarchy
- typography strategy, including relative hierarchy and density
- color roles, contrast strategy, and emphasis behavior
- spacing rhythm, alignment logic, and component density
- surface, border, elevation, and imagery/illustration approach where relevant
- interaction and motion principles, including reduced-motion considerations
- responsive behavior and mobile prioritization
- a short list of visual anti-patterns to avoid for this specific surface

Keep this tied to the actual product. Avoid vague labels such as “clean and modern” unless they are translated into concrete layout and styling decisions.

## Design Quality Standards

Aim for visual clarity and deliberate craftsmanship:

- Use hierarchy, alignment, grouping, and whitespace to make the main action obvious.
- Make typography do real structural work; do not rely on oversized headings or color alone.
- Use color as a system of roles, not a collection of decorative accents.
- Make component density fit the task: calm and breathable for reflection, compact for operational scanning, expressive for storytelling.
- Use empty space intentionally rather than filling every area with cards, gradients, tags, or icons.
- Prefer a small number of strong visual ideas over many weak decorative effects.
- Design responsive composition rather than only shrinking desktop layouts.
- Keep interaction affordances obvious and accessible.

Avoid, unless explicitly justified by the product:

- generic “SaaS dashboard” card grids
- excessive glassmorphism, gradients, shadows, blur, or rounded containers
- unrelated font pairings or too many type styles
- low-contrast text and controls
- decorative icon use with no interaction or semantic value
- large hero sections that delay the primary task
- visual novelty that makes scanning, navigation, or completion harder

## Handoff to Implementation

When the task proceeds to implementation:

- Hand off the approved direction to `$frontend-ui-engineering`.
- Identify the components, tokens, assets, states, and responsive rules that should be implemented.
- Treat visual direction as a constraint for implementation, not a loose inspiration.
- Use `$playwright-interactive` after implementation approval when the local application can be run and browser-based verification is available.
