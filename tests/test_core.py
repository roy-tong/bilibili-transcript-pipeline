import json
import tempfile
import unittest
from pathlib import Path

from bili_transcript.asr import reusable_result, runtime_config
from bili_transcript.bilibili import extract_bvid, public_metadata, safe_filename
from bili_transcript.cli import capabilities, normalized_language, read_sources
from bili_transcript.demo import run_demo
from bili_transcript.render import format_clock, render_srt


class CoreTests(unittest.TestCase):
    def test_extract_bvid_from_url_and_identifier(self):
        self.assertEqual(extract_bvid("BV1AbCdEf123"), "BV1AbCdEf123")
        self.assertEqual(
            extract_bvid("https://www.bilibili.com/video/BV1AbCdEf123/?p=1"),
            "BV1AbCdEf123",
        )

    def test_extract_bvid_rejects_invalid_input(self):
        with self.assertRaises(ValueError):
            extract_bvid("https://example.com/video/123")

    def test_safe_filename(self):
        self.assertEqual(safe_filename('  A/B:  "test"  '), "A_B_ _test")

    def test_public_metadata_removes_signed_urls(self):
        value = public_metadata({"bvid": "BV1", "_audio_urls": ["signed"], "title": "Title"})
        self.assertEqual(value, {"bvid": "BV1", "title": "Title"})

    def test_format_clock_and_srt(self):
        self.assertEqual(format_clock(3661.234), "01:01:01.234")
        srt = render_srt(
            {"segments": [{"start": 1.2, "end": 2.345, "text": " hello "}]}
        )
        self.assertEqual(srt, "1\n00:00:01,200 --> 00:00:02,345\nhello\n")

    def test_read_sources_ignores_comments(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "urls.txt"
            path.write_text("# note\n\nBV1AbCdEf123\n https://bilibili.com/video/BV2AbCdEf123 \n")
            self.assertEqual(
                read_sources(path),
                ["BV1AbCdEf123", "https://bilibili.com/video/BV2AbCdEf123"],
            )

    def test_auto_language(self):
        self.assertIsNone(normalized_language("auto"))
        self.assertEqual(normalized_language("zh"), "zh")

    def test_reusable_result_requires_matching_config(self):
        expected = runtime_config("model", "zh", "transcribe", False, None)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "asr.json"
            path.write_text(json.dumps({"segments": [], "_runtime": expected}))
            self.assertIsNotNone(reusable_result(path, expected))
            changed = dict(expected, task="translate")
            self.assertIsNone(reusable_result(path, changed))

    def test_offline_demo_writes_the_public_output_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run_demo(Path(directory))
            for path in result["outputs"].values():
                self.assertTrue(Path(path).is_file(), path)
            manifest = json.loads(Path(result["outputs"]["manifest"]).read_text())
        self.assertFalse(result["network_used"])
        self.assertFalse(result["asr_used"])
        self.assertEqual(1, len(manifest))

    def test_capabilities_separates_demo_from_live_runtime(self):
        result = capabilities()
        self.assertFalse(result["first_success"]["network_required"])
        self.assertEqual("Apple Silicon macOS", result["live_transcription"]["platform"])


if __name__ == "__main__":
    unittest.main()
