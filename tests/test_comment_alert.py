import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import reply
from threads_api import ThreadsAPI


class CommentAlertTests(unittest.TestCase):
    def test_discovery_is_independent_of_reply_limit(self):
        api = Mock()
        api.get_own_posts.return_value = [{"id": "1"}, {"id": "2"}]
        api.get_post_replies.side_effect = [
            [
                {"id": "11", "username": "reader1", "text": "Hi"},
                {"id": "12", "username": "reader2", "text": "Thanks"},
            ],
            [{"id": "13", "username": "reader3", "text": "Hello"}],
        ]
        brain = Mock()
        brain.draft_reply.return_value = "Terima kasih!"
        api.create_reply.return_value = {"id": "published"}
        with tempfile.TemporaryDirectory() as root:
            with (
                patch.multiple(
                    reply,
                    STATE_FILE=Path(root) / "state.json",
                    SUGGESTION_FILE=Path(root) / "suggestions.json",
                    MAX_PER_RUN=2,
                ),
                patch.object(reply, "ThreadsAPI", return_value=api),
                patch.object(reply, "AIBrain", return_value=brain),
                patch.object(reply, "memory"),
                patch.object(reply, "own_replying_allowed", return_value=True),
            ):
                reply.run_replies()
                self.assertEqual(api.get_post_replies.call_count, 2)
                self.assertEqual(api.create_reply.call_count, 2)
                self.assertEqual(reply.load_state()["last_scan"]["new_comments"], 3)
                self.assertEqual(reply.load_state()["last_scan"]["pending_comments"], 1)
                self.assertEqual(reply.load_suggestions()["13"]["status"], "pending")

    def test_pagination_uses_cursor_not_external_url(self):
        api = ThreadsAPI(token="test", user_id="1")
        with patch.object(
            api,
            "_request",
            side_effect=[
                {
                    "data": [{"id": "11"}],
                    "paging": {"next": "unused", "cursors": {"after": "cursor"}},
                },
                {"data": [{"id": "12"}]},
            ],
        ) as request:
            self.assertEqual(
                [r["id"] for r in api.get_post_replies("1", max_pages=2)], ["11", "12"]
            )
            self.assertEqual(request.call_count, 2)


if __name__ == "__main__":
    unittest.main()
