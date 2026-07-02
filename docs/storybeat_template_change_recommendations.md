# Storybeat Plan Generator — Full Change and Improvement Recommendations

## Scope and intent

This document reviews the current **Storybeat Plan Generator** instruction template and recommends targeted changes that improve reliability without changing the required v5.1 production-plan schema.

The recommendations preserve these confirmed creative decisions:

- The final video format is **wide 16:9**. Visual prompts should remain composed for wide 16:9 frames.
- Narration does **not** need to speak continuously for the entire target duration. Natural pauses, visual breathing room, and music or ambience-led moments are valid when they improve pacing.
- Visual changes should remain frequent enough to prevent static pacing, but new beats must earn their place through real visual merit.
- The hand-drawn stick-figure reference image remains a **style-only reference**, never a scene, pose, or environment reference.

The current template is already strong. The priority changes below resolve the main remaining areas of ambiguity: character continuity markers, timing enforcement, story-arc flexibility, framing variety inside a wide format, validation completeness, and wording conflicts.

---

## Executive summary

### Keep as-is

- Separate Analysis Mode and Generate Mode.
- JSON-only Analysis Mode output.
- Downloadable JSON delivery in Generate Mode when file creation is available.
- The v5.1 top-level schema.
- Fixed reference image path and MIME type.
- Wide 16:9 long-form video format by default.
- Meaningful-change-only visual pacing.
- The anti-text, anti-UI, anti-duplicate, anti-crowd, and anti-reference-leakage visual rules.
- The principle that target duration should fit the topic rather than a fixed runtime target.
- The allowance for pauses and visual breathing room rather than nonstop narration.

### Highest-priority changes

1. Make character continuity prompts use natural descriptions instead of raw internal markers by default.
2. Add a technical resolver-side maximum hold rule, because the current timing fields cannot independently guarantee a three-second maximum final beat length.
3. Clarify that the eight-part story arc is a set of narrative functions, not an eight-segment quota.
4. Keep wide 16:9 composition, but permit deliberate medium and close framing when it directly serves the narration.
5. Add missing validation checks for non-empty content, tag quality, raw marker leakage, and runtime/pacing feasibility.
6. Clarify that the required reference-image path is allowed while generated output paths are forbidden.

---

## Priority 1 — Remove raw continuity markers from final image prompts by default

### Issue

The template correctly warns against leaving raw marker tokens such as `M1` and `M2` in final prompts. However, it also repeatedly uses and recommends marker-style names such as `worker_1` in examples and prompt guidance.

The template says these markers should be translated before image generation, but the generation plan schema has only one final `prompt` field per beat. Unless the local Storybeat pipeline has an explicit prompt-normalization stage, marker tokens can reach the image model unchanged.

This creates three risks:

- The image model may treat the marker as pseudo-text or an unexplained label.
- Prompts may look mechanical rather than natural.
- The codebase may need an extra undocumented translation pass to satisfy the template.

### Recommendation

Use repeated natural descriptions for recurring characters by default. Reserve raw internal markers only for exceptional multi-character cases where the pipeline explicitly replaces them before image generation.

### Replace the current continuity guidance with

```text
Preserve recurring-character continuity by repeating the same concise natural description in every relevant beat prompt. Use a stable role phrase such as `the same main character`, then repeat their visible traits, clothing, and carried prop when relevant.

Example:
`The same main character is a simple stick figure with a large round white head, thin black limbs, a cobalt-blue hoodie, dark gray pants, and a small rounded tan backpack.`

Do not leave raw continuity tokens such as `worker_1`, `M1`, `character_2`, or similar internal markers in the final prompt sent to the image model. Use raw markers only if the local pipeline has an explicit, tested prompt-normalization step that removes them before generation.
```

### Update the alignment example

Replace:

```text
A wide nighttime neighborhood with one quiet sleeping home on the left and worker_1 walking under a streetlamp on the right, wearing the same rounded light-blue backpack. No text, no vehicles, no extra workers.
```

With:

```text
A wide 16:9 nighttime neighborhood. One quiet home with dark windows sits on the left. On the right, the same simple stick-figure character walks alone beneath a streetlamp, wearing a rounded light-blue backpack with a front pocket. No text. No vehicles. No extra characters.
```

---

## Priority 2 — Enforce the three-second hold limit in the timing resolver

### Issue

The template repeatedly states that visual beats should generally last about two seconds and should not exceed roughly three seconds. This is the right creative rule. However, the v5.1 schema only provides:

- `minimum_duration_frames`
- `timing_weight`

