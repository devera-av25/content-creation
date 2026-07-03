# Storybeat Pipeline

Storybeat turns a plan JSON into generated images, narration audio, a resolved
timeline, and optionally a final MP4.

Use commands from the project root:

```bash
python -m storybeat <command>
```

## Quick Start

1. Install dependencies:

```bash
pip install -r requirements.txt
```

2. Add a `.env` file:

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

3. Confirm the ordered three-image reference pack exists:

```text
references/mascot/brand_identity_sheet_for_mascot.png
references/mascot/expressions_actions_and_interactions_guide.png
references/mascot/visual_language_composition_guide.png
```

4. Install `ffmpeg` if you want MP4 rendering.

## Production Plan Image References

Production plans use `image_generation.visual_treatment` plus an ordered
`image_generation.reference_images` array. The array must contain exactly three
PNG items. Each item has `path`, `mime_type`, and `role`.

For `hand_drawn_mascot_storytelling`, new-format plans must use exactly the
three permanent mascot assets listed above, in that order:

1. `character_identity`
2. `pose_expression_interaction`
3. `visual_grammar`

Reference sheets are visual guidance only. They must not be copied as final
layouts, labels, sample text, grids, or scenes. Exact readable final-scene text
still comes only from each beat's `text_policy: "require"` and `text` fields.

Legacy `reference_image_path` and `reference_image_mime_type` fields are no
longer accepted by the Storybeat plan loader.

## Most Common Runs

### Local Browser GUI

Start the local dashboard:

```bash
python -m storybeat gui
```

Then open:

```text
http://127.0.0.1:5055
```

The GUI can load, edit, validate, and save a plan JSON, then run individual
pipeline steps or the full pipeline with structured progress. Logs are kept in
the debug details panel. The output browser points at `output/<plan_stem>/` and
can preview generated images, videos, JSON, text, and logs. It binds to
localhost only.

GUI output paths are derived from the selected plan filename:

- output folder: `output/<plan_stem>/`
- final video: `output/<plan_stem>/final_video.mp4`
- resolved timeline: `output/<plan_stem>/manifests/resolved_timeline.json`
- audio/video segments: `output/<plan_stem>/segments/`

### Full Pipeline With Final Video

```bash
python -m storybeat run \
  --plan input/plan_s100005.json \
  --generate-thumbnail \
  --video-output output/plan_s100005/final_video.mp4
```

### Full Pipeline With Tuned Missing-Image Retry

```bash
python -m storybeat run \
  --plan input/splan_0.json \
  --generate-thumbnail \
  --missing-image-retry-attempts 5 \
  --missing-image-retry-delay-seconds 90 \
  --video-output output/splan_0/final_video.mp4
```

### Full Pipeline Without Rendering

```bash
python -m storybeat run \
  --plan input/splan_0.json \
  --generate-thumbnail
```

### Use Live Image Generation Instead Of Batch

```bash
python -m storybeat run \
  --plan input/plan_s100005.json \
  --generate-thumbnail \
  --image-mode vertex \
  --video-output output/plan_s100005/final_video.mp4
```

### Disable Missing-Image Retry

```bash
python -m storybeat run \
  --plan input/plan_s100005.json \
  --generate-thumbnail \
  --no-retry-missing-images \
  --video-output output/plan_s100005/final_video.mp4
```

Missing-image retry note:
- `run` uses batch image generation by default.
- If batch misses a beat image, `run` retries missing beats with live Vertex generation.
- Retry defaults are `4` attempts and `60s` initial delay, doubling each retry.
- `--no-retry-missing-images` disables this fallback.

## Step-by-Step Commands

Use these when you want to run or repair one part of the pipeline.

| Goal | Command |
| --- | --- |
| Batch images only | `python -m storybeat batch-images --plan input/plan_s100005.json --generate-thumbnail` |
| Live images only | `python -m storybeat vertex-images --plan input/plan_s100005.json --generate-thumbnail` |
| One beat only | `python -m storybeat vertex-images --plan input/plan_s100005.json --beat-id beat_004` |
| Thumbnail only | `python -m storybeat vertex-images --plan input/plan_s100005.json --thumbnail-only` |
| Audio only | `python -m storybeat audio --plan input/plan_s100005.json` |
| Timeline only | `python -m storybeat timeline --plan input/plan_s100005.json` |
| Render only | `python -m storybeat render --timeline output/plan_s100005/manifests/resolved_timeline.json` |
| Manual fixed-pack image | `python -m storybeat prompt-image --prompt "A simple mascot scene at a desk" --output output/manual_generation/example.png` |

