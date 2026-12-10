"""Tests for the Threads Trending Topics app-token flow."""
import json
import unittest
from unittest.mock import patch
from threads_api import ThreadsAPI, ThreadsAPIError

class TrendingTopicsTests(unittest.TestCase):
    def setUp(self):
        self.api = ThreadsAPI(token="user-token", user_id="123")

    @patch("threads_api.urllib.request.urlopen")
    def test_uses_app_token_and_returns_topics(self, mocked):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self):
                return json.dumps({"trends":[{"trend_id":"42","title":"Example"}]}).encode()
        mocked.return_value = Response()
        result = self.api.get_trending_topics("app-id|app-secret", "US")
        self.assertEqual(result[0]["title"], "Example")
        url = mocked.call_args.args[0].full_url
        self.assertIn("access_token=app-id%7Capp-secret", url)
        self.assertNotIn("user-token", url)

    def test_rejects_unsupported_country(self):
        with self.assertRaises(ValueError):
            self.api.get_trending_topics("app-token", "MY")

    def test_requires_app_token(self):
        with self.assertRaises(ValueError):
            self.api.get_trending_topics("", "US")

    @patch("threads_api.urllib.request.urlopen")
    def test_rejects_malformed_response(self, mocked):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"data":[]}'
        mocked.return_value = Response()
        with self.assertRaises(ThreadsAPIError):
            self.api.get_trending_topics("app-token", "US")

if __name__ == "__main__":
    unittest.main()
