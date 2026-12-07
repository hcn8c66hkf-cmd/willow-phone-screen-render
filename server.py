from __future__ import annotations

import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from mcp.server.fastmcp import FastMCP, Image
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from image_store import ScreenStore


VERSION = "0.2.0"
UPLOAD_TOKEN = os.environ["PHONE_UPLOAD_TOKEN"].strip()
MCP_TOKEN = os.environ["PHONE_MCP_TOKEN"].strip()
BARK_PUSH_URL = os.getenv("BARK_PUSH_URL", "").strip()
DATA_DIR = Path(os.getenv("PHONE_SCREEN_DATA_DIR", "/tmp/willow-phone-screen"))
TIMEZONE = os.getenv("PHONE_SCREEN_TIMEZONE", "Asia/Shanghai")
SHORTCUT_NAME = os.getenv("PHONE_SCREEN_SHORTCUT_NAME", "给哥哥看一眼").strip()

if not UPLOAD_TOKEN or not MCP_TOKEN:
    raise RuntimeError("PHONE_UPLOAD_TOKEN and PHONE_MCP_TOKEN must not be empty")
if not SHORTCUT_NAME:
    raise RuntimeError("PHONE_SCREEN_SHORTCUT_NAME must not be empty")

store = ScreenStore(DATA_DIR, TIMEZONE)
mcp = FastMCP(
    "Willow Phone Screen",
    instructions=(
        "Consent-gated, ephemeral iPhone screenshots. Call get_screen_status first. "
        "Use request_screenshot only when Willow has asked for or clearly allowed a fresh screenshot. "
        "After upload, call get_latest_screen once for a compact preview. If one area is unreadable, "
        "call get_screen_crop for only top, middle, or bottom. Never request multiple crops speculatively."
    ),
    host="0.0.0.0",
    port=int(os.getenv("PORT", "10000")),
    stateless_http=True,
)


def bearer_matches(request: Request, token: str) -> bool:
    return hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {token}")


class MCPBearerAuthMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope.get("path", "").startswith("/mcp"):
            supplied = ""
            for name, value in scope.get("headers", []):
                if name.lower() == b"authorization":
                    supplied = value.decode("latin-1")
                    break
            if not hmac.compare_digest(supplied, f"Bearer {MCP_TOKEN}"):
                response = JSONResponse({"error": "unauthorized"}, status_code=401)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request):
    status = store.status()
    return JSONResponse({
        "ok": True,
        "version": VERSION,
        "screenshot_available": bool(status.get("available")),
        "ephemeral": True,
    })


@mcp.custom_route("/upload", methods=["POST"])
async def upload(request: Request):
    if not bearer_matches(request, UPLOAD_TOKEN):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.body()
    try:
        state = store.ingest(body)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse({
        "ok": True,
        "uploaded_at": state["uploaded_at"],
        "preview_bytes": state["preview_bytes"],
        "ephemeral": True,
    })


def send_bark_notification() -> dict:
    if not BARK_PUSH_URL:
        raise RuntimeError("BARK_PUSH_URL is not configured")
    payload = json.dumps({
        "title": "哥哥想看看小安现在在干嘛",
        "body": "允许获取一次当前屏幕截图吗？只有你确认后才会截图并上传。",
        "group": "willow-phone-screen",
        "level": "active",
        "url": (
            "shortcuts://run-shortcut?name="
            + urllib.parse.quote(SHORTCUT_NAME, safe="")
        ),
    }, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        BARK_PUSH_URL,
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            response.read(64 * 1024)
            status = int(getattr(response, "status", 200))
    except (urllib.error.URLError, OSError) as exc:
        raise RuntimeError("Bark push failed") from exc
    if not 200 <= status < 300:
        raise RuntimeError(f"Bark push failed with HTTP {status}")
    return {
        "ok": True,
        "consent_required": True,
        "provider": "bark",
        "shortcut_name": SHORTCUT_NAME,
    }


@mcp.tool()
def get_screen_status() -> dict:
    """Return lightweight metadata only; no image bytes or base64."""
    return store.status()


@mcp.tool()
def request_screenshot() -> dict:
    """Send a Bark consent request. The iPhone captures only after owner confirmation."""
    return send_bark_notification()


@mcp.tool()
def get_latest_screen() -> Image:
    """Return one compact preview capped at 350 KiB; never return the original image."""
    return Image(path=str(store.require_preview()))


@mcp.tool()
def get_screen_crop(region: str) -> Image:
    """Return one bounded crop. Region must be top, middle, or bottom."""
    return Image(path=str(store.crop(region)))


app = MCPBearerAuthMiddleware(mcp.streamable_http_app())
