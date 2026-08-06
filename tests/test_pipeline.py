import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bili_transcript.pipeline import PipelineOptions, process_one


class FakeClient:
    def fetch(self, source):
        return {
            "source_url": "https://www.bilibili.com/video/BV1AbCdEf123",
            "bvid": "BV1AbCdEf123",
            "aid": 1,
            "cid": 2,
            "title": "Demo/video",
            "owner": "Creator",
            "duration_seconds": 3.0,
            "audio_id": 30280,
            "audio_bandwidth": 1000,
            "_audio_urls": ["https://media.example/audio"],
        }

    def download_audio(self, urls, target, referer, force=False):
        target.write_bytes(b"0" * (65 * 1024))


class PipelineTests(unittest.TestCase):
    @patch("bili_transcript.pipeline.transcribe")
    @patch("bili_transcript.pipeline.normalize_audio")
    def test_pipeline_writes_public_outputs_and_removes_audio(self, normalize, transcribe):
        def fake_normalize(source, target, force=False):
            target.write_bytes(b"0" * (65 * 1024))
            return "fake"

        normalize.side_effect = fake_normalize
        transcribe.return_value = {
            "segments": [{"start": 0, "end": 1, "text": "Hello"}],
            "_runtime": {
                "backend": "mlx-whisper",
                "model": "model",
                "language": "zh",
                "task": "transcribe",
                "condition_on_previous_text": False,
                "word_timestamps": False,
                "initial_prompt": "",
                "hallucination_silence_threshold": None,
                "elapsed_seconds": 1.0,
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            options = PipelineOptions(out_dir=Path(directory), model="model")
            summary = process_one("BV1AbCdEf123", options, client=FakeClient(), progress=lambda _: None)
            job = Path(directory) / "BV1AbCdEf123_Demo_video"
            metadata = json.loads((job / "metadata.json").read_text())
            self.assertNotIn("_audio_urls", metadata)
            self.assertTrue((job / "transcript.md").exists())
            self.assertTrue((job / "transcript.srt").exists())
            self.assertFalse((job / "source_audio.m4s").exists())
            self.assertFalse((job / "audio_16k_mono.wav").exists())
            self.assertEqual(summary["bvid"], "BV1AbCdEf123")


if __name__ == "__main__":
    unittest.main()
