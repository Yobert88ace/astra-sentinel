import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fish_voice


class FakeResponse:
    status = 200

    class Headers:
        def get_content_type(self):
            return "audio/mpeg"

    headers = Headers()

    def __init__(self, payload=b"ID3" + b"\x00" * 256):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return self.payload[:limit]


class VoiceTests(unittest.TestCase):
    def setUp(self):
        fish_environment = mock.patch.dict(os.environ, {"FISH_MODEL": "s3-pro-free"})
        fish_environment.start()
        self.addCleanup(fish_environment.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.event = self.root / "event.json"
        self.event.write_text(json.dumps({"event_id": "demo-1", "voice_script": "号外号外，这是虚构测试。"}), encoding="utf-8")
        self.output = self.root / "voice.mp3"

    def run_main(self, *extra):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = fish_voice.main(["--event", str(self.event), "--output", str(self.output), *extra])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_preview_never_opens_network(self):
        with mock.patch.object(fish_voice.urllib.request, "build_opener", side_effect=AssertionError("network")):
            code, stdout, stderr = self.run_main()
        self.assertEqual(code, 0)
        self.assertFalse(self.output.exists())
        self.assertEqual(json.loads(stdout)["status"], "preview")
        self.assertFalse(stderr)

    def test_send_requires_credentials(self):
        with mock.patch.dict(os.environ, {"FISH_API_KEY": "", "FISH_REFERENCE_ID": ""}):
            code, _, stderr = self.run_main("--send")
        self.assertEqual(code, 2)
        self.assertIn("FISH_API_KEY", stderr)
        self.assertFalse(self.output.exists())

    def test_send_uses_documented_endpoint_and_exclusive_write(self):
        class FakeOpener:
            def open(self, request, timeout):
                self.request = request
                self.timeout = timeout
                return FakeResponse()

        opener = FakeOpener()
        with mock.patch.dict(os.environ, {"FISH_API_KEY": "secret_key_123456", "FISH_REFERENCE_ID": "abcd1234", "FISH_MODEL": "s3-pro-free"}):
            with mock.patch.object(fish_voice.urllib.request, "build_opener", return_value=opener):
                code, stdout, _ = self.run_main("--send")
                second, _, _ = self.run_main("--send")
        self.assertEqual(code, 0)
        self.assertEqual(second, 2)
        self.assertTrue(self.output.read_bytes().startswith(b"ID3"))
        self.assertEqual(opener.request.full_url, fish_voice.ENDPOINT)
        self.assertEqual(opener.request.get_method(), "POST")
        self.assertEqual(json.loads(opener.request.data)["reference_id"], "abcd1234")
        self.assertEqual(opener.request.get_header("Model"), "s3-pro-free")
        self.assertNotIn("secret_key_123456", stdout)

    def test_paid_model_requires_extra_opt_in(self):
        with mock.patch.dict(os.environ, {"FISH_MODEL": "s3-pro"}):
            code, _, error = self.run_main("--send")
        self.assertEqual(code, 2)
        self.assertIn("--allow-paid-model", error)

    def test_invalid_audio_is_not_saved(self):
        class FakeOpener:
            def open(self, request, timeout):
                return FakeResponse(b"{" + b"x" * 256)

        with mock.patch.dict(os.environ, {"FISH_API_KEY": "secret_key_123456", "FISH_REFERENCE_ID": "abcd1234"}):
            with mock.patch.object(fish_voice.urllib.request, "build_opener", return_value=FakeOpener()):
                code, _, _ = self.run_main("--send")
        self.assertEqual(code, 2)
        self.assertFalse(self.output.exists())

    def test_redirect_is_rejected(self):
        with self.assertRaises(fish_voice.VoiceError):
            fish_voice.NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://example.com")


if __name__ == "__main__":
    unittest.main()
