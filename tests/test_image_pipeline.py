import os
import unittest
from unittest.mock import patch

from image_pipeline import select_post_image, _https_url


class ImagePipelineTests(unittest.TestCase):
    def test_https_validation(self):
        self.assertTrue(_https_url("https://cdn.example.com/image.jpg"))
        self.assertFalse(_https_url("http://cdn.example.com/image.jpg"))
        self.assertFalse(_https_url("javascript:alert(1)"))

    def test_affiliate_never_uses_generic_image_without_product_photo(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(select_post_image(
                mode="affiliate",
                topic="kasut",
                caption="Kasut ni nampak selesa",
                product={"name": "Kasut contoh"},
            ))

    def test_affiliate_uses_only_explicit_product_image(self):
        with patch.dict(os.environ, {}, clear=True):
            result = select_post_image(
                mode="affiliate",
                topic="kasut",
                caption="Kasut ni nampak selesa",
                product={
                    "name": "Kasut contoh",
                    "image_url": "https://cdn.example.com/product.jpg",
                },
            )
        self.assertEqual(result["source"], "product_catalog")
        self.assertEqual(result["url"], "https://cdn.example.com/product.jpg")

    def test_community_fails_back_without_optional_provider_keys(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(select_post_image(
                mode="community",
                topic="kehidupan harian",
                caption="Hangpa pernah rasa macam ni?",
            ))


if __name__ == "__main__":
    unittest.main()
