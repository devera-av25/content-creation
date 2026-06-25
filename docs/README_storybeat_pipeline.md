# Storybeat Pipeline v5

## The four layers

This pipeline keeps raw assets separate from the optional automatic render.

```text
1. production_plan.json
2. generated_assets.json
3. resolved_timeline.json
4. final_video.mp4 + render_manifest.json
```

The automatic renderer never replaces or deletes the raw images or raw narration WAV files.

---

## Recommended project layout

```text
your-project/
├── input/
│   └── plan_1000001.json
├── references/
│   └── handdrawn_stick_figure_style.png
├── output/
│   └── plan_1000001/
│       ├── images/
│       ├── audio/
│       ├── manifests/
│       │   ├── generated_assets.json
│       │   └── resolved_timeline.json
│       ├── final_video.mp4
│       ├── final_video_narration.wav
│       └── final_video.render_manifest.json
└── storybeat/
```

---

## Install dependencies

```bash
pip install -r requirements.txt
```

The optional renderer also requires FFmpeg available on your terminal path.

---

## 1. Generate raw images

Common local workflow:

```bash
python -m storybeat run \
  --plan input/plan_1000001.json \
  --generate-thumbnail
```

This defaults to batch image generation. Add `--image-mode vertex` if you
want the online Vertex image path instead.

If you want to run image generation directly, use one of these explicit modes:

```bash
export GCP_PROJECT_ID="your-project-id"
export GCP_REGION="us-central1"
export GCS_BUCKET_NAME="your-bucket-name"
export REALTIME_MODEL_ID="gemini-2.5-flash-image"
export BATCH_MODEL_ID="gemini-2.5-flash-image"
export TTS_VOICE_NAME="fil-PH-Standard-A"
export TTS_LANGUAGE_CODE="fil-PH"

python -m storybeat vertex-images \
  --plan input/plan_1000001.json \
  --generate-thumbnail
```

Use `python -m storybeat run ...` for the common local workflow. It defaults
to batch image generation; add `--image-mode vertex` to force online Vertex
image generation.

Output:

```text
output/plan_1000001/images/beat_001.png
output/plan_1000001/images/beat_002.png
...
output/plan_1000001/manifests/generated_assets.json
```

---

## 2. Generate separate TTS audio clips

```bash
python -m storybeat audio \
  --plan input/plan_1000001.json
```

Output:

```text
output/plan_1000001/audio/segment_001.wav
output/plan_1000001/audio/segment_002.wav
...
output/plan_1000001/manifests/generated_assets.json
```

The WAV clips are still separate. No audio is joined in this stage.

---

## 3. Dynamically resolve the actual timing

```bash
python -m storybeat timeline \
  --plan input/plan_1000001.json
```

The resolver uses the real WAV sample counts.

It converts every narration clip to whole video frames, gives each child image beat its planned minimum frames, then distributes the remaining frames by timing weight.

The resolver also keeps each beat at or below a 3-second hold at the current video frame rate. If a narration segment cannot fit that cap, it will fail clearly instead of stretching a beat longer.

This creates a final timeline with no decimal timing values.

---

## 4. Optional automatic render

```bash
python -m storybeat render \
  --timeline output/plan_1000001/manifests/resolved_timeline.json
```

Output:

```text
output/plan_1000001/final_video.mp4
output/plan_1000001/final_video_narration.wav
output/plan_1000001/final_video.render_manifest.json
```

The raw assets stay untouched. You can still manually import:

- all `beat_XXX.png` files
- all `segment_XXX.wav` files
- `resolved_timeline.json`

into an editing workflow at any time.

---

## Manual versus automatic option

### Manual route

Stop after step 3 and use the raw assets plus `resolved_timeline.json` in your own editor.

### Automatic route

Run step 4 to make a simple image-hold video with cuts and dynamically aligned narration.

The v5 automatic renderer does not add motion, captions, background music, or transitions beyond direct cuts. Those can be added later as separate used features, not as unused plan metadata.
