import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import performance
from state_io import save_json
from threads_api import ThreadsAPI, ThreadsAPIError


class AccountHistoryTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "account.json"
        self.api = Mock()
        self.now = datetime(2026, 1, 1, 0, 10, tzinfo=performance.MY_TZ)
        self.link = "https://s.shopee.com.my/example"

    def collect(self, followers, clicks):
        self.api.get_account_insight.side_effect = [followers, clicks]
        return performance.collect_account_history(self.api, self.path, self.now)

    def test_previous_malaysia_day_is_replaced_and_followers_are_current(self):
        for n in (3, 4):
            history = self.collect(
                {"total_value": {"value": 0}},
                {
                    "link_total_values": [
                        {"link_url": self.link, "value": n},
                        {"link_url": "https://shopee.com.my.example.org/a", "value": 99},
                    ]
                },
            )
        self.assertEqual(history["2026-01-01"]["followers_count"], 0)
        self.assertEqual(history["2025-12-31"]["shopee_clicks_by_url"], {self.link: 4})
        midnight = self.now.replace(hour=0, minute=0)
        self.api.get_account_insight.assert_called_with(
            "clicks", since=int(midnight.timestamp()) - 86400, until=int(midnight.timestamp()) - 1
        )

    def test_partial_results_preserve_last_good_values(self):
        history = self.collect({"total_value": {"value": 5}}, {"link_total_values": []})
        self.assertEqual(history["2025-12-31"]["shopee_clicks_by_url"], {})
        self.assertEqual(self.collect(None, ThreadsAPIError("denied")), history)
        self.assertEqual(
            self.collect(ThreadsAPIError("denied"), {"link_total_values": [{}]}), history
        )

    def test_unavailable_metrics_are_not_recorded_as_zero(self):
        self.assertEqual(self.collect({}, {}), {})
        self.assertFalse(self.path.exists())

    def test_graph_request_keeps_follower_count_unbounded(self):
        api = ThreadsAPI(token="test", user_id="1")
        row = {"name": "followers_count", "total_value": {"value": 1}}
        with patch.object(api, "_request", return_value={"data": [row]}) as request:
            self.assertEqual(api.get_account_insight("followers_count"), row)
        request.assert_called_once_with("GET", "1/threads_insights", {"metric": "followers_count"})

    def test_failed_json_write_preserves_previous_file(self):
        save_json(self.path, {"state": "original"})
        original = self.path.read_bytes()
        with self.assertRaises(TypeError):
            save_json(self.path, {"bad": object()})
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
