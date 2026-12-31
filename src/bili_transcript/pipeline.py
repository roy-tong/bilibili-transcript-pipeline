"""End-to-end, resumable Bilibili transcription pipeline."""

import json
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from .asr import reusable_result, runtime_config, transcribe
from .asr_backends import BACKENDS, resolve_model
from .audio import normalize_audio
from .bilibili import BilibiliClient, public_metadata, safe_filename
from .render import render_markdown, render_srt


Progress = Callable[[str], None]

LOCAL_MEDIA_SUFFIXES = {
    ".m4a", ".mp3", ".wav", ".mp4", ".mov", ".m4s", ".aac", ".flac", ".ogg", ".webm",
}


@dataclass
class PipelineOptions:
    out_dir: Path
    model: Optional[str] = None
    language: Optional[str] = "zh"
    task: str = "transcribe"
    word_timestamps: bool = False
    initial_prompt: Optional[str] = None
    keep_audio: bool = False
    force: bool = False
    backend: str = "mlx-whisper"
    diarize: bool = False

    def __post_init__(self) -> None:
        if self.backend not in BACKENDS:
            raise ValueError("Unknown ASR backend: {0}".format(self.backend))
        self.model = resolve_model(self.backend, self.model)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def output_stem(task: str) -> str:
    return "translation.en" if task == "translate" else "transcript"


def resolve_local_media(source: str) -> Optional[Path]:
    """Return the file when a source argument names a local audio/video file."""
    candidate = Path(source).expanduser()
    if candidate.is_file() and candidate.suffix.lower() in LOCAL_MEDIA_SUFFIXES:
        return candidate.resolve()
    return None


