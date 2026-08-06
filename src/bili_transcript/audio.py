"""Portable audio normalization helpers."""

import platform
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple


class AudioToolError(RuntimeError):
    """Raised when no supported audio converter is available."""


def find_converter() -> Optional[str]:
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    if platform.system() == "Darwin" and shutil.which("afconvert"):
        return "afconvert"
    return None


def converter_command(converter: str, source: Path, target: Path) -> List[str]:
    if converter == "ffmpeg":
        return [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(target),
        ]
    if converter == "afconvert":
        return [
            "afconvert",
            "-f",
            "WAVE",
            "-d",
            "LEI16@16000",
            "-c",
            "1",
            str(source),
            str(target),
        ]
    raise AudioToolError("Unsupported converter: {0}".format(converter))


def normalize_audio(source: Path, target: Path, force: bool = False) -> str:
    if not force and target.exists() and target.stat().st_size > 64 * 1024:
        return find_converter() or "cached"
    converter = find_converter()
    if converter is None:
        raise AudioToolError(
            "No audio converter found. Install ffmpeg, or run on macOS with afconvert available."
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.stem + ".tmp.wav")
    if temporary.exists():
        temporary.unlink()
    command = converter_command(converter, source, temporary)
    try:
        subprocess.run(command, check=True)
        if not temporary.exists() or temporary.stat().st_size <= 64 * 1024:
            raise AudioToolError("Audio conversion produced an empty or invalid WAV file")
        temporary.replace(target)
    except (OSError, subprocess.CalledProcessError) as exc:
        if temporary.exists():
            temporary.unlink()
        raise AudioToolError("Audio conversion failed: {0}".format(exc)) from exc
    return converter


def converter_status() -> Tuple[bool, str]:
    converter = find_converter()
    if converter:
        return True, converter
    return False, "missing (install ffmpeg)"
