import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bili_transcript.asr import runtime_config
from bili_transcript.asr_backends import resolve_model, transcribe_macwhisper
from bili_transcript.render import render_markdown, render_srt


class BackendTests(unittest.TestCase):
    def test_backend_defaults(self):
        self.assertEqual(resolve_model("macwhisper"), "default")
        self.assertEqual(resolve_model("whisperx"), "large-v3")
        self.assertEqual(resolve_model("whisperx", "custom"), "custom")

    @patch("bili_transcript.asr_backends.shutil.which", return_value="/usr/local/bin/mw")
    @patch("bili_transcript.asr_backends.subprocess.run")
    def test_macwhisper_json_is_normalized(self, run, which):
        payload = {
            "text": "Hello",
            "segments": [{
                "start": 1500, "end": 2750, "text": "Hello", "speaker": "Speaker 1",
                "words": [{"text": "Hello", "start": 1500, "end": 2500}],
            }],
        }
        run.return_value.stdout = json.dumps(payload)
        run.return_value.stderr = ""
        run.return_value.returncode = 0
        config = runtime_config(
            "default", "en", "transcribe", True, None, "macwhisper", True
        )
        result = transcribe_macwhisper(Path("interview.wav"), config)
        segment = result["segments"][0]
        self.assertEqual(segment["start"], 1.5)
        self.assertEqual(segment["end"], 2.75)
        self.assertEqual(segment["words"][0]["start"], 1.5)
        self.assertEqual(segment["speaker"], "Speaker 1")
        self.assertIn("--speakers", run.call_args.args[0])
        self.assertEqual(result["_runtime"]["backend"], "macwhisper")

    def test_speakers_survive_public_renderers(self):
        result = {
            "segments": [{"start": 0, "end": 1, "text": "Hello", "speaker": "Speaker 1"}],
            "_runtime": {"task": "transcribe", "model": "m", "language": "en"},
        }
        metadata = {"title": "T", "source_url": "file", "bvid": "local"}
        self.assertIn("Speaker 1: Hello", render_markdown(metadata, result))
        self.assertIn("Speaker 1: Hello", render_srt(result))

    @patch("bili_transcript.asr_backends.shutil.which", return_value=None)
    def test_missing_macwhisper_has_actionable_error(self, which):
        config = runtime_config(
            "default", "zh", "transcribe", False, None, "macwhisper", False
        )
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RuntimeError, "Settings > Advanced"):
                transcribe_macwhisper(Path(directory) / "a.wav", config)


if __name__ == "__main__":
    unittest.main()



from bili_transcript import __version__
from bili_transcript.asr import reusable_result
from bili_transcript.asr_backends import (
    _find_cli,
    backend_available,
    transcribe_whisperx,
)
from bili_transcript.cli import run_doctor


class RuntimeAndBackendContractTests(unittest.TestCase):
    def test_package_version_matches_pyproject(self):
        root = Path(__file__).resolve().parents[1]
        match = re.search(r'^version\s*=\s*"([^"]+)"', (root / "pyproject.toml").read_text(), re.M)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), __version__)

    @patch("bili_transcript.asr_backends._find_cli", return_value="/venv/bin/whisperx")
    @patch("bili_transcript.asr_backends.subprocess.run")
    def test_whisperx_command_and_seconds_normalization(self, run, _find):
        def fake_run(cmd, **kwargs):
            out_dir = Path(cmd[cmd.index("--output_dir") + 1])
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "interview.json").write_text(json.dumps({
                "segments": [{
                    "start": 0.5, "end": 1.25, "text": "Hi", "speaker": "SPEAKER_00",
                    "words": [{"text": "Hi", "start": 0.5, "end": 1.2, "speaker": "SPEAKER_00"}],
                }],
            }), encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        run.side_effect = fake_run
        config = runtime_config("large-v3", None, "transcribe", False, "Names", "whisperx", True)
        result = transcribe_whisperx(Path("/tmp/interview.wav"), config)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "/venv/bin/whisperx")
        self.assertIn("--no_align", cmd)
        self.assertIn("--diarize", cmd)
        self.assertIn("--initial_prompt", cmd)
        self.assertNotIn("--language", cmd)
        seg = result["segments"][0]
        self.assertAlmostEqual(seg["start"], 0.5)
        self.assertAlmostEqual(seg["end"], 1.25)
        self.assertAlmostEqual(seg["words"][0]["end"], 1.2)
        self.assertEqual(seg["speaker"], "SPEAKER_00")
        self.assertEqual(result["_runtime"]["backend"], "whisperx")

    @patch("bili_transcript.asr_backends._find_cli", return_value="/venv/bin/whisperx")
    @patch("bili_transcript.asr_backends.subprocess.run")
    def test_whisperx_missing_output_raises_and_keeps_language(self, run, _find):
        run.return_value = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        config = runtime_config("large-v3", "zh", "transcribe", True, None, "whisperx", False)
        with self.assertRaisesRegex(RuntimeError, "without writing"):
            transcribe_whisperx(Path("interview.wav"), config)
        cmd = run.call_args.args[0]
        self.assertIn("--language", cmd)
        self.assertIn("zh", cmd)
        self.assertNotIn("--no_align", cmd)
        self.assertNotIn("--diarize", cmd)

    def test_sibling_executable_discovery_without_venv_on_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "whisperx"
            exe.write_text("#!/bin/sh\n", encoding="utf-8")
            exe.chmod(0o755)
            with patch.dict(os.environ, {}, clear=True), \
                    patch("bili_transcript.asr_backends.sys.executable", str(Path(tmp) / "python")), \
                    patch("bili_transcript.asr_backends.shutil.which", return_value=None):
                self.assertEqual(_find_cli("BILI_WHISPERX_CLI", "whisperx"), str(exe.resolve()))
                self.assertTrue(backend_available("whisperx"))
            with patch.dict(os.environ, {"BILI_WHISPERX_CLI": "/opt/custom/whisperx"}, clear=True), \
                    patch("bili_transcript.asr_backends.shutil.which", side_effect=lambda c: c if c == "/opt/custom/whisperx" else None):
                self.assertEqual(_find_cli("BILI_WHISPERX_CLI", "whisperx"), "/opt/custom/whisperx")

    def test_cache_fingerprint_separates_backend_and_diarization(self):
        mlx_cfg = runtime_config("m", "zh", "transcribe", False, None, "mlx-whisper", False)
        wx_cfg = runtime_config("large-v3", "zh", "transcribe", False, None, "whisperx", False)
        di_cfg = runtime_config("m", "zh", "transcribe", False, None, "mlx-whisper", True)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "asr.json"
            p.write_text(json.dumps({"segments": [], "_runtime": mlx_cfg}), encoding="utf-8")
            self.assertIsNotNone(reusable_result(p, mlx_cfg))
            self.assertIsNone(reusable_result(p, wx_cfg))
            self.assertIsNone(reusable_result(p, di_cfg))

    @patch("bili_transcript.cli.converter_status")
    @patch("bili_transcript.cli.backend_available")
    def test_doctor_requires_python_converter_and_any_backend(self, backend_ok, conv):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            conv.return_value = (True, "ffmpeg")
            backend_ok.side_effect = lambda name: name == "whisperx"
            self.assertEqual(run_doctor(), 0)
            conv.return_value = (False, "missing")
            self.assertEqual(run_doctor(), 1)
            conv.return_value = (True, "ffmpeg")
            backend_ok.side_effect = None
            backend_ok.return_value = False
            self.assertEqual(run_doctor(), 1)
            with patch.object(sys, "version_info", (3, 8, 0)):
                self.assertEqual(run_doctor(), 1)