def probe_duration_seconds(media: Path) -> float:
    """Best-effort duration probe; 0 when no tool can read the container."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        completed = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(media)],
            capture_output=True, text=True,
        )
        try:
            return max(0.0, float(completed.stdout.strip()))
        except ValueError:
            pass
    if platform.system() == "Darwin" and shutil.which("afinfo"):
        completed = subprocess.run(["afinfo", str(media)], capture_output=True, text=True)
        for line in completed.stdout.splitlines():
            if "estimated duration" in line:
                try:
                    return max(0.0, float(line.rsplit(":", 1)[-1].strip().rstrip(" sec")))
                except ValueError:
                    break
    return 0.0


def process_local_file(
    media: Path,
    options: PipelineOptions,
    progress: Progress = print,
) -> Dict[str, Any]:
    progress("Local media: {0}".format(media))
    public: Dict[str, Any] = {
        "bvid": "local",
        "title": media.stem,
        "source_url": str(media),
        "owner": "",
        "duration_seconds": probe_duration_seconds(media),
    }
    job_dir = options.out_dir / safe_filename(media.stem)
    job_dir.mkdir(parents=True, exist_ok=True)
    wav_path = job_dir / "audio_16k_mono.wav"
    stem = output_stem(options.task)
    asr_path = job_dir / "{0}.asr.json".format(stem)
    markdown_path = job_dir / "{0}.md".format(stem)
    srt_path = job_dir / "{0}.srt".format(stem)
    summary_path = job_dir / "summary.{0}.json".format(options.task)

    write_json(job_dir / "metadata.json", public)
    expected = runtime_config(
        options.model,
        options.language,
        options.task,
        options.word_timestamps,
        options.initial_prompt,
        options.backend,
        options.diarize,
    )
    result = None if options.force else reusable_result(asr_path, expected)
    if result is None:
        progress("Normalizing audio to 16 kHz mono WAV")
        converter = normalize_audio(media, wav_path, force=options.force)
        progress("Running {0}: {1}".format(options.backend, options.model))
        result = transcribe(
            wav_path,
            options.model,
            options.language,
            options.task,
            options.word_timestamps,
            options.initial_prompt,
            options.backend,
            options.diarize,
        )
        result["_runtime"]["audio_converter"] = converter
        write_json(asr_path, result)
    else:
        progress("Reusing matching ASR result: {0}".format(asr_path))

    write_text(markdown_path, render_markdown(public, result))
    write_text(srt_path, render_srt(result))
    summary: Dict[str, Any] = {
        "bvid": public["bvid"],
        "title": public["title"],
        "owner": public.get("owner") or "",
        "duration_seconds": public.get("duration_seconds") or 0,
        "task": options.task,
        "language": options.language or "auto",
        "model": options.model,
        "backend": options.backend,
        "diarize": options.diarize,
        "outputs": {
            "metadata": str(job_dir / "metadata.json"),
            "asr_json": str(asr_path),
            "markdown": str(markdown_path),
            "srt": str(srt_path),
        },
    }
    write_json(summary_path, summary)

    if not options.keep_audio and wav_path.exists():
        wav_path.unlink()
        progress("Removed temporary WAV; original media file is always kept")
    progress("Done: {0}".format(markdown_path))
    return summary


def process_one(
    source: str,
    options: PipelineOptions,
    client: Optional[BilibiliClient] = None,
    progress: Progress = print,
) -> Dict[str, Any]:
    local_media = resolve_local_media(source)
    if local_media is not None:
        return process_local_file(local_media, options, progress=progress)
    client = client or BilibiliClient()
    progress("Fetching public metadata: {0}".format(source))
    metadata = client.fetch(source)
    public = public_metadata(metadata)
    job_dir = options.out_dir / "{0}_{1}".format(
        metadata["bvid"], safe_filename(str(metadata["title"]))
    )
    job_dir.mkdir(parents=True, exist_ok=True)
    media_path = job_dir / "source_audio.m4s"
    wav_path = job_dir / "audio_16k_mono.wav"
    stem = output_stem(options.task)
    asr_path = job_dir / "{0}.asr.json".format(stem)
    markdown_path = job_dir / "{0}.md".format(stem)
    srt_path = job_dir / "{0}.srt".format(stem)
    summary_path = job_dir / "summary.{0}.json".format(options.task)

    write_json(job_dir / "metadata.json", public)
    expected = runtime_config(
        options.model,
        options.language,
        options.task,
        options.word_timestamps,
        options.initial_prompt,
        options.backend,
        options.diarize,
    )
    result = None if options.force else reusable_result(asr_path, expected)
    if result is None:
        progress("Downloading audio: {0}".format(metadata["bvid"]))
        client.download_audio(
            metadata["_audio_urls"], media_path, metadata["source_url"], force=options.force
        )
        progress("Normalizing audio to 16 kHz mono WAV")
        converter = normalize_audio(media_path, wav_path, force=options.force)
        progress("Running {0}: {1}".format(options.backend, options.model))
        result = transcribe(
            wav_path,
            options.model,
            options.language,
            options.task,
            options.word_timestamps,
            options.initial_prompt,
            options.backend,
            options.diarize,
        )
        result["_runtime"]["audio_converter"] = converter
        write_json(asr_path, result)
    else:
        progress("Reusing matching ASR result: {0}".format(asr_path))

    write_text(markdown_path, render_markdown(public, result))
    write_text(srt_path, render_srt(result))
    summary: Dict[str, Any] = {
        "bvid": public["bvid"],
        "title": public["title"],
        "owner": public.get("owner") or "",
        "duration_seconds": public.get("duration_seconds") or 0,
        "task": options.task,
        "language": options.language or "auto",
        "model": options.model,
        "backend": options.backend,
        "diarize": options.diarize,
        "outputs": {
            "metadata": str(job_dir / "metadata.json"),
            "asr_json": str(asr_path),
            "markdown": str(markdown_path),
            "srt": str(srt_path),
        },
    }
    write_json(summary_path, summary)

    if not options.keep_audio:
        for path in (media_path, wav_path):
            if path.exists():
                path.unlink()
        progress("Removed temporary audio; use --keep-audio to retain it")
    progress("Done: {0}".format(markdown_path))
    return summary


def process_many(
    sources: Iterable[str],
    options: PipelineOptions,
    client: Optional[BilibiliClient] = None,
    progress: Progress = print,
) -> List[Dict[str, Any]]:
    options.out_dir.mkdir(parents=True, exist_ok=True)
    summaries: List[Dict[str, Any]] = []
    for index, source in enumerate(sources, start=1):
        progress("[{0}] {1}".format(index, source))
        summaries.append(process_one(source, options, client=client, progress=progress))
        write_json(options.out_dir / "manifest.json", summaries)
    return summaries
