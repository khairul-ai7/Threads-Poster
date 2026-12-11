import unittest

from analytics import build_learning


class AnalyticsWindowTests(unittest.TestCase):
    def test_posting_windows_are_ranked_separately_by_category(self):
        performance = []
        for category, hour, index in (
            ("community", 20, 1),
            ("community", 20, 2),
            ("affiliate", 15, 3),
            ("affiliate", 15, 4),
        ):
            performance.append({
                "id": str(index),
                "category": category,
                "hook": f"Hook {index}",
                "created_at": f"2026-12-10T{hour:02d}:10:00+08:00",
                "metrics": {"views": 100, "likes": 15, "replies": 3},
            })

        learning, _ = build_learning(performance, [])
        community = learning["posting_windows_by_category"]["community"]
        affiliate = learning["posting_windows_by_category"]["affiliate"]

        self.assertEqual(community[0]["hour"], 20)
        self.assertEqual(community[0]["posts"], 2)
        self.assertEqual(affiliate[0]["hour"], 15)
        self.assertEqual(affiliate[0]["posts"], 2)


if __name__ == "__main__":
    unittest.main()
