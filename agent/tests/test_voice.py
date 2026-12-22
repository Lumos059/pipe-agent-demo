import unittest
from unittest.mock import patch

from app import voice


class VoiceTtsTests(unittest.TestCase):
    def setUp(self):
        self.settings = patch.multiple(voice, KEY="test-key", BASE="https://tts.example/v1", LAST_ERROR="")
        self.settings.start()
        self.addCleanup(self.settings.stop)

    @patch("app.voice.httpx.post")
    def test_tts_rejects_empty_audio_response(self, post):
        post.return_value.status_code = 200
        post.return_value.headers = {"content-type": "audio/wav"}
        post.return_value.content = b""

        self.assertIsNone(voice.tts("test"))
        self.assertEqual(voice.LAST_ERROR, "TTS returned an empty audio response")

    @patch("app.voice.httpx.post")
    def test_tts_rejects_non_audio_response(self, post):
        post.return_value.status_code = 200
        post.return_value.headers = {"content-type": "application/json"}
        post.return_value.content = b'{"error":"unavailable"}'

        self.assertIsNone(voice.tts("test"))
        self.assertIn("non-audio content", voice.LAST_ERROR)

    @patch("app.voice.httpx.post")
    def test_tts_accepts_audio_response(self, post):
        post.return_value.status_code = 200
        post.return_value.headers = {"content-type": "audio/wav"}
        post.return_value.content = b"RIFF-audio"

        self.assertEqual(voice.tts("test"), b"RIFF-audio")
        self.assertEqual(voice.LAST_ERROR, "")


if __name__ == "__main__":
    unittest.main()
