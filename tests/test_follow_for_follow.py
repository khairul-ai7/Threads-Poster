import io
import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from follow_for_follow import (
    generate_invitation,
    looks_like_follow_claim,
    normalized_username,
    scan_replies,
)
from threads_api import ThreadsAPI, ThreadsAPIError, ThreadsObjectUnavailable


class FakeBrain:
    def __init__(self, result):
        self.result = result
        self.prompt = ""

    def generate(self, prompt, temperature=0.7, max_tokens=900):
        self.prompt = prompt
        return self.result

    @staticmethod
    def clean_text(value):
        return str(value).strip()


class FollowForFollowTests(unittest.TestCase):
    def test_only_unavailable_objects_receive_daily_backoff(self):
        api = Mock()
        state = {"posts": [{"post_id": "missing"}, {"post_id": "ok"}], "users": {}}
        api.get_post_replies.side_effect = [ThreadsObjectUnavailable("100/33"), [], [], [], []]
        with patch("follow_for_follow.time.time", side_effect=[100, 200, 86501]):
            for _ in range(3):
                scan_replies(api, state, "owner")
        self.assertEqual(
            [call.args[0] for call in api.get_post_replies.call_args_list],
            ["missing", "ok", "ok", "missing", "ok"],
        )
        self.assertNotIn("next_reply_check_at", state["posts"][0])

    def test_client_identifies_only_the_meta_object_error(self):
        api = ThreadsAPI(token="test", user_id="123")
        for detail, expected in [
            ({"code": 100, "error_subcode": 33}, ThreadsObjectUnavailable),
            ({"code": 100}, ThreadsAPIError),
            ({"code": 190}, ThreadsAPIError),
        ]:
            body = io.BytesIO(json.dumps({"error": detail}).encode())
            error = HTTPError("https://example.test", 400, "", None, body)
            with (
                patch("urllib.request.urlopen", side_effect=error),
                self.assertRaises(expected) as raised,
            ):
                api.get_post_replies("old")
            self.assertIs(type(raised.exception), expected)

    def test_done_detection(self):
        for value in ("DONE", "done follow", "dah follow", "sudah follow", "followed", "settle"):
            self.assertTrue(looks_like_follow_claim(value))

    def test_unrelated_comments_are_ignored(self):
        for value in ("hi semua", "cantik post", "setuju sangat"):
            self.assertFalse(looks_like_follow_claim(value))

    def test_username_normalization(self):
        self.assertEqual(normalized_username("@Contoh_User"), "contoh_user")

    def test_invitation_uses_gemini_without_internal_details(self):
        text = "Jom tambah geng Threads! Dah follow, komen DONE ya 🤍"
        brain = FakeBrain(text)
        self.assertEqual(generate_invitation(brain), text)
        self.assertIn("Jangan cerita proses dalaman", brain.prompt)

    def test_invitation_rejects_internal_details_and_unverified_promises(self):
        for extra in (
            "Follow-back aku semak manual",
            "Tak pakai bot",
            "Post guna AI",
            "Confirm follow balik",
            "Auto followback",
        ):
            with self.subTest(extra=extra), self.assertRaises(Exception):
                generate_invitation(FakeBrain("Jom follow dan komen DONE 🤍 " + extra))

    def test_invitation_requires_follow_and_done(self):
        with self.assertRaises(Exception):
            generate_invitation(FakeBrain("Jom sembang geng Threads, komen DONE 🤍"))

    def test_invitation_rejects_links(self):
        with self.assertRaises(Exception):
            generate_invitation(FakeBrain("https://example.com"))


if __name__ == "__main__":
    unittest.main()
