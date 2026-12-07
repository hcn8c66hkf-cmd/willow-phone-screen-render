import json
import random
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from PIL import Image

from image_store import CROP_MAX_BYTES, PREVIEW_MAX_BYTES, ScreenStore


class ScreenStoreTests(unittest.TestCase):
    def test_large_noisy_screenshot_is_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ScreenStore(Path(directory))
            image = Image.new("RGB", (1179, 2556))
            pixels = image.load()
            rng = random.Random(42)
            for y in range(image.height):
                for x in range(image.width):
                    base = (x * 13 + y * 7) % 256
                    pixels[x, y] = (base, rng.randrange(256), (base + y) % 256)
            source = BytesIO()
            image.save(source, "PNG", compress_level=1)

            state = store.ingest(source.getvalue())

            self.assertTrue(store.require_preview().exists())
            self.assertLessEqual(store.require_preview().stat().st_size, PREVIEW_MAX_BYTES)
            self.assertLessEqual(state["preview_bytes"], PREVIEW_MAX_BYTES)
            self.assertNotIn("base64", json.dumps(state))
            for region in ("top", "middle", "bottom"):
                crop = store.crop(region)
                self.assertLessEqual(crop.stat().st_size, CROP_MAX_BYTES)

    def test_invalid_image_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ScreenStore(Path(directory))
            with self.assertRaisesRegex(ValueError, "invalid image"):
                store.ingest(b"not-an-image")


if __name__ == "__main__":
    unittest.main()
