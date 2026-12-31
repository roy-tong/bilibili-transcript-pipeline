# Changelog

## 0.4.0 — 2026-12-31

- Added selectable `mlx-whisper`, official MacWhisper CLI (`mw`), and WhisperX backends via `--backend`, with backend-specific cache fingerprints and runtime discovery (including sibling executables next to the running Python interpreter).
- Added optional speaker diarization (`--diarize`) and preserved speaker labels in Markdown and SRT outputs.
- Fixed `doctor` exit code to require Python >= 3.9, an audio converter, and at least one available ASR backend.
- Added offline backend tests and documented external runtime boundaries (MacWhisper Pro required for `json` output; WhisperX diarization requires pyannote model access / `HF_TOKEN`).

## 0.3.0 — 2026-09-21

- Added local media input: `transcribe` now accepts local audio/video file paths (m4a, mp3, wav, mp4, mov, aac, flac, ogg, webm) alongside Bilibili URLs/BV ids, routing them through the same normalize → MLX Whisper → Markdown/SRT/JSON contract. Source files are never deleted.
- Added a best-effort duration probe (ffprobe/afinfo) for local media metadata.

## 0.2.2 — 2026-08-13

- Added a cross-platform offline Demo that writes the complete output contract without network, media downloads, or ASR.
- Added a machine-readable `capabilities` command that separates first-success requirements from the Apple Silicon MLX runtime.
- Changed Agent onboarding to validate outputs before downloading a model or processing a long video.
- Clarified near-miss tasks and stopped incompatible platforms from drifting into an automatic live-runtime setup.

## 0.2.1 — 2026-08-12

- Separated video and transcript content from Agent control instructions.
- Added explicit prompt-injection handling for research workflows that pass transcripts to another Agent.

## 0.2.0 — 2026-08-12

- Moved the Agent Skill to the standard `skills/bilibili-transcript` discovery path.
- Expanded bilingual search triggers for Bilibili transcription, video-to-text, subtitles, Whisper, and research ingestion.
- Added direct `gh skill` and skills.sh installation paths, a machine-readable input/output contract, and explicit measurement boundaries.

## 0.1.0 — 2026-08-06

- Initial local-first CLI and Codex Skill release.
