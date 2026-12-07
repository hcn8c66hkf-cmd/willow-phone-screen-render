import importlib
import json
import os
import unittest
from unittest.mock import patch


os.environ.setdefault("PHONE_UPLOAD_TOKEN", "upload-test-token")
os.environ.setdefault("PHONE_MCP_TOKEN", "mcp-test-token")
os.environ.setdefault("BARK_PUSH_URL", "https://api.day.app/test-device-key")
os.environ.setdefault("PHONE_SCREEN_SHORTCUT_NAME", "给哥哥看一眼")

server = importlib.import_module("server")


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self, _limit):
        return b'{"code":200}'


class BarkLinkTests(unittest.TestCase):
    @patch("server.urllib.request.urlopen", return_value=FakeResponse())
    def test_notification_opens_named_shortcut_after_tap(self, mocked_urlopen):
        result = server.send_bark_notification()

        request = mocked_urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(
            payload["url"],
            "shortcuts://run-shortcut?name=%E7%BB%99%E5%93%A5%E5%93%A5%E7%9C%8B%E4%B8%80%E7%9C%BC",
        )
        self.assertNotIn("action", payload)
        self.assertTrue(result["consent_required"])
        self.assertEqual(result["shortcut_name"], "给哥哥看一眼")


if __name__ == "__main__":
    unittest.main()
