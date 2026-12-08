import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import live_runner


class LiveRunnerTests(unittest.TestCase):
    def test_safe_message_redacts_named_secrets_and_bearer_tokens(self):
        raw = (
            "THREADS_TOKEN=threads-secret-123 "
            "GEMINI_API_KEY=AIza12345678901234567890 "
            "SUPABASE_SERVICE_ROLE_KEY=service-secret-456 "
            "Authorization: Bearer bearer-secret-789"
        )
        cleaned = live_runner.safe_message(raw)
        for secret in (
            "threads-secret-123",
            "AIza12345678901234567890",
            "service-secret-456",
            "bearer-secret-789",
        ):
            self.assertNotIn(secret, cleaned)
        self.assertIn("[REDACTED]", cleaned)

    def test_snapshot_includes_global_gemini_budget(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "gemini_budget.json").write_text(
                json.dumps({"date": "2026-12-08", "calls": 17, "daily_limit": 48}),
                encoding="utf-8",
            )
            with mock.patch.object(live_runner, "ROOT", root):
                with mock.patch.object(live_runner, "request_json") as request:
                    live_runner.publish_snapshot()

            payload = request.call_args.args[1]
            self.assertEqual(payload["data"]["gemini_budget"]["calls"], 17)
            self.assertEqual(payload["data"]["gemini_budget"]["daily_limit"], 48)


if __name__ == "__main__":
    unittest.main()
