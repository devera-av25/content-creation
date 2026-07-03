---
name: design-taste-frontend
description: Raise the aesthetic quality and visual craft of frontend interfaces through strong hierarchy, typography, composition, spacing, color discipline, and restrained motion. Use for premium polish, marketing pages, portfolios, visual refreshes, or user-facing experiences that must avoid generic AI-generated design.
---

# Design-Taste Frontend

Use this skill when visual polish, aesthetic coherence, and a high-quality final impression are central to the task. This skill focuses on craftsmanship: refining what the user sees, reads, scans, and feels while using the product.

## Scope

Use this skill for:

- premium marketing pages, landing pages, portfolios, editorial surfaces, and product showcases
- visual refreshes where the information architecture is mostly known but the UI feels bland, generic, inconsistent, or unfinished
- user-facing interfaces that need stronger typography, layout rhythm, visual hierarchy, and perceived quality
- requests that explicitly ask for a beautiful, elegant, refined, premium, expressive, or aesthetically distinctive result

Do not use this skill as a substitute for frontend architecture, accessibility engineering, or browser verification. Pair it with `$frontend-ui-engineering` for implementation and `$playwright-interactive` for rendered validation when appropriate.

## Operating Rules

- This skill supplements repository guidance; it does not override `AGENTS.md`, Plan Mode, approval boundaries, or accessibility and technical constraints.
- In Plan Mode, inspect and propose. Do not edit files or install packages.
- Use this skill as the **single visual-direction skill** for a task. Do not load it together with `$frontend-design` unless the user explicitly requests both and the scopes are clearly separated.
- Preserve an established brand or design system unless the approved work explicitly changes it.
- Good taste is not decoration. Every refinement must improve hierarchy, comprehension, emotional tone, or interaction clarity.

## Taste Review Framework

Evaluate the interface through these lenses:

1. **Visual hierarchy** — can users immediately identify the page purpose, primary action, and supporting information?
2. **Typography** — are type scale, weight, line length, line height, and rhythm doing meaningful work?
3. **Composition** — are alignment, grouping, negative space, and focal points intentional?
4. **Color discipline** — are colors assigned clear roles for background, content, emphasis, states, and contrast?
5. **Surface quality** — are borders, radii, shadows, imagery, texture, and elevation restrained and coherent?
6. **Interaction polish** — do hover, focus, active, disabled, loading, and transition behaviors feel purposeful?
7. **Responsive integrity** — does the experience feel designed at smaller widths rather than compressed?
8. **Brand fit** — does the interface look appropriate for this product, audience, and content?

## Design-Taste Workflow

### 1. Diagnose the current presentation

Identify the specific causes of weak visual quality. Be concrete, for example:

- inconsistent vertical rhythm
- no clear primary focal point
- heading scale that is too flat or too exaggerated
- too many competing accent colors
- card repetition without meaningful grouping
- weak contrast or ambiguous affordances
- decorative effects that do not support the content
- desktop composition that collapses poorly on mobile

Do not merely state that the UI “needs polish.”

### 2. Select a restrained visual strategy

Choose a small, coherent set of changes. Consider:

- a stronger editorial, product-led, utilitarian, playful, quiet-luxury, technical, or expressive direction
- a more intentional grid and spacing system
- improved type hierarchy and text rhythm
- one primary contrast or emphasis strategy
- clearer visual grouping and sequence
- fewer but better surface treatments
- motion that supports orientation and feedback rather than spectacle

State why the strategy fits the product.

### 3. Define non-negotiable polish details

For the target surface, specify:

- hierarchy rules for title, body, metadata, actions, and supporting content
- spacing and alignment rules
- type behavior at desktop and mobile sizes
- color and contrast roles
- component states and feedback behavior
- icon, image, illustration, or texture treatment
- boundaries for rounding, shadows, borders, and animation
- accessibility safeguards, including focus visibility and readable contrast

### 4. Validate the result

After approved implementation, use browser-based inspection when available to verify:

- the primary action is immediately clear
- text remains readable and well-paced
- the design feels coherent at desktop and mobile widths
- sections do not become cramped or visually noisy
- interactions and focus states are visible
- decorative effects do not degrade performance or usability

## Quality Standards

Prefer:

- strong proportion and whitespace over excessive visual ornament
- an intentionally limited palette over numerous competing accent colors
- clear type hierarchy over arbitrary font changes
- responsive recomposition over simple scaling
- consistent component behavior over one-off styling
- visual confidence through restraint

Avoid:

- “AI slop” patterns such as undifferentiated rounded cards, gratuitous gradients, random pills, excessive blur, or decorative charts
- low-contrast gray-on-gray content
- design elements that compete with the primary task
- inconsistent radius, border, or shadow rules
- animation that is distracting, inaccessible, or unrelated to user feedback
- polishing screenshots while ignoring empty, loading, error, disabled, overflow, and keyboard states
