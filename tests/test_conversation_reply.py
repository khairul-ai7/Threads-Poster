import os
import unittest

from conversation_reply import (
    _parent_id,
    MAX_PER_DAY,
    MAX_PER_RUN,
    READ_PERMISSION_CONFIRMED,
    PUBLISH_PERMISSION_CONFIRMED,
    _unsupported_read_error,
)


class ExternalConversationReplyTests(unittest.TestCase):
    def test_parent_id_supports_threads_object_shape(self):
        self.assertEqual(_parent_id({"replied_to": {"id": "123"}}), "123")

    def test_parent_id_supports_string_shape(self):
        self.assertEqual(_parent_id({"replied_to": "456"}), "456")

    def test_parent_id_supports_reply_to_id_fallback(self):
        self.assertEqual(_parent_id({"reply_to_id": "789"}), "789")

    def test_daily_cap_is_100_and_per_run_is_bounded(self):
        self.assertEqual(MAX_PER_DAY, 100)
        self.assertLessEqual(MAX_PER_RUN, 5)

    def test_unsupported_meta_read_error_is_detected(self):
        exc = RuntimeError('Threads API HTTP 400: {"error":{"code":100,"error_subcode":33,"message":"missing permissions"}}')
        self.assertTrue(_unsupported_read_error(exc))

    def test_transient_server_error_is_not_marked_as_permission_block(self):
        self.assertFalse(_unsupported_read_error(RuntimeError('Threads API HTTP 503: unavailable')))

    def test_live_permission_gates_default_to_unconfirmed(self):
        # CI must never silently activate external replies.
        self.assertFalse(READ_PERMISSION_CONFIRMED)
        self.assertFalse(PUBLISH_PERMISSION_CONFIRMED)


if __name__ == "__main__":
    unittest.main()
