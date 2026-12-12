import io
import unittest

import affiliate_real_images as images

try:
    from PIL import Image
except ImportError:
    Image = None


@unittest.skipIf(Image is None, "Pillow not installed")
class PhotoBudgetTests(unittest.TestCase):
    def sample(self):
        # A repeatable raster scene; random sensor noise can legitimately exceed
        # the size cap even at the lowest supported JPEG quality.
        image = Image.new("RGB", (1440, 1080), (180, 200, 220))
        for x in range(0, 1440, 120):
            image.paste((x % 256, 100, 160), (x, 360, x + 60, 900))
        raw = io.BytesIO()
        image.save(raw, "PNG")
        return raw.getvalue()

    def test_compressed_image_matches_budget_and_fingerprint(self):
        jpeg, pixel_hash, dhash = images.image_data(self.sample())
        self.assertLessEqual(len(jpeg), images.MAX_IMAGE_BYTES)
        with Image.open(io.BytesIO(jpeg)) as im:
            self.assertEqual(im.format, "JPEG")
            self.assertLessEqual(max(im.size), 1080)
            self.assertGreaterEqual(min(im.size), 640)
        self.assertEqual(images.audit_photo(jpeg), (pixel_hash, dhash))
        with self.assertRaises(ValueError):
            images.ensure_unique("second", pixel_hash, dhash, {"first": (pixel_hash, dhash)})

    def test_audit_rejects_oversize_file(self):
        with self.assertRaises(ValueError):
            images.audit_photo(b"x" * (images.MAX_IMAGE_BYTES + 1))

    def test_reject_small_image(self):
        raw = io.BytesIO()
        Image.new("RGB", (320, 240)).save(raw, "PNG")
        with self.assertRaises(ValueError):
            images.image_data(raw.getvalue())
