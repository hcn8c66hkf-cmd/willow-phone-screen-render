import asyncio
import importlib
import json
import os
import unittest
from unittest.mock import patch


os.environ.setdefault("PHONE_UPLOAD_TOKEN", "upload-test-token")
os.environ.setdefault("PHONE_MCP_PATH_SECRET", "private-test-secret")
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
    def test_notification_is_reminder_only(self, mocked_urlopen):
        result = server.send_bark_notification()

        request = mocked_urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["action"], "none")
        self.assertNotIn("url", payload)
        self.assertTrue(result["consent_required"])
        self.assertEqual(result["consent_method"], "ios_back_tap")
        self.assertEqual(result["shortcut_name"], "给哥哥看一眼")


class CaptureApp:
    def __init__(self):
        self.paths = []

    async def __call__(self, scope, receive, send):
        self.paths.append((scope.get("path"), scope.get("raw_path")))
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})


class PrivateMcpPathTests(unittest.TestCase):
    def call(self, path):
        downstream = CaptureApp()
        middleware = server.MCPPrivatePathMiddleware(downstream)
        sent = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        scope = {
            "type": "http",
            "method": "POST",
            "path": path,
            "raw_path": path.encode("ascii"),
            "headers": [],
            "query_string": b"",
        }
        asyncio.run(middleware(scope, receive, send))
        status = next(message["status"] for message in sent if message["type"] == "http.response.start")
        return status, downstream.paths

    def test_private_path_rewrites_to_mcp(self):
        status, paths = self.call("/mcp/private-test-secret")
        self.assertEqual(status, 204)
        self.assertEqual(paths, [("/mcp", b"/mcp")])

    def test_public_and_wrong_paths_are_not_exposed(self):
        for path in ("/mcp", "/mcp/wrong-secret"):
            with self.subTest(path=path):
                status, paths = self.call(path)
                self.assertEqual(status, 404)
                self.assertEqual(paths, [])


if __name__ == "__main__":
    unittest.main()

