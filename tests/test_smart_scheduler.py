import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import smart_scheduler


class SmartSchedulerTests(unittest.TestCase):
    def test_insufficient_data_keeps_existing_cadence(self):
        with patch.object(smart_scheduler, "collect_posting_windows", return_value=[]):
            result = smart_scheduler.schedule_decision(
                datetime(2026, 12, 11, 9, 0, tzinfo=timezone(timedelta(hours=8)))
            )
        self.assertTrue(result["allowed"])
        self.assertEqual(result["reason"], "insufficient_verified_samples_use_existing_cadence")

    def test_holds_outside_top_three_verified_hours(self):
        rows = [
            {"hour": 8, "posts": 3, "views": 100, "average_engagement_rate": 0.2},
            {"hour": 12, "posts": 3, "views": 120, "average_engagement_rate": 0.18},
            {"hour": 20, "posts": 2, "views": 80, "average_engagement_rate": 0.15},
            {"hour": 15, "posts": 4, "views": 200, "average_engagement_rate": 0.01},
        ]
        with patch.object(smart_scheduler, "collect_posting_windows", return_value=rows):
            inside = smart_scheduler.schedule_decision(
                datetime(2026, 12, 11, 8, 30, tzinfo=timezone(timedelta(hours=8)))
            )
            outside = smart_scheduler.schedule_decision(
                datetime(2026, 12, 11, 15, 30, tzinfo=timezone(timedelta(hours=8)))
            )
        self.assertTrue(inside["allowed"])
        self.assertFalse(outside["allowed"])

    def test_manual_run_is_never_blocked(self):
        with patch.object(smart_scheduler, "collect_posting_windows", return_value=[]):
            result = smart_scheduler.schedule_decision(manual=True)
        self.assertTrue(result["allowed"])


if __name__ == "__main__":
    unittest.main()
