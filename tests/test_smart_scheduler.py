import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from smart_scheduler import evaluate_post_window


class SmartSchedulerTests(unittest.TestCase):
    def test_cold_start_allows_exploration_without_inventing_best_time(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "learning_state.json"
            result = evaluate_post_window(
                "community",
                datetime(2026, 12, 11, 10, 0, tzinfo=ZoneInfo("Asia/Kuala_Lumpur")),
                path,
            )
        self.assertTrue(result["allowed"])
        self.assertEqual(result["mode"], "cold_start")
        self.assertEqual(result["selected_hours"], [])

    def test_learned_window_allows_only_ranked_category_hours(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "learning_state.json"
            path.write_text(json.dumps({"sessions": [{
                "source": "own_threads_insights",
                "posting_windows_by_category": {
                    "community": [
                        {"hour": 20, "posts": 3, "average_engagement_rate": 0.2},
                        {"hour": 12, "posts": 2, "average_engagement_rate": 0.1},
                    ],
                    "affiliate": [{"hour": 15, "posts": 2}],
                },
            }]}), encoding="utf-8")
            allowed = evaluate_post_window(
                "community",
                datetime(2026, 12, 11, 20, 5, tzinfo=ZoneInfo("Asia/Kuala_Lumpur")),
                path,
            )
            blocked = evaluate_post_window(
                "community",
                datetime(2026, 12, 11, 15, 5, tzinfo=ZoneInfo("Asia/Kuala_Lumpur")),
                path,
            )
        self.assertTrue(allowed["allowed"])
        self.assertFalse(blocked["allowed"])
        self.assertEqual(allowed["selected_hours"], [20, 12])

    def test_invalid_category_is_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_post_window("other")


if __name__ == "__main__":
    unittest.main()
