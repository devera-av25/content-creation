# Storybeat Pipeline

Storybeat turns an input JSON production plan into generated images, narration
audio, a frame-accurate timeline, and optionally a rendered MP4.

The project now uses one local command:

```bash
python -m storybeat <command>
```

## For Non-Technical Users

Start from the project folder and run each command in order.

Put production plans in `input/`. For example:

```text
input/plan_100000.json
```

Storybeat automatically writes that plan's files to:

```text
output/plan_100000/
```

### 1. Install

```bash
pip install -r requirements.txt
```

Create a `.env` file with your Google Cloud project settings:

```text
GCP_PROJECT_ID=your-project-id
GCP_REGION=us-central1
GCS_BUCKET_NAME=your-bucket-name
IMAGE_MODEL=gemini-2.5-flash-image
TTS_VOICE_NAME=fil-PH-Standard-A
TTS_LANGUAGE_CODE=fil-PH
```

Image generation uses Vertex AI online or Vertex AI batch generation. Narration
audio uses the provider configured in the plan; new templates default to Google
Cloud Text-to-Speech.

The optional video renderer also needs `ffmpeg` installed on your computer.

### 2. Generate Images

```bash
python -m storybeat vertex-images \
  --plan input/plan_100000.json \
  --generate-thumbnail
```

```bash
python -m storybeat batch-images \
  --plan input/plan_100000.json \
  --generate-thumbnail
```

Expected result:

```text
output/plan_100000/images/
output/plan_100000/manifests/generated_assets.json
```

### 3. Generate Narration Audio

```bash
python -m storybeat audio \
  --plan input/plan_100000.json
```

Expected result:

```text
output/plan_100000/audio/
output/plan_100000/manifests/generated_assets.json
```

### 4. Resolve the Timeline

```bash
python -m storybeat timeline \
  --plan input/plan_100000.json
```

Expected result:

```text
output/plan_100000/manifests/resolved_timeline.json
```

### 5. Render a Video

```bash
python -m storybeat render \
  --timeline output/plan_100000/manifests/resolved_timeline.json
```

Expected result:

```text
output/plan_100000/final_video.mp4
output/plan_100000/final_video_narration.wav
output/plan_100000/final_video.render_manifest.json
```

## One-Command Local Run

This runs image generation, audio generation, and timeline resolution:

```bash
python -m storybeat run \
  --plan input/plan_100000.json \
  --generate-thumbnail
```

This uses batch image generation by default. Add `--image-mode vertex` if you
want the online Vertex image path instead.

Add `--video-output output/plan_100000/final_video.mp4` to render the final
video too.

Run selected beat generation with batch mode and a beat file stored next to the plan output:

```text
output/plan_100000/beats.txt
```

Example contents:

```text
# regenerate these beats only
beat_093
beat_094
beat_097  # optional inline comments are allowed
```

Then run:

```bash
python -m storybeat batch-images \
  --plan input/plan_100000.json
```

## Commands

- `python -m storybeat vertex-images`
  Generates online images through Vertex AI. Use `--beat-id beat_004` to
  regenerate one beat, `--thumbnail-only` for only the thumbnail, and
  `--overwrite` to replace files. Defaults to `output/<plan_id>/images`.

- `python -m storybeat batch-images`
  Submits or extracts a Vertex AI batch image job. Use this for cheaper bulk
  image generation when you can tolerate slower feedback.

- `python -m storybeat audio`
  Generates one WAV file for each narration segment using the plan's
  `tts_generation.provider`. Defaults to `output/<plan_id>/audio`.

- `python -m storybeat timeline`
  Builds the frame-accurate timeline from the plan and generated asset manifest.
  Defaults to `output/<plan_id>/manifests/resolved_timeline.json`.

- `python -m storybeat render`
  Renders a simple cut-based MP4 from the resolved timeline.

- `python -m storybeat run`
  Runs the common local workflow. Image generation defaults to batch mode;
  pass `--image-mode vertex` to use online Vertex generation.

## Project Layout

```text
input/                      production plans, such as plan_100000.json
output/<plan_id>/images/    generated raw images
output/<plan_id>/audio/     generated raw WAV narration
output/<plan_id>/manifests/ generated asset and timeline manifests
output/<plan_id>/           final rendered files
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
