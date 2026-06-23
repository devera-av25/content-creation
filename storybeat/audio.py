from __future__ import annotations

import os
import wave
from pathlib import Path
from typing import Any


GOOGLE_CLOUD_TTS_STYLE_PRESETS: dict[str, dict[str, float]] = {
    "urgent": {"speaking_rate": 1.08, "pitch": 1.2, "volume_gain_db": 0.8},
    "dramatic": {"speaking_rate": 0.96, "pitch": -0.4, "volume_gain_db": 1.2},
    "mysterious": {"speaking_rate": 0.88, "pitch": -2.0, "volume_gain_db": -1.5},
    "calm": {"speaking_rate": 0.92, "pitch": -1.0, "volume_gain_db": -1.0},
    "intimate": {"speaking_rate": 0.90, "pitch": -1.3, "volume_gain_db": -1.8},
}

NARRATION_STYLE_PRESET_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("urgent", ("urgent", "panic", "fast", "intense")),
    ("mysterious", ("mysterious", "ominous", "eerie", "dread")),
    ("dramatic", ("dramatic", "cinematic", "powerful")),
    ("intimate", ("intimate", "soft", "whisper", "heartbreaking")),
    ("calm", ("calm", "steady", "gentle")),
)


def parse_audio_mime_type(mime_type: str) -> tuple[int, int]:
    """Return (bits_per_sample, sample_rate_hz) for raw PCM-style MIME types."""
    bits_per_sample = 16
    sample_rate_hz = 24000
    parts = [part.strip() for part in mime_type.split(";")]

    main_type = parts[0].lower() if parts else ""
    if main_type.startswith("audio/l"):
        try:
            bits_per_sample = int(main_type.split("audio/l", 1)[1])
        except ValueError:
            pass

    for part in parts[1:]:
        if part.lower().startswith("rate="):
            try:
                sample_rate_hz = int(part.split("=", 1)[1])
            except ValueError:
                pass

    return bits_per_sample, sample_rate_hz