### Segment Exports

Render the final video and one clip per narration segment:

```bash
python -m storybeat run \
  --plan input/plan_s100005.json \
  --generate-thumbnail \
  --video-output output/plan_s100005/final_video.mp4 \
  --segment-dir output/plan_s100005/segments
```

Or render segments from an existing timeline:

```bash
python -m storybeat render \
  --timeline output/plan_s100005/manifests/resolved_timeline.json \
  --segment-dir output/plan_s100005/segments
```

### Batch Beat Selection

Create a beat file when you only want selected batch images:

```text
output/plan_s100005/beats.txt
```

Example:

```text
beat_019
beat_025
beat_028
```

Then run:

```bash
python -m storybeat batch-images \
  --plan input/plan_s100005.json
```

## Command Options

### `run`

| Option | Use |
| --- | --- |
| `--plan` | Required plan JSON. |
| `--generate-thumbnail` | Generate the thumbnail from `video.thumbnail_prompt`. |
| `--video-output` | Render the final MP4 after images, audio, and timeline. |
| `--image-mode batch` | Use batch prediction for images. This is the default. |
| `--image-mode vertex` | Use live Vertex image generation for all beats. |
| `--no-retry-missing-images` | Do not retry missing batch images with live generation. |
| `--missing-image-retry-attempts` | Max live fallback attempts per missing beat. Default: `4`. |
| `--missing-image-retry-delay-seconds` | First retry delay. Default: `60`; doubles each retry. |
| `--overwrite` | Replace existing generated assets when that command supports it. |
| `--output-root` | Change the root output directory. |
| `--images-dir` | Custom image output directory. |
| `--audio-dir` | Custom audio output directory. |
| `--assets-manifest` | Custom generated assets manifest path. |
| `--timeline-output` | Custom resolved timeline path. |
| `--segment-dir` | Also write one MP4 per narration segment. |

### `vertex-images`

| Option | Use |
| --- | --- |
| `--plan` | Required plan JSON. |
| `--generate-thumbnail` | Generate beat images and thumbnail. |
| `--beat-id beat_004` | Generate one beat only. |
| `--thumbnail-only` | Generate only the thumbnail. |
| `--overwrite` | Replace existing image files. |
| `--output-root` | Change the root output directory. |
| `--output-dir` | Custom image output directory. |
| `--assets-manifest` | Custom generated assets manifest path. |

### `batch-images`

| Option | Use |
| --- | --- |
| `--plan` | Required plan JSON. |
| `--generate-thumbnail` | Include thumbnail in the batch job. |
| `--no-poll` | Submit the job and exit before extraction. |
| `--extract-only JOB_NAME` | Extract results from an existing batch job. |
| `--beat-file` | Submit only beat IDs listed in a file. |
| `--output-root` | Change the root output directory. |
| `--output-dir` | Custom image output directory. |
| `--assets-manifest` | Custom generated assets manifest path. |

### `audio`, `timeline`, `render`

| Command | Common options |
| --- | --- |
| `audio` | `--plan`, `--output-root`, `--output-dir`, `--assets-manifest`, `--overwrite` |
| `timeline` | `--plan`, `--output-root`, `--assets-manifest`, `--output` |
| `render` | `--timeline`, `--output`, `--segment-dir`, `--keep-temp` |

## Outputs

For `input/plan_s100005.json`, default outputs go to:

```text
output/plan_s100005/images/                 generated images
output/plan_s100005/audio/                  generated narration WAV files
output/plan_s100005/manifests/generated_assets.json
output/plan_s100005/manifests/resolved_timeline.json
output/plan_s100005/final_video.mp4
output/plan_s100005/final_video_narration.wav
output/plan_s100005/final_video.render_manifest.json
```

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `Missing generated image assets for: beat_013` | Rerun `storybeat run`; missing batch images retry automatically unless disabled. |
| `429 RESOURCE_EXHAUSTED` | Increase `--missing-image-retry-delay-seconds` or `--missing-image-retry-attempts`. |
| Existing image is skipped | Add `--overwrite` to regenerate it. |
| Thumbnail is missing | Use `--generate-thumbnail` or `vertex-images --thumbnail-only`. |
| Final video render fails | Confirm `ffmpeg` is installed and the timeline exists. |
| `python` is not found | Activate `.venv`, or use `.venv/bin/python -m storybeat ...`. |

## Testing

```bash
.venv/bin/python -m unittest discover -s tests -v
```
