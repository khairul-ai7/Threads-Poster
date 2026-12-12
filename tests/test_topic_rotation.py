import json
import unittest
from datetime import datetime
from unittest.mock import patch

import post
from topic_policy import retired_topic


class TopicRotationTests(unittest.TestCase):
    def test_exhausted_learning_moves_to_life_instead_of_reusing_a_topic(self):
        state = {"used_topics": ["Kopi pagi", "Life / Cerita Kehidupan: " + post.LIFE_TOPICS[0]]}
        session = {"generated_at": datetime.now().astimezone().isoformat(), "themes": ["Kopi pagi"]}
        with (
            patch("post.Path.read_text", return_value=json.dumps({"sessions": [session]})),
            patch("post.load_state", return_value=state),
        ):
            with self.assertRaisesRegex(RuntimeError, "sudah digunakan"):
                post.make_topic("community", None)
            self.assertNotEqual(post.choose_life_topic(state), post.LIFE_TOPICS[0])

    def test_retired_topics_cannot_reenter_via_catalogue_or_reworded_draft(self):
        self.assertTrue(retired_topic("Dashboard camera HD"))
        self.assertTrue(retired_topic("Kamera kereta depan belakang"))
        for caption in ("Risau tak ada rakaman atas jalan", "Bawa kereta waktu malam sunyi betul"):
            self.assertIn("dihentikan", post.validate_caption(caption, [], 140))
        self.assertFalse(retired_topic("Korang minum kopi waktu malam tak?"))
        self.assertFalse(retired_topic("Rakaman lagu tu sedap betul."))

    def test_full_life_pool_reuses_oldest_instead_of_last(self):
        state = {"used_topics": post.LIFE_TOPICS + [post.LIFE_TOPICS[0]]}
        self.assertEqual(post.choose_life_topic(state), post.LIFE_TOPICS[1])
