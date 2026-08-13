"""Offline first-success fixture for the transcript output contract."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from .pipeline import write_json, write_text
from .render import render_markdown, render_srt


METADATA: Dict[str, Any] = {
    "source_url": "https://www.bilibili.com/video/BV1DemoLocal1",
    "bvid": "BV1DemoLocal1",
    "title": "Offline output-contract demo",
    "owner": "Local fixture",
    "duration_seconds": 18.4,
}

ASR_RESULT: Dict[str, Any] = {
    "segments": [
        {"start": 0.0, "end": 5.2, "text": "This is a local fixture for the transcript pipeline."},
        {"start": 5.2, "end": 11.6, "text": "It verifies Markdown, SRT, JSON, and manifest outputs."},
        {"start": 11.6, "end": 18.4, "text": "It does not download a video or test speech recognition quality."},
    ],
    "_runtime": {
        "backend": "offline-fixture",
        "model": "none",
        "language": "en",
        "task": "transcribe",
        "condition_on_previous_text": False,
        "word_timestamps": False,
        "initial_prompt": "",
        "hallucination_silence_threshold": None,
        "elapsed_seconds": 0.0,
    },
}


def run_demo(output_dir: Path) -> Dict[str, Any]:
    root = output_dir.resolve()
    job = root / "BV1DemoLocal1_Offline_output-contract_demo"
    metadata_path = job / "metadata.json"
    asr_path = job / "transcript.asr.json"
    markdown_path = job / "transcript.md"
    srt_path = job / "transcript.srt"
    summary_path = job / "summary.transcribe.json"
    manifest_path = root / "manifest.json"

    write_json(metadata_path, METADATA)
    write_json(asr_path, ASR_RESULT)
    write_text(markdown_path, render_markdown(METADATA, ASR_RESULT))
    write_text(srt_path, render_srt(ASR_RESULT))
    summary = {
        "status": "success",
        "mode": "offline_fixture",
        "network_used": False,
        "asr_used": False,
        "bvid": METADATA["bvid"],
        "title": METADATA["title"],
        "outputs": {
            "metadata": str(metadata_path),
            "asr_json": str(asr_path),
            "markdown": str(markdown_path),
            "srt": str(srt_path),
        },
    }
    write_json(summary_path, summary)
    write_json(manifest_path, [summary])
    return {
        **summary,
        "outputs": {**summary["outputs"], "summary": str(summary_path), "manifest": str(manifest_path)},
        "next_action": "Run doctor before a real public-video transcription.",
    }