Those fields establish a floor and a relative allocation weight, not a strict maximum final duration. At 30 fps:

- `18` frames = 0.6 seconds
- `24` frames = 0.8 seconds
- `30` frames = 1.0 second
- `36` frames = 1.2 seconds

If the local resolver allocates remaining time after TTS proportionally, an individual beat can still become much longer than three seconds—especially when narration contains pauses or the total plan duration contains deliberate visual breathing room.

This should **not** be solved by adding unnecessary narration. The user-approved approach is to allow quiet visual moments when they help pacing.

### Recommendation

Keep the current schema unchanged. Add a renderer/resolver rule that caps resolved image duration at 90 frames (three seconds at 30 fps).

### Recommended resolver behavior

```text
After TTS timing is resolved, no visual beat may remain on screen longer than 90 frames.

If an allocated beat exceeds 90 frames:
1. First redistribute duration to adjacent meaningful beats within the same narration segment.
2. If the segment still requires more time, split the long allocation into additional visual slots.
3. Reuse an existing image only for a deliberate short hold if needed, but do not create a new prompt unless it adds a meaningful visual change.
4. Do not force extra narration merely to reduce the hold duration.
```

### Add this to the template under timing guidance

```text
The selected target duration may include natural narration pauses and intentional visual breathing room. Before finalizing a plan, ensure there are enough meaningful visual beats that no resolved beat is expected to remain on screen longer than about three seconds. Do not add narration merely to occupy silent time; add or redistribute visual beats only when they introduce a meaningful change in action, setting, framing, emotion, or information value.
```

### Optional technical validation

Add this pipeline-level check after TTS generation:

```text
Resolved beat duration must be greater than 0 frames and less than or equal to 90 frames.
```

---

## Priority 3 — Make the eight-part story arc functional, not mandatory

### Issue

The current eight-part story arc is excellent for broad explainers. However, it can be interpreted as an eight-section or eight-segment requirement. Narrow or highly visual topics may not naturally need every layer, and forcing them can create filler.

### Recommendation

Keep the story arc, but explicitly state that it is a flexible set of narrative functions rather than a mandatory outline quota.

### Add directly after the eight story-arc items

```text
These are narrative functions, not a mandatory eight-segment outline. Combine, shorten, reorder, or omit functions that do not introduce a distinct new idea, concrete example, consequence, or visual payoff. Never create a separate narration segment merely to satisfy a story-arc label.
```

### Why this improves the output

It preserves a reliable start-to-finish structure while keeping the plan proportional to the topic. A focused topic can use Hook → Orientation → Example → Consequence → Takeaway without inventing a separate second explanation layer or synthesis segment.

---

## Priority 4 — Keep wide 16:9 composition, while allowing purposeful framing variation

### Clarification incorporated

The long-form video is wide 16:9. Therefore, wide 16:9 composition should remain the default standard in visual prompts. The change is not to abandon wide composition; it is to avoid making every image a distant full-body establishing shot.

### Issue

The current requirement to show full figures in frame unless the beat is object-only is helpful for preventing malformed anatomy and awkward cropping. But it can be too restrictive for narration that needs a controlled reaction, hand action, or object detail.

Examples where closer framing can improve storytelling:

- One hand hovering over a blank notebook on a desk.
- A phone glowing beside a bed in a dark bedroom.
- A face realizing something is wrong.
- A coffee cup slipping at the edge of a desk.
- A key object reveal that is difficult to read from a distant full-body shot.

### Replace the relevant framing language with

```text
Every visual beat must be composed for a wide 16:9 frame.

Use a wide composition by default for full-body character actions, movement, and environmental scenes. Use a medium shot, close-up, or object-only close-up only when the narration specifically benefits from it. All close framing must still preserve a clear, balanced 16:9 composition.

When a stick figure appears, prefer showing the full figure in frame for posture-based actions, movement, and environmental scenes. Purposeful medium shots, face close-ups, hand close-ups, or upper-body shots are allowed when they directly support the narration and do not create ambiguous anatomy or awkward cropping.
```

### Improve the prompt-construction bullet

Replace:

```text
composition or framing, usually `wide 16:9`
```

With:

```text
composition or framing, always designed for a wide 16:9 frame; use wide composition by default and closer framing only when it makes the narrated action or object more legible
```

---

## Priority 5 — Add missing non-empty and feasibility validation checks

### Issue

The existing silent validation checklist is comprehensive, but a structurally valid JSON can still be unusable if key strings are empty, tags are incomplete, or the plan has no practical runtime logic.

