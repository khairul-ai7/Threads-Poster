"""Regression tests for retrying failed replies on owned Threads posts."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import reply
from threads_api import ThreadsAPIError


class ReplyRetryTests(unittest.TestCase):
    def test_failed_live_reply_is_not_marked_handled_and_retries_next_run(self):
        class FakeAPI:
            def __init__(self):
                self.send_attempts = 0

            def get_own_posts(self, limit=30):
                return [{"id": "100"}]

            def get_post_replies(self, post_id, limit=50, max_pages=1):
                return [
                    {
                        "id": "comment-1",
                        "username": "public_user",
                        "text": "Apa pendapat korang tentang topik ni?",
                    }
                ]

            def create_reply(self, reply_to_id, text):
                self.send_attempts += 1
                if self.send_attempts == 1:
                    raise ThreadsAPIError("temporary publish error")
                return {"id": "published-reply-1"}

        class FakeBrain:
            def draft_reply(self, *args, **kwargs):
                return "Boleh juga tengok dari sudut yang berbeza."

        api = FakeAPI()
        with tempfile.TemporaryDirectory() as folder:
            state_file = Path(folder) / "own_reply_state.json"
            suggestions_file = Path(folder) / "own_reply_suggestions.json"
            patches = [
                patch.object(reply, "STATE_FILE", state_file),
                patch.object(reply, "SUGGESTION_FILE", suggestions_file),
                patch.object(reply, "ThreadsAPI", return_value=api),
                patch.object(reply, "AIBrain", return_value=FakeBrain()),
                patch.object(reply, "own_replying_allowed", return_value=True),
                patch.object(reply, "memory"),
            ]
            with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
                with self.assertRaisesRegex(RuntimeError, "saved pending queue for retry"):
                    reply.run_replies()
                first_state = json.loads(state_file.read_text(encoding="utf-8"))
                first_suggestions = json.loads(suggestions_file.read_text(encoding="utf-8"))
                self.assertNotIn("comment-1", first_state["handled"])
                self.assertEqual(first_suggestions["comment-1"]["status"], "send_failed_retryable")
                self.assertEqual(first_state["last_scan"]["pending_comments"], 1)

                reply.run_replies()
                second_state = json.loads(state_file.read_text(encoding="utf-8"))
                second_suggestions = json.loads(suggestions_file.read_text(encoding="utf-8"))

        self.assertEqual(second_state["last_scan"]["pending_comments"], 0)
        self.assertEqual(api.send_attempts, 2)
        self.assertIn("comment-1", second_state["handled"])
        self.assertEqual(second_suggestions["comment-1"]["status"], "published")
        self.assertEqual(second_suggestions["comment-1"]["published_reply_id"], "published-reply-1")


if __name__ == "__main__":
    unittest.main()
