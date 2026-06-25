# Storybeat Pipeline

Storybeat generates images, narration audio, timelines, and optional video
renders from a plan file. It also supports one-off manual image generation
that does not use a plan.

Use the command format:

```bash
python -m storybeat <command>
```

## What Lives Where

- Put plan files in `input/`, for example `input/plan_100000.json`
- Storybeat writes outputs to `output/<plan_id>/`
- Manual prompt images are written wherever you point `--output`, but the
  examples below use `output/manual_generation/`
- The built-in style reference image lives at
  `references/handdrawn_stick_figure_style.png`

## First-Time Setup

1. Install dependencies:

```bash
pip install -r requirements.txt
```

2. Create a `.env` file in the project root with these required values:

```text
GCP_PROJECT_ID=your-project-id
GCP_REGION=us-central1
GCS_BUCKET_NAME=your-bucket-name
REALTIME_MODEL_ID=your-live-image-model
MANUAL_REALTIME_MODEL_ID=your-manual-image-model
BATCH_MODEL_ID=your-batch-image-model
TTS_VOICE_NAME=your-voice-name
TTS_LANGUAGE_CODE=your-language-code
GOOGLE_CLOUD_API_KEY=optional-api-key-for-manual-prompt-image
```

3. Confirm the project also has the reference image file:

```text
references/handdrawn_stick_figure_style.png
```

4. If you plan to render video, install `ffmpeg`.

## Which Command Should I Run?

| Goal | Command |
| --- | --- |
| Generate one manual image from a typed prompt | `python -m storybeat prompt-image --prompt "..." --output output/manual_generation/example.png` |
| Generate plan-based images for all beats | `python -m storybeat vertex-images --plan input/plan_100000.json` |
| Generate plan-based images using batch prediction | `python -m storybeat batch-images --plan input/plan_100000.json` |
| Generate narration audio | `python -m storybeat audio --plan input/plan_100000.json` |
| Resolve the timeline | `python -m storybeat timeline --plan input/plan_100000.json` |
| Render the final MP4 | `python -m storybeat render --timeline output/plan_100000/manifests/resolved_timeline.json` |
| Run the common end-to-end flow | `python -m storybeat run --plan input/plan_100000.json` |

## Scenario Guide

### 1. I want to make one image from my own prompt

Use `prompt-image`. This does not use a plan file.

```bash
python -m storybeat prompt-image \
  --prompt "A stick-figure artist walking toward a table and chair" \
  --output output/manual_generation/walking_to_table.png
```

What it needs:
- `MANUAL_REALTIME_MODEL_ID` in `.env`
- `GOOGLE_CLOUD_API_KEY` in `.env` if you want the manual path to use API-key auth
- the reference image at `references/handdrawn_stick_figure_style.png`

What it creates:
- `output/manual_generation/walking_to_table.png`

Common mistakes:
- Missing `--output` means the command will fail
- Missing `MANUAL_REALTIME_MODEL_ID` means the command will fail
- If the output file already exists, the command will refuse to overwrite it unless you pass `--overwrite`

### 2. I want to generate images from a plan

Use `vertex-images` for online generation.

```bash
python -m storybeat vertex-images \
  --plan input/plan_100000.json \
  --generate-thumbnail
```

What it needs:
- a plan file such as `input/plan_100000.json`
- `REALTIME_MODEL_ID` in `.env`
- the reference image path named in the plan

What it creates:
- `output/plan_100000/images/`
- `output/plan_100000/manifests/generated_assets.json`

Use `--beat-id beat_004` if you only want one beat.
Use `--thumbnail-only` if you only want the thumbnail.
Use `--overwrite` if you want to replace an existing image file.

### 3. I want to generate images from a plan in batch mode

Use `batch-images` when you want batch prediction instead of live generation.

```bash
python -m storybeat batch-images \
  --plan input/plan_100000.json
```

What it needs:
- a plan file such as `input/plan_100000.json`
- `BATCH_MODEL_ID` in `.env`
- the reference image path named in the plan

What it creates:
- `output/plan_100000/images/`
- `output/plan_100000/manifests/generated_assets.json`

Optional beat selection:
- create `output/plan_100000/beats.txt`
- list one beat ID per line
- only those beats will be submitted

Example `beats.txt`:

```text
beat_093
beat_094
beat_097
```

If `beats.txt` exists in `output/plan_100000/`, `batch-images` uses it automatically.

### 4. I want narration audio

Use `audio`.

```bash
python -m storybeat audio \
  --plan input/plan_100000.json
```

What it needs:
- a plan file
- the TTS settings in the plan and/or `.env`

What it creates:
- `output/plan_100000/audio/`
- `output/plan_100000/manifests/generated_assets.json`

### 5. I want the timeline

Use `timeline`.

```bash
python -m storybeat timeline \
  --plan input/plan_100000.json
```

What it needs:
- the plan file
- `output/plan_100000/manifests/generated_assets.json`

What it creates:
- `output/plan_100000/manifests/resolved_timeline.json`

### 6. I want the final video

Use `render`.

```bash
python -m storybeat render \
  --timeline output/plan_100000/manifests/resolved_timeline.json
```

What it needs:
- the resolved timeline JSON
- `ffmpeg`

What it creates:
- `output/plan_100000/final_video.mp4`
- `output/plan_100000/final_video_narration.wav`
- `output/plan_100000/final_video.render_manifest.json`

If you also want one clip per narration segment, add `--segment-dir`:

```bash
python -m storybeat render \
  --timeline output/plan_100000/manifests/resolved_timeline.json \
  --segment-dir output/plan_100000/segment_rendered
```

That creates:
- `output/plan_100000/segment_rendered/segment_001.mp4`
- `output/plan_100000/segment_rendered/segment_002.mp4`

Each segment clip contains:
- the visual beats assigned to that segment
- the narration audio for that same segment

### 7. I want the whole plan processed end to end

Use `run`.

```bash
python -m storybeat run \
  --plan input/plan_100000.json \
  --generate-thumbnail
```

What it does:
- runs image generation
- runs audio generation
- resolves the timeline

By default it uses batch images. To use online live image generation instead:

```bash
python -m storybeat run \
  --plan input/plan_100000.json \
  --generate-thumbnail \
  --image-mode vertex
```

To also render the final video:

```bash
python -m storybeat run \
  --plan input/plan_100000.json \
  --generate-thumbnail \
  --video-output output/plan_100000/final_video.mp4
```

## Model Settings

These values must come from `.env`:

```text
REALTIME_MODEL_ID
MANUAL_REALTIME_MODEL_ID
BATCH_MODEL_ID
```

The code does not use built-in fallback model names.

## Project Layout

```text
input/                      production plans, such as plan_100000.json
output/<plan_id>/images/    generated raw images
output/<plan_id>/audio/     generated raw WAV narration
output/<plan_id>/manifests/ generated asset and timeline manifests
output/<plan_id>/           final rendered files
output/manual_generation/   ad hoc manual prompt images
storybeat/                  reusable pipeline package
references/                 style reference images
docs/                       deeper pipeline contracts and templates
```

## Compatibility Scripts

The old top-level scripts still exist as thin wrappers:

- `generate_google_nano_images.py`
- `generate_batch_prediction.py`
- `generate_google_tts_audio.py`
- `resolve_dynamic_timeline.py`
- `render_storybeat_video.py`

Prefer `python -m storybeat ...` for new work.

## Testing

Run the unit tests:

```bash
.venv/bin/python -m unittest discover -s tests -v
```
