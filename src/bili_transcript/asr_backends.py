"""Optional transcription backends exposed through external command-line tools."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Optional


BACKENDS = ("mlx-whisper", "macwhisper", "whisperx")
DEFAULT_MODELS = {
    "mlx-whisper": "mlx-community/whisper-large-v3-turbo",
    "macwhisper": "default",
    "whisperx": "large-v3",
}


def resolve_model(backend: str, model: Optional[str] = None) -> str:
    return model or DEFAULT_MODELS[backend]


def _find_cli(env_var: str, default_name: str) -> Optional[str]:
    override = os.environ.get(env_var)
    if override:
        return shutil.which(override)
    sibling = Path(sys.executable).resolve().with_name(default_name)
    if sibling.is_file() and os.access(str(sibling), os.X_OK):
        return str(sibling)
    return shutil.which(default_name)


def backend_available(backend: str) -> bool:
    if backend == "mlx-whisper":
        import importlib.util
        return importlib.util.find_spec("mlx_whisper") is not None
    if backend == "macwhisper":
        return _find_cli("BILI_MACWHISPER_CLI", "mw") is not None
    if backend == "whisperx":
        return _find_cli("BILI_WHISPERX_CLI", "whisperx") is not None
    raise ValueError("Unknown ASR backend: {0}".format(backend))


def _normalize_segments(payload: Dict[str, Any], milliseconds: bool) -> Dict[str, Any]:
    result = dict(payload)
    segments = []
    divisor = 1000.0 if milliseconds else 1.0
    for raw in payload.get("segments") or []:
        segment = dict(raw)
        for key in ("start", "end"):
            if segment.get(key) is not None:
                segment[key] = float(segment[key]) / divisor
        words = []
        for raw_word in raw.get("words") or []:
            word = dict(raw_word)
            for key in ("start", "end"):
                if word.get(key) is not None:
                    word[key] = float(word[key]) / divisor
            words.append(word)
        if words:
            segment["words"] = words
        segments.append(segment)
    result["segments"] = segments
    return result


def _run(command: list) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True)


def _failure(backend: str, completed: subprocess.CompletedProcess) -> RuntimeError:
    detail = (completed.stderr or completed.stdout or "unknown error").strip()[-1000:]
    return RuntimeError("{0} failed with exit code {1}: {2}".format(
        backend, completed.returncode, detail
    ))


def transcribe_macwhisper(audio_path: Path, config: Dict[str, Any]) -> Dict[str, Any]:
    executable = _find_cli("BILI_MACWHISPER_CLI", "mw")
    if not executable:
        raise RuntimeError(
            "MacWhisper CLI is not installed. Install `mw` from MacWhisper Settings > Advanced."
        )
    if config["task"] != "transcribe":
        raise RuntimeError("MacWhisper backend supports transcribe only, not Whisper translate mode")
    command = [
        executable, "transcribe", str(audio_path), "--format", "json",
        "--language", config["language"] if config["language"] != "auto" else "auto",
    ]
    if config["model"] != "default":
        command.extend(["--model", config["model"]])
    if config.get("diarize"):
        command.append("--speakers")
    started = time.time()
    completed = _run(command)
    if completed.returncode != 0:
        raise _failure("MacWhisper", completed)
    try:
        payload = json.loads(completed.stdout)
    except ValueError as exc:
        raise RuntimeError("MacWhisper did not return valid JSON") from exc
    result = _normalize_segments(payload, milliseconds=True)
    result["_runtime"] = dict(config, elapsed_seconds=round(time.time() - started, 3))
    return result


def transcribe_whisperx(audio_path: Path, config: Dict[str, Any]) -> Dict[str, Any]:
    executable = _find_cli("BILI_WHISPERX_CLI", "whisperx")
    if not executable:
        raise RuntimeError(
            "WhisperX CLI is not installed. Install the project with the [whisperx] extra."
        )
    with tempfile.TemporaryDirectory(prefix="bili-whisperx-") as directory:
        command = [
            executable, str(audio_path), "--model", config["model"],
            "--task", config["task"], "--output_format", "json", "--output_dir", directory,
            "--device", os.environ.get("BILI_WHISPERX_DEVICE", "cpu"),
            "--compute_type", os.environ.get("BILI_WHISPERX_COMPUTE_TYPE", "int8"),
        ]
        if config["language"] != "auto":
            command.extend(["--language", config["language"]])
        if config.get("diarize"):
            command.append("--diarize")
        if not config.get("word_timestamps"):
            command.append("--no_align")
        if config.get("initial_prompt"):
            command.extend(["--initial_prompt", config["initial_prompt"]])
        started = time.time()
        completed = _run(command)
        if completed.returncode != 0:
            raise _failure("WhisperX", completed)
        output = Path(directory) / (audio_path.stem + ".json")
        if not output.exists():
            raise RuntimeError("WhisperX completed without writing its JSON output")
        payload = json.loads(output.read_text(encoding="utf-8"))
    result = _normalize_segments(payload, milliseconds=False)
    result["_runtime"] = dict(config, elapsed_seconds=round(time.time() - started, 3))
    return result


def transcribe_external(audio_path: Path, config: Dict[str, Any]) -> Dict[str, Any]:
    backend = config["backend"]
    if backend == "macwhisper":
        return transcribe_macwhisper(audio_path, config)
    if backend == "whisperx":
        return transcribe_whisperx(audio_path, config)
    raise ValueError("Not an external ASR backend: {0}".format(backend))
