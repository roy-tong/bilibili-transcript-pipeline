"""Command-line interface for Bilibili Transcript Pipeline."""

import argparse
import json
import platform
import sys
from pathlib import Path
from typing import Iterable, List, Optional

from . import __version__
from .asr import mlx_available
from .asr_backends import BACKENDS, backend_available
from .audio import converter_status
from .demo import run_demo
from .pipeline import PipelineOptions, process_many


def add_pipeline_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out-dir", default="bili-transcripts", help="output directory")
    parser.add_argument("--model", default=None, help="backend model or local path (backend default when omitted)")
    parser.add_argument("--backend", choices=BACKENDS, default="mlx-whisper")
    parser.add_argument("--diarize", action="store_true", help="label speakers with MacWhisper or WhisperX")
    parser.add_argument("--language", default="zh", help="source language code, or auto")
    parser.add_argument(
        "--task", choices=("transcribe", "translate"), default="transcribe"
    )
    parser.add_argument("--word-timestamps", action="store_true")
    parser.add_argument("--initial-prompt", default=None)
    parser.add_argument("--keep-audio", action="store_true")
    parser.add_argument("--force", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bili-transcript",
        description="Turn public Bilibili videos into timestamped Markdown, SRT, and JSON.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    transcribe_parser = subparsers.add_parser(
        "transcribe", help="process one or more URLs/BV ids/local media files"
    )
    transcribe_parser.add_argument(
        "sources", nargs="+", help="Bilibili URLs/BV ids, or paths to local audio/video files"
    )
    add_pipeline_options(transcribe_parser)

    batch_parser = subparsers.add_parser("batch", help="read URLs/BV ids from a text file")
    batch_parser.add_argument("input_file")
    add_pipeline_options(batch_parser)

    subparsers.add_parser("doctor", help="check runtime dependencies")
    demo_parser = subparsers.add_parser(
        "demo", help="write Markdown, SRT, JSON, and manifest outputs without network or ASR"
    )
    demo_parser.add_argument("--out-dir", default="bili-transcript-demo")
    subparsers.add_parser("capabilities", help="show the machine-readable runtime contract")
    return parser


def read_sources(path: Path) -> List[str]:
    values: List[str] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#"):
            values.append(line)
    if not values:
        raise ValueError("No Bilibili URLs or BV ids found in {0}".format(path))
    return values


def run_doctor() -> int:
    converter_ok, converter = converter_status()
    checks = [
        (sys.version_info >= (3, 9), "Python", platform.python_version()),
        (converter_ok, "Audio converter", converter),
    ]
    for ok, name, detail in checks:
        print("{0} {1}: {2}".format("[OK]" if ok else "[MISSING]", name, detail))
    available = []
    for backend in BACKENDS:
        ready = backend_available(backend)
        if ready:
            available.append(backend)
        print("{0} ASR backend {1}: {2}".format(
            "[OK]" if ready else "[MISSING]", backend, "available" if ready else "missing"
        ))
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        print("[NOTE] The MLX backend is intended for Apple Silicon macOS.")
    return 0 if all(item[0] for item in checks) and bool(available) else 1


def capabilities() -> dict:
    converter_ok, converter = converter_status()
    return {
        "product": "bilibili-transcript-pipeline",
        "version": __version__,
        "interfaces": ["cli", "agent-skill"],
        "commands": ["demo", "doctor", "transcribe", "batch"],
        "first_success": {
            "command": "bili-transcript demo --out-dir bili-transcript-demo",
            "network_required": False,
            "asr_required": False,
            "outputs": ["markdown", "srt", "json", "manifest"],
        },
        "live_transcription": {
            "network_required": True,
            "platform": "Apple Silicon macOS",
            "backend": "mlx-whisper",
            "converter_ready": converter_ok,
            "converter": converter,
            "asr_ready": mlx_available(),
        },
        "asr_backends": {
            backend: {"available": backend_available(backend)} for backend in BACKENDS
        },
        "local_media": {
            "description": "transcribe also accepts local audio/video file paths (m4a, mp3, wav, mp4, mov, aac, flac, ogg, webm)",
            "network_required": False,
            "source_file_always_kept": True,
        },
    }


def normalized_language(value: str) -> Optional[str]:
    return None if value.strip().lower() == "auto" else value.strip()


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "doctor":
        return run_doctor()
    if args.command == "capabilities":
        print(json.dumps(capabilities(), ensure_ascii=False, indent=2))
        return 0
    if args.command == "demo":
        print(json.dumps(run_demo(Path(args.out_dir)), ensure_ascii=False, indent=2))
        return 0
    try:
        sources = args.sources if args.command == "transcribe" else read_sources(Path(args.input_file))
        options = PipelineOptions(
            out_dir=Path(args.out_dir),
            model=args.model,
            language=normalized_language(args.language),
            task=args.task,
            word_timestamps=args.word_timestamps,
            initial_prompt=args.initial_prompt,
            keep_audio=args.keep_audio,
            force=args.force,
            backend=args.backend,
            diarize=args.diarize,
        )
        summaries = process_many(sources, options)
        print(json.dumps({"video_count": len(summaries), "outputs": summaries}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print("error: {0}".format(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
