"""MLX Whisper backend, external backend dispatch and reusable-result checks."""

import json
import time
import wave
from pathlib import Path
from typing import Any, Dict, Optional


from .asr_backends import DEFAULT_MODELS, backend_available, transcribe_external


DEFAULT_MODEL = DEFAULT_MODELS["mlx-whisper"]


class ASRError(RuntimeError):
    """Raised when the transcription backend cannot run."""


def mlx_available() -> bool:
    return backend_available("mlx-whisper")


def runtime_config(
    model: str,
    language: Optional[str],
    task: str,
    word_timestamps: bool,
    initial_prompt: Optional[str],
    backend: str = "mlx-whisper",
    diarize: bool = False,
) -> Dict[str, Any]:
    config = {
        "backend": backend,
        "model": model,
        "language": language or "auto",
        "task": task,
        "word_timestamps": word_timestamps,
        "initial_prompt": initial_prompt or "",
        "diarize": diarize,
    }
    if backend == "mlx-whisper":
        config.update({
            "condition_on_previous_text": False,
            "hallucination_silence_threshold": 2.0 if word_timestamps else None,
        })
    return config


def reusable_result(path: Path, expected: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    runtime = result.get("_runtime") or {}
    for key, expected_value in expected.items():
        if runtime.get(key) != expected_value:
            return None
    return result


def load_wav_16k_mono(path: Path) -> Any:
    """Load normalized PCM without making mlx-whisper invoke ffmpeg internally."""
    import numpy as np  # type: ignore

    try:
        with wave.open(str(path), "rb") as wav:
            channels = wav.getnchannels()
            sample_rate = wav.getframerate()
            sample_width = wav.getsampwidth()
            if (channels, sample_rate, sample_width) != (1, 16000, 2):
                raise ASRError(
                    "Expected 16 kHz mono int16 WAV; got channels={0}, rate={1}, width={2}".format(
                        channels, sample_rate, sample_width
                    )
                )
            frames = wav.readframes(wav.getnframes())
        return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    except wave.Error as exc:
        try:
            from scipy.io import wavfile  # type: ignore
        except ImportError as import_exc:
            raise ASRError(
                "Python wave cannot read this WAV ({0}), and scipy is not installed".format(exc)
            ) from import_exc
        try:
            sample_rate, data = wavfile.read(str(path))
        except Exception as scipy_exc:
            raise ASRError("Could not read WAV with scipy: {0}".format(scipy_exc)) from exc
        if sample_rate != 16000:
            raise ASRError("Expected 16 kHz WAV; got rate={0}".format(sample_rate))
        if getattr(data, "ndim", 1) != 1:
            raise ASRError("Expected mono WAV; got shape={0}".format(getattr(data, "shape", None)))
        if data.dtype == np.int16:
            return data.astype(np.float32) / 32768.0
        if np.issubdtype(data.dtype, np.integer):
            info = np.iinfo(data.dtype)
            scale = float(max(abs(info.min), info.max))
            return data.astype(np.float32) / scale
        if np.issubdtype(data.dtype, np.floating):
            return data.astype(np.float32)
        raise ASRError("Unsupported WAV dtype: {0}".format(data.dtype))


def transcribe(
    audio_path: Path,
    model: str,
    language: Optional[str],
    task: str,
    word_timestamps: bool,
    initial_prompt: Optional[str],
    backend: str = "mlx-whisper",
    diarize: bool = False,
) -> Dict[str, Any]:
    config = runtime_config(
        model, language, task, word_timestamps, initial_prompt, backend, diarize
    )
    if backend != "mlx-whisper":
        return transcribe_external(audio_path, config)
    if not mlx_available():
        raise ASRError(
            "mlx-whisper is not installed. Install this project with the [mlx] extra."
        )
    import mlx_whisper  # type: ignore

    options: Dict[str, Any] = {
        "path_or_hf_repo": model,
        "verbose": False,
        "task": task,
        "condition_on_previous_text": False,
        "word_timestamps": word_timestamps,
        "initial_prompt": initial_prompt,
        "hallucination_silence_threshold": config["hallucination_silence_threshold"],
    }
    if language:
        options["language"] = language
    started = time.time()
    audio = load_wav_16k_mono(audio_path)
    result = mlx_whisper.transcribe(audio, **options)
    if not isinstance(result, dict):
        raise ASRError("mlx-whisper returned an unexpected result")
    result["_runtime"] = dict(config, elapsed_seconds=round(time.time() - started, 3))
    return result
