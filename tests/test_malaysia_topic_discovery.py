import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import malaysia_topic_discovery as discovery


class FakeAPI:
    def keyword_search(self, keyword, limit=25, search_type="RECENT"):
        return [
            {"id": "own", "username": "myaccount", "text": "post sendiri"},
            {
                "id": "external-1",
                "username": "creator",
                "text": "Gaji masuk hari ni, korang simpan atau bayar hutang?",
            },
            {"id": "external-1", "username": "creator", "text": "duplicate"},
        ]


class MalaysiaTopicDiscoveryTests(unittest.TestCase):
    def test_deduplicates_and_excludes_own_posts(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "malaysia_topics_state.json"
            with (
                patch.object(discovery, "STATE_FILE", target),
                patch.object(discovery, "MALAYSIA_KEYWORDS", ("Malaysia", "gaji")),
            ):
                result = discovery.discover(FakeAPI(), own_username="@myaccount")
            self.assertEqual(result["market"], "Malaysia")
            self.assertEqual(result["posts_analyzed"], 1)
            self.assertEqual(result["sample_posts"][0]["id"], "external-1")
            self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
