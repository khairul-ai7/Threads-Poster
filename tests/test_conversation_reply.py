import unittest
from conversation_reply import _parent_id, MAX_PER_DAY, MAX_PER_RUN


class ExternalConversationReplyTests(unittest.TestCase):
    def test_parent_id_supports_threads_object_shape(self):
        self.assertEqual(_parent_id({"replied_to": {"id": "123"}}), "123")

    def test_parent_id_supports_string_shape(self):
        self.assertEqual(_parent_id({"replied_to": "456"}), "456")

    def test_daily_cap_is_100_and_per_run_is_bounded(self):
        self.assertEqual(MAX_PER_DAY, 100)
        self.assertLessEqual(MAX_PER_RUN, 5)


if __name__ == "__main__":
    unittest.main()
