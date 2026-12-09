import tempfile
import unittest
from pathlib import Path

from memory import Memory


class MemoryPerformanceTests(unittest.TestCase):
    def test_partial_insight_refresh_preserves_previous_metrics(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Memory(Path(folder) / "memory.json")
            store.record_performance(
                "post-1",
                {"views": 120, "likes": 8, "replies": 3, "reposts": 1},
                category="community",
                hook="Hook contoh",
            )
            store.record_performance(
                "post-1",
                {"likes": 10, "replies": 4},
                category="community",
                hook="Hook contoh",
            )
            performance = store.load()["performance"]

        self.assertEqual(len(performance), 1)
        self.assertEqual(
            performance[0]["metrics"],
            {"views": 120, "likes": 10, "replies": 4, "reposts": 1},
        )
        self.assertEqual(performance[0]["weighted_engagements"], 20)
        self.assertAlmostEqual(performance[0]["engagement_rate"], 20 / 120)


if __name__ == "__main__":
    unittest.main()
