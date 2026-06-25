# Manual Prompt Image Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a CLI command that generates one live image from a typed prompt and saves it to an explicit path under `output/manual_generation/`.

**Architecture:** Reuse the existing Vertex live image generation path so the new command keeps the same style lock, reference image, and model configuration. Add a dedicated CLI subcommand for manual prompts that does not load a plan, so ad hoc generation stays separate from plan-based beat generation. Keep file output explicit so repeated manual runs do not silently overwrite assets.

**Tech Stack:** Python, argparse, Google GenAI Vertex client, unittest

---

### Task 1: Add the manual prompt CLI command

**Files:**
- Modify: `storybeat/cli.py`
- Test: `tests/test_storybeat_cli.py`

- [ ] **Step 1: Write the failing test**

```python
def test_prompt_image_command_writes_to_requested_output_path(self):
    ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest tests.test_storybeat_cli.StorybeatCliTest.test_prompt_image_command_writes_to_requested_output_path -v`
Expected: FAIL because `prompt-image` is not yet registered or handled.

- [ ] **Step 3: Write minimal implementation**

```python
manual = subparsers.add_parser("prompt-image", help="Generate one image from a manual prompt.")
manual.add_argument("--prompt", type=str, required=True)
manual.add_argument("--output", type=Path, required=True)
manual.add_argument("--overwrite", action="store_true")
```

```python
def run_prompt_image(args: argparse.Namespace) -> int:
    load_dotenv()
    output_path = args.output
    if output_path.exists() and not args.overwrite:
        raise SystemExit(f"Output file already exists: {output_path}")

    from google import genai
    from google.genai import types

    cfg = get_config()
    reference_path = MANUAL_REFERENCE_IMAGE_PATH
    if not reference_path.is_file():
        raise SystemExit(f"Reference image not found: {reference_path}")
    reference_part = types.Part.from_bytes(
        mime_type="image/png",
        data=reference_path.read_bytes(),
    )
    client = genai.Client(vertexai=True, project=cfg["project_id"], location=cfg["region"])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    generated = generate_manual_image(
        client,
        reference_part=reference_part,
        prompt=args.prompt,
        output_path=output_path,
    )
    print(f"Saved: {generated}")
    return 0
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m unittest tests.test_storybeat_cli.StorybeatCliTest.test_prompt_image_command_writes_to_requested_output_path -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add storybeat/cli.py tests/test_storybeat_cli.py
git commit -m "feat: add manual prompt image command"
```

### Task 2: Reuse the existing live image helper

**Files:**
- Modify: `storybeat/images.py`
- Test: `tests/test_generate_google_nano_images.py`

- [ ] **Step 1: Write the failing test**

```python
def test_generate_manual_image_uses_existing_reference_part():
    ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest tests.test_generate_google_nano_images.LiveImageGenerationTest.test_generate_manual_image_uses_existing_reference_part -v`
Expected: FAIL because `generate_manual_image` is not yet present.

- [ ] **Step 3: Write minimal implementation**

```python
def generate_manual_image(client: Any, *, reference_part: Any, prompt: str, output_path: Path) -> Path:
    ...
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m unittest tests.test_generate_google_nano_images.LiveImageGenerationTest.test_generate_manual_image_uses_existing_reference_part -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add storybeat/images.py tests/test_generate_google_nano_images.py
git commit -m "feat: reuse live image helper for manual prompt generation"
```

### Task 3: Document the new command

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update the docs**

```md
python -m storybeat prompt-image \
  --prompt "A stick-figure artist painting at a desk" \
  --output output/manual_generation/artist.png
```

- [ ] **Step 2: Verify the README matches the CLI contract**

Confirm it states that `--prompt` and `--output` are required and that the command uses the existing reference image and style lock.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: add manual prompt image command"
```