### Add these items to Generate Mode validation

```text
25. `video.title`, `video.description`, and `video.thumbnail_prompt` are non-empty.
26. `video.tags` contains 5 to 10 lowercase, non-empty, useful tags.
27. `image_generation.system_instruction` is non-empty and includes the required hand-drawn style rules.
28. Every narration segment contains non-empty narration.
29. Every visual beat contains a non-empty prompt.
30. No final beat prompt or thumbnail prompt contains raw continuity markers such as `worker_1`, `M1`, or `character_2` unless an explicit tested prompt-normalization stage removes them before image generation.
31. The selected target duration is achievable through a combination of narration, natural pauses, and meaningful visual pacing without forcing filler narration or excessively long image holds.
32. The planned visual beat density is sufficient for the selected target duration while respecting the resolved three-second maximum hold rule.
```

### Add these items to Analysis Mode validation

```text
11. `recommended_duration_reasoning` explains why the topic benefits from the estimated duration without treating continuous narration as a requirement.
12. The estimated visual-beat count allows for meaningful visual pacing and natural pauses without mechanically inflating image generations.
```

---

## Priority 6 — Clarify allowed reference paths versus forbidden generated paths

### Issue

The template says generated file paths should not appear in the production plan. That is correct. New-format plans may still include curated project reference paths inside `image_generation.reference_images`.

### Recommendation

Make the distinction explicit.

### Replace the broad prohibition with

```text
Do not include generated output, render, audio, image-asset, or manifest file paths in the production plan. Curated project reference paths are permitted only inside `image_generation.reference_images`, with exactly the fixed three mascot references. Legacy `reference_image_path` is not accepted.
```

---

## Priority 7 — Clarify that the schema example duration is illustrative only

### Issue

The required JSON shape shows:

```json
"target_duration_seconds": 240
```

Later rules correctly say there is no default target duration. But models may anchor on the schema example and create 240-second plans too often.

### Recommendation

Add this directly after the schema example:

```text
The `240` value shown in the schema example is illustrative only. Select `target_duration_seconds` from the topic’s natural scope, explanation needs, visual variety, and intended pacing; it is not a default target.
```

---

## Priority 8 — Tighten the visual-prompt rules without reducing useful scene variety

### Current strength

The prompt rules already do a very good job preventing known image failures: duplicate figures, fused limbs, crowded scenes, reference-image environment leakage, text generation, UI artifacts, and compound actions.

### Improvements

#### A. Allow simple depth without complex perspective

Replace:

```text
Do not include ... complex perspective.
```

With:

```text
Avoid intricate multi-point perspective, crowded layouts, and detailed architecture. Simple front-facing, side-view, and shallow three-quarter compositions are allowed when they improve clarity.
```

This still protects the style but allows interiors, sidewalks, bedrooms, parks, classrooms, and simple streets to feel less flat.

#### B. Clarify the use of environmental leakage exclusions

Add:

```text
Use environment-leakage exclusions only when the scene is prone to inheriting the reference-image background. Do not automatically append `No cream background` or `No green grass field` to every prompt, because unnecessary exclusion chains can dilute the focal scene instruction.
```

#### C. Make direct visual alignment even more explicit

Add under narration-to-visual alignment:

```text
A beat prompt must show the exact action, object, result, or contrast named in its narration segment whenever that element is visibly drawable. Do not substitute a generic mood image when a direct literal scene is available.
```

#### D. Preserve visual breathing room without static composition

Add:

```text
A silent or low-narration moment may use a visually strong hold, but it must still respect the resolved maximum beat duration. When the moment needs longer screen time, use a meaningful change in framing, action state, or visible detail rather than holding one unchanged image indefinitely.
```

---

## Priority 9 — Improve narration guidance for natural pauses and varied density

### Issue

The template states that narration should be concise and natural, which is good. To reflect the desired editorial rhythm more clearly, it should explicitly state that silence is a valid storytelling tool.

### Add under Narration Rules

```text
Do not force continuous narration to fill the full target duration. Natural pauses, silent visual holds, and brief moments led by music or ambience are allowed when they improve clarity, emotional pacing, or visual impact. Do not add narration merely to occupy time.

Use narration density intentionally. A visually obvious moment may need only a short line followed by space for the image to register. A complex explanation may need several concise sentences and several aligned visual beats.
```

### Keep this important limitation

Silence is not permission for static images. The timing-resolver cap and meaningful visual changes must still apply.

---

## Priority 10 — Improve thumbnail reliability

### Current strength

