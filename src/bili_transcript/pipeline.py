"""End-to-end, resumable Bilibili transcription pipeline."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from .asr import DEFAULT_MODEL, reusable_result, runtime_config, transcribe
from .audio import normalize_audio
from .bilibili import BilibiliClient, public_metadata, safe_filename
from .render import render_markdown, render_srt


Progress = Callable[[str], None]


@dataclass
class PipelineOptions:
    out_dir: Path
    model: str = DEFAULT_MODEL
    language: Optional[str] = "zh"
    task: str = "transcribe"
    word_timestamps: bool = False
    initial_prompt: Optional[str] = None
    keep_audio: bool = False
    force: bool = False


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


def process_one(
    source: str,
    options: PipelineOptions,
    client: Optional[BilibiliClient] = None,
    progress: Progress = print,
) -> Dict[str, Any]:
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
    )
    result = None if options.force else reusable_result(asr_path, expected)
    if result is None:
        progress("Downloading audio: {0}".format(metadata["bvid"]))
        client.download_audio(
            metadata["_audio_urls"], media_path, metadata["source_url"], force=options.force
        )
        progress("Normalizing audio to 16 kHz mono WAV")
        converter = normalize_audio(media_path, wav_path, force=options.force)
        progress("Running MLX Whisper: {0}".format(options.model))
        result = transcribe(
            wav_path,
            options.model,
            options.language,
            options.task,
            options.word_timestamps,
            options.initial_prompt,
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
