import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import affiliate_media as media
from threads_api import ThreadsAPI, ThreadsAPIError


class AffiliateMediaTests(unittest.TestCase):
    def test_approved_path_only_and_hash_must_match(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            raw = b"\xff\xd8test\xff\xd9"
            (p / "123.jpg").write_bytes(raw)
            (p / "approved.json").write_text(
                json.dumps(
                    {
                        "123": {
                            "sha256": hashlib.sha256(raw).hexdigest(),
                            "width": 1080,
                            "height": 810,
                        }
                    }
                )
            )
            with patch.object(media, "FOLDER", p):
                self.assertEqual(media.approved_hook_url("123"), media.RAW_PREFIX + "123.jpg")
                self.assertIsNone(media.approved_hook_url("124"))
                self.assertIsNone(media.approved_hook_url("../123"))
                self.assertFalse(media.is_approved_hook_url("https://example.com/123.jpg"))
                (p / "123.jpg").write_bytes(raw + b"tamper")
                self.assertIsNone(media.approved_hook_url("123"))

    def test_image_publish_waits_for_finished(self):
        api = ThreadsAPI(token="test", user_id="123")
        with (
            patch("threads_api.is_approved_hook_url", return_value=True),
            patch("threads_api.time.sleep"),
            patch.object(
                api,
                "_request",
                side_effect=[
                    {"username": "qalesyanawra"},
                    {"id": "container"},
                    {"status": "IN_PROGRESS"},
                    {"status": "FINISHED"},
                    {"id": "post"},
                ],
            ) as request,
        ):
            self.assertEqual(api.create_image_post("Hook", "https://example.com/123.jpg"), "post")
            self.assertEqual(request.call_args_list[-1].args[1], "123/threads_publish")
            self.assertTrue(request.call_args_list[-1].kwargs["affiliate"])
            self.assertTrue(request.call_args_list[1].kwargs["affiliate"])
            self.assertEqual(request.call_args_list[1].args[2]["media_type"], "IMAGE")

    def test_wrong_account_never_creates_container(self):
        api = ThreadsAPI(token="test", user_id="123")
        with (
            patch("threads_api.is_approved_hook_url", return_value=True),
            patch.object(api, "_request", return_value={"username": "khyrul.ai"}) as request,
        ):
            with self.assertRaises(ThreadsAPIError):
                api.create_image_post("Hook", "https://example.com/123.jpg")
            request.assert_called_once()

    def test_unfinished_image_is_not_published(self):
        api = ThreadsAPI(token="test", user_id="123")
        with (
            patch("threads_api.is_approved_hook_url", return_value=True),
            patch("threads_api.time.sleep"),
            patch.object(
                api,
                "_request",
                side_effect=[
                    {"username": "qalesyanawra"},
                    {"id": "container"},
                    {"status": "ERROR"},
                ],
            ) as request,
        ):
            with self.assertRaises(ThreadsAPIError):
                api.create_image_post("Hook", "https://example.com/123.jpg")
            self.assertEqual(request.call_count, 3)