The thumbnail rules already require one primary subject and one clear curiosity trigger, which is the correct direction for readable thumbnails.

### Recommended additions

Add the following under Video Metadata Rules:

```text
The thumbnail prompt must be a single frozen, wide 16:9 composition. It must use one dominant focal subject, one clear visible situation, and one readable curiosity trigger. Keep the primary subject large enough to recognize immediately. Do not rely on tiny props, distant background details, text, labels, or multiple competing focal points.
```

Also add this validation item:

```text
The thumbnail prompt depicts a distinct and topic-accurate moment rather than a generic decorative scene.
```

---

## Priority 11 — Tighten source-claim safety without making scripts bland

### Current strength

The template already correctly asks for conservative narration on science, health, finance, legal, historical, and current-event topics.

### Improvement

The phrase “Do not invent causes, history, mechanisms, or examples unless they are clearly generic and safe” is appropriate but could cause overly vague narration even when an explanation is stable and broadly established.

Replace or expand with:

```text
Use broadly established, noncontroversial explanatory claims only when they are central to the topic and can be phrased conservatively. For uncertain, current, health, legal, financial, or contested claims, avoid precise unsupported details and use careful wording such as `can`, `may`, `often`, or `in many cases`.
```

This maintains factual restraint while allowing useful explanatory scripts.

---

## Priority 12 — Reduce repetition in the template without changing meaning

### Issue

The current template repeats the two-second default and three-second maximum in several sections. Repetition can reinforce an important rule, but the volume may cause the model to over-focus on timing mechanics instead of story quality.

### Recommendation

Retain the rule in three authoritative locations only:

1. **Format Defaults** — establishes default pacing.
2. **Visual Beat Rules** — specifies the allowed frame values and weights.
3. **Silent Validation** — confirms the planned and resolved pacing is feasible.

In other sections, replace repeated timing language with a short reference such as:

```text
Follow the visual pacing and resolved-duration rules defined in Visual Beat Rules.
```

This reduces instruction density while preserving the constraint.

---

## Suggested exact patch order

Apply the following changes in this order:

1. **Character continuity patch** — replace raw marker guidance and examples with natural repeated descriptions.
2. **Story-arc flexibility patch** — make clear the eight functions are not a quota.
3. **Wide-format framing patch** — retain wide 16:9 while allowing useful close framing.
4. **Narration-pause patch** — explicitly allow intentional silence and visual breathing room.
5. **Timing-resolver patch** — enforce maximum 90 resolved frames per beat outside the prompt template, in the local timeline resolver.
6. **Validation patch** — add non-empty field checks, tag checks, marker-leak checks, and pacing feasibility checks.
7. **Path clarification patch** — distinguish the allowed reference path from forbidden generated paths.
8. **Prompt safety refinements** — allow simple depth, narrow environment-exclusion use, and reinforce literal visual alignment.
9. **Thumbnail reliability patch** — reinforce one focal subject, wide 16:9 readability, and topic accuracy.
10. **Instruction de-duplication pass** — consolidate repeated pacing statements where possible.

---

## Recommended final rules to preserve verbatim

These statements align especially well with the intended Storybeat pipeline and should remain central to the template:

```text
Do not force continuous narration to fill the full target duration. Natural pauses, silent visual holds, and brief moments led by music or ambience are allowed when they improve clarity, emotional pacing, or visual impact. Do not add narration merely to occupy time.
```

```text
Every visual beat must be composed for a wide 16:9 frame. Use a wide composition by default for full-body character actions, movement, and environmental scenes. Use a medium shot, close-up, or object-only close-up only when the narration specifically benefits from it.
```

```text
A new beat must earn its place by adding a meaningful change in action, setting, framing, emotion, or information value. Do not add image changes mechanically.
```

```text
The selected target duration may include natural narration pauses and intentional visual breathing room. Ensure there are enough meaningful visual beats that no resolved beat remains on screen longer than about three seconds.
```

```text
These story-arc items are narrative functions, not a mandatory eight-segment outline. Never create a separate narration segment merely to satisfy a story-arc label.
```

---

## Final assessment

The template is ready for active production testing. It has a strong schema, excellent image-stability safeguards, and a disciplined approach to visual pacing. The highest-value next step is not a schema rewrite. It is to apply the targeted language patches above and pair them with one small but important implementation safeguard: a post-TTS maximum resolved beat duration of 90 frames.

With that resolver rule in place, the template can preserve your preferred rhythm—wide 16:9 visuals, concise narration, intentional pauses, and meaningful visual changes—without relying on constant speech or long static images.
