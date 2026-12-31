"""Transcript renderers."""

from typing import Any, Dict, Iterable, List


def format_clock(seconds: float, decimal_mark: str = ".") -> str:
    milliseconds = max(0, int(round(float(seconds or 0) * 1000)))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return "{0:02d}:{1:02d}:{2:02d}{3}{4:03d}".format(
        hours, minutes, secs, decimal_mark, millis
    )


def clean_segments(result: Dict[str, Any]) -> Iterable[Dict[str, Any]]:
    for segment in result.get("segments") or []:
        text = str(segment.get("text") or "").strip()
        if not text:
            continue
        start = max(0.0, float(segment.get("start") or 0))
        end = max(start + 0.001, float(segment.get("end") or start))
        item = {"start": start, "end": end, "text": text}
        if segment.get("speaker"):
            item["speaker"] = str(segment["speaker"])
        yield item


def render_markdown(metadata: Dict[str, Any], result: Dict[str, Any]) -> str:
    runtime = result.get("_runtime") or {}
    is_translation = runtime.get("task") == "translate"
    document_type = "English translation" if is_translation else "Transcript"
    lines: List[str] = [
        "# {0}: {1}".format(document_type, metadata["title"]),
        "",
        "- Source: {0}".format(metadata["source_url"]),
        "- BV id: {0}".format(metadata["bvid"]),
        "- Creator: {0}".format(metadata.get("owner") or ""),
        "- Duration: {0}".format(format_clock(metadata.get("duration_seconds") or 0)),
        "- Model: {0}".format(runtime.get("model") or ""),
        "- Mode: {0}; source language: {1}".format(
            runtime.get("task") or "transcribe", runtime.get("language") or "auto"
        ),
        "",
        "> Machine-generated research material. Verify names, numbers, and key quotations against the source before publishing.",
        "",
        "## Timestamped text",
        "",
    ]
    for segment in clean_segments(result):
        speaker = "{0}: ".format(segment["speaker"]) if segment.get("speaker") else ""
        lines.append(
            "[{0} --> {1}] {2}{3}".format(
                format_clock(segment["start"]),
                format_clock(segment["end"]),
                speaker,
                segment["text"],
            )
        )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_srt(result: Dict[str, Any]) -> str:
    lines: List[str] = []
    for index, segment in enumerate(clean_segments(result), start=1):
        lines.extend(
            [
                str(index),
                "{0} --> {1}".format(
                    format_clock(segment["start"], decimal_mark=","),
                    format_clock(segment["end"], decimal_mark=","),
                ),
                ("{0}: {1}".format(segment["speaker"], segment["text"])
                 if segment.get("speaker") else segment["text"]),
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"
