from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_UPLOAD_BYTES = 12 * 1024 * 1024
PREVIEW_MAX_BYTES = 350 * 1024
CROP_MAX_BYTES = 260 * 1024
ORIGINAL_MAX_BYTES = 1800 * 1024


class ScreenStore:
    """Ephemeral screenshot storage with bounded previews for MCP."""

    def __init__(self, root: Path, timezone: str = "Asia/Shanghai") -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.timezone = ZoneInfo(timezone)
        self.original_path = self.root / "latest-original.jpg"
        self.preview_path = self.root / "latest-preview.jpg"
        self.state_path = self.root / "state.json"

    def ingest(self, body: bytes) -> dict:
        if not body or len(body) > MAX_UPLOAD_BYTES:
            raise ValueError("invalid image size")
        try:
            with Image.open(BytesIO(body)) as probe:
                probe.verify()
            with Image.open(BytesIO(body)) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise ValueError("invalid image") from exc

        source_width, source_height = image.size
        original = image.copy()
        original.thumbnail((1290, 2796), Image.Resampling.LANCZOS)
        original_bytes = encode_bounded_jpeg(
            original,
            max_bytes=ORIGINAL_MAX_BYTES,
            min_quality=62,
            max_size=(1290, 2796),
        )

        preview = image.copy()
        preview.thumbnail((720, 1600), Image.Resampling.LANCZOS)
        preview_bytes = encode_bounded_jpeg(
            preview,
            max_bytes=PREVIEW_MAX_BYTES,
            min_quality=48,
            max_size=(720, 1600),
        )

        atomic_write(self.original_path, original_bytes)
        atomic_write(self.preview_path, preview_bytes)
        timestamp = datetime.now(self.timezone).isoformat(timespec="seconds")
        state = {
            "id": uuid.uuid4().hex,
            "uploaded_at": timestamp,
            "source_width": source_width,
            "source_height": source_height,
            "preview_width": preview.width,
            "preview_height": preview.height,
            "preview_bytes": len(preview_bytes),
            "ephemeral": True,
        }
        atomic_write(self.state_path, json.dumps(state, ensure_ascii=False).encode("utf-8"))
        return state

    def status(self) -> dict:
        try:
            value = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {"available": False, "ephemeral": True}
        if not self.preview_path.exists() or not self.original_path.exists():
            return {"available": False, "ephemeral": True}
        return {"available": True, **value}

    def require_preview(self) -> Path:
        if not self.preview_path.exists():
            raise RuntimeError("No current screenshot is available. Request a fresh one first.")
        return self.preview_path

    def crop(self, region: str) -> Path:
        region = region.strip().lower()
        if region not in {"top", "middle", "bottom"}:
            raise ValueError("region must be top, middle, or bottom")
        if not self.original_path.exists():
            raise RuntimeError("No current screenshot is available. Request a fresh one first.")

        with Image.open(self.original_path) as opened:
            image = opened.convert("RGB")
        width, height = image.size
        crop_height = min(height, max(width, round(height * 0.42)))
        positions = {
            "top": 0,
            "middle": max(0, (height - crop_height) // 2),
            "bottom": max(0, height - crop_height),
        }
        top = positions[region]
        cropped = image.crop((0, top, width, min(height, top + crop_height)))
        cropped.thumbnail((900, 1200), Image.Resampling.LANCZOS)
        payload = encode_bounded_jpeg(
            cropped,
            max_bytes=CROP_MAX_BYTES,
            min_quality=50,
            max_size=(900, 1200),
        )
        destination = self.root / f"crop-{region}.jpg"
        atomic_write(destination, payload)
        return destination


def encode_bounded_jpeg(
    image: Image.Image,
    *,
    max_bytes: int,
    min_quality: int,
    max_size: tuple[int, int],
) -> bytes:
    working = image.copy()
    working.thumbnail(max_size, Image.Resampling.LANCZOS)
    quality = 78
    while True:
        output = BytesIO()
        working.save(output, "JPEG", quality=quality, optimize=True, progressive=True)
        payload = output.getvalue()
        if len(payload) <= max_bytes:
            return payload
        if quality > min_quality:
            quality = max(min_quality, quality - 8)
            continue
        if working.width <= 360 or working.height <= 640:
            raise ValueError("image cannot be compacted safely")
        working = working.resize(
            (max(1, round(working.width * 0.82)), max(1, round(working.height * 0.82))),
            Image.Resampling.LANCZOS,
        )
        quality = 70


def atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=path.name, dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise
