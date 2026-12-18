"""Model client safety checks, offline.  Run: python3 -m unittest discover -s marathi_roundtable/tests"""
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import models  # noqa: E402

SECRET = "PRIVATE-MARKER-123"


def http_error(code):
    return urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(json.dumps({"error": SECRET}).encode()))


class Errors(unittest.TestCase):
    def test_http_error_records_status_not_body(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(402)):
            with self.assertRaises(RuntimeError) as cm:
                models._post("https://x", {}, {"Authorization": "Bearer k"})
        self.assertEqual(str(cm.exception), "HTTP 402 (out of credits)")
        self.assertNotIn(SECRET, str(cm.exception))

    def test_complete_failure_message_has_no_body(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(500)), \
                mock.patch.dict("os.environ", {"OPENAI_API_KEY": "k"}), mock.patch("time.sleep"):
            with self.assertRaises(RuntimeError) as cm:
                models.complete("gpt", "s", "u", attempts=2)
        self.assertEqual(str(cm.exception), "gpt: HTTP 500 (server error)")

    def test_credentials_are_not_forwarded_on_redirect(self):
        seen = {}

        def fake(req, timeout):
            seen["unredirected"] = dict(req.unredirected_hdrs)
            seen["headers"] = dict(req.headers)
            raise http_error(400)
        with mock.patch("urllib.request.urlopen", side_effect=fake):
            with self.assertRaises(RuntimeError):
                models._post("https://x", {}, {"Authorization": "Bearer k"})
        self.assertIn("Authorization", seen["unredirected"])
        self.assertNotIn("Authorization", seen["headers"])

    def test_openai_request_is_not_stored(self):
        bodies = []
        with mock.patch.object(models, "_post", side_effect=lambda u, b, h: bodies.append(b) or {"output_text": "x"}), \
                mock.patch.dict("os.environ", {"OPENAI_API_KEY": "k"}):
            models._openai("m", "s", "u", 10)
        self.assertIs(bodies[0]["store"], False)


if __name__ == "__main__":
    unittest.main()