def write_pcm_as_wav(
    output_path: Path,
    pcm_data: bytes,
    *,
    bits_per_sample: int,
    sample_rate_hz: int,
    channels: int = 1,
) -> None:
    if bits_per_sample != 16:
        raise RuntimeError(
            f"Unsupported PCM bit depth for WAV conversion: {bits_per_sample}. "
            "Update write_pcm_as_wav if your model returns a different PCM format."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(bits_per_sample // 8)
        wav_file.setframerate(sample_rate_hz)
        wav_file.writeframes(pcm_data)


def read_wav_metadata(path: Path) -> tuple[int, int, int]:
    with wave.open(str(path), "rb") as wav_file:
        return wav_file.getframerate(), wav_file.getnchannels(), wav_file.getnframes()


def build_tts_prompt(director_note: str, narration: str) -> str:
    return (
        "Read the following transcript based on the director's note.\n\n"
        "# Director's note\n"
        f"{director_note}\n\n"
        "## Transcript:\n"
        f"{narration}"
    )


def _first_present(source: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in source and source[key] is not None:
            return source[key]
    return None


def _style_preset_from_narration_style(narration_style: str | None) -> str | None:
    if not narration_style:
        return None
    normalized = narration_style.lower()
    for preset, keywords in NARRATION_STYLE_PRESET_KEYWORDS:
        if any(keyword in normalized for keyword in keywords):
            return preset
    return None


def _is_chirp3_hd_voice(voice_name: str | None) -> bool:
    return voice_name is not None and "Chirp3-HD" in voice_name


def _apply_google_cloud_tts_values(settings: dict[str, Any], source: dict[str, Any]) -> None:
    language_code = _first_present(source, "voice_over_language", "language_code")
    if language_code is not None:
        settings["language_code"] = language_code

    for target_key, aliases in (
        ("voice_name", ("voice_name",)),
        ("audio_encoding", ("audio_encoding",)),
        ("speaking_rate", ("speaking_rate", "tts_speaking_rate")),
        ("pitch", ("pitch", "tts_pitch")),
        ("volume_gain_db", ("volume_gain_db", "tts_volume_gain_db")),
        ("effects_profile_id", ("effects_profile_id", "tts_effects_profile_id")),
        ("tts_input_mode", ("tts_input_mode",)),
        ("tts_ssml", ("tts_ssml",)),
    ):
        value = _first_present(source, *aliases)
        if value is not None:
            settings[target_key] = value


def _apply_google_cloud_tts_preset(settings: dict[str, Any], preset_name: str | None) -> None:
    if not preset_name:
        return
    preset = GOOGLE_CLOUD_TTS_STYLE_PRESETS.get(str(preset_name).lower())
    if preset:
        settings.update(preset)


def resolve_google_cloud_tts_settings(
    tts_config: dict[str, Any],
    segment: dict[str, Any],
) -> dict[str, Any]:
    metadata = segment.get("metadata") or {}
    settings: dict[str, Any] = {
        "voice_name": None,
        "language_code": None,
        "audio_encoding": "LINEAR16",
    }

    _apply_google_cloud_tts_preset(settings, tts_config.get("tts_style_preset"))
    _apply_google_cloud_tts_values(settings, tts_config)

    segment_preset = metadata.get("tts_style_preset") or _style_preset_from_narration_style(
        segment.get("narration_style")
    )
    _apply_google_cloud_tts_preset(settings, segment_preset)
    _apply_google_cloud_tts_values(settings, metadata)

    env_voice_name = os.environ.get("TTS_VOICE_NAME")
    env_language_code = os.environ.get("TTS_LANGUAGE_CODE")
    if env_voice_name is not None:
        settings["voice_name"] = env_voice_name
    if env_language_code is not None:
        settings["language_code"] = env_language_code

    if not settings.get("voice_name"):
        raise SystemExit(
            "Google Cloud TTS requires tts_generation.voice_name or TTS_VOICE_NAME."
        )
    if not settings.get("language_code"):
        raise SystemExit(
            "Google Cloud TTS requires tts_generation.language_code or TTS_LANGUAGE_CODE."
        )

    return settings


def build_google_cloud_tts_request(
    tts_config: dict[str, Any],
    segment: dict[str, Any],
) -> dict[str, Any]:
    settings = resolve_google_cloud_tts_settings(tts_config, segment)

    if settings.get("tts_input_mode") == "ssml":
        ssml = settings.get("tts_ssml")
        if not ssml:
            raise SystemExit(
                f"Narration segment {segment['segment_id']} uses SSML mode but metadata.tts_ssml is empty."
            )
        input_config = {"ssml": ssml}
    else:
        input_config = {"text": segment["narration"]}

    audio_config: dict[str, Any] = {"audio_encoding": settings["audio_encoding"]}
    voice_name = settings.get("voice_name", "")

    # Chirp 3 HD voices don't support pitch/speaking_rate adjustments
    for key in ("volume_gain_db", "effects_profile_id"):
        value = settings.get(key)
        if value is not None:
            audio_config[key] = value

    if not _is_chirp3_hd_voice(voice_name):
        for key in ("speaking_rate", "pitch"):
            value = settings.get(key)
            if value is not None:
                audio_config[key] = value

    return {
        "input": input_config,
        "voice": {
            "language_code": settings["language_code"],
            "name": settings["voice_name"],
        },
        "audio_config": audio_config,
    }


def generate_google_cloud_tts_segment(
    client: Any,
    *,
    tts_config: dict[str, Any],
    segment: dict[str, Any],
    output_path: Path,
) -> tuple[int, int, int]:
    request = build_google_cloud_tts_request(tts_config, segment)
    response = client.synthesize_speech(request=request)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(response.audio_content)
    return read_wav_metadata(output_path)


def generate_one_segment(
    client: Any,
    *,
    tts_config: dict[str, Any],
    narration: str,
    output_path: Path,
) -> tuple[int, int, int]:
    from google.genai import types

    prompt = build_tts_prompt(tts_config["director_note"], narration)
    config = types.GenerateContentConfig(
        temperature=tts_config["temperature"],
        response_modalities=tts_config["response_modalities"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=tts_config["voice_name"]
                )
            )
        ),
    )

    raw_audio_parts: list[bytes] = []
    audio_mime_type: str | None = None
    contents = [
        types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
    ]

    for chunk in client.models.generate_content_stream(
        model=tts_config["model"],
        contents=contents,
        config=config,
    ):
        if not chunk.parts:
            continue
        for part in chunk.parts:
            if part.inline_data and part.inline_data.data:
                raw_audio_parts.append(part.inline_data.data)
                audio_mime_type = part.inline_data.mime_type
            elif part.text:
                print(part.text)

    if not raw_audio_parts or not audio_mime_type:
        raise RuntimeError("The TTS response did not contain inline audio data.")

    audio_data = b"".join(raw_audio_parts)
    lowered_mime = audio_mime_type.lower()
    if lowered_mime.startswith("audio/wav") or lowered_mime.startswith("audio/x-wav"):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(audio_data)
    else:
        bits_per_sample, sample_rate_hz = parse_audio_mime_type(audio_mime_type)
        write_pcm_as_wav(
            output_path,
            audio_data,
            bits_per_sample=bits_per_sample,
            sample_rate_hz=sample_rate_hz,
        )

    return read_wav_metadata(output_path)
