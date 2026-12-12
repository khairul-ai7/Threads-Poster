"""Qalesya publishes text and reviewed hook images; other media are rejected."""

import unittest
from unittest.mock import patch

from threads_api import ThreadsAPI


class TextOnlyPublishingTests(unittest.TestCase):
    def test_non_text_containers_are_rejected_before_network(self):
        api = ThreadsAPI(token="test", user_id="123")
        with patch("threads_api.urllib.request.urlopen") as network:
            for params in (
                {"media_type": "IMAGE", "image_url": "https://example.com/photo.jpg"},
                {"media_type": "VIDEO"},
                {"media_type": "CAROUSEL"},
                {"media_type": "TEXT", "image_url": "https://example.com/photo.jpg"},
                {},
            ):
                with self.subTest(params=params):
                    with self.assertRaisesRegex(ValueError, "post teks"):
                        api._request("POST", "123/threads", params)
            network.assert_not_called()

    def test_text_and_affiliate_links_remain_allowed(self):
        api = ThreadsAPI(token="test", user_id="123")
        with patch("threads_api.urllib.request.urlopen") as network:
            network.return_value.__enter__.return_value.read.return_value = b'{"id":"1"}'
            self.assertEqual(
                api._request(
                    "POST",
                    "123/threads",
                    {
                        "media_type": "TEXT",
                        "text": "https://example.com/product",
                    },
                ),
                {"id": "1"},
            )
            network.assert_called_once()


if __name__ == "__main__":
    unittest.main()
