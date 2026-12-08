import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import live_runner
import post


class FakeContentBrain:
    def clean_text(self, value):
        return str(value).strip()

    def plan_content(self, **kwargs):
        return {
            "topic": "Rutin pagi",
            "threads_topic": "daily-topic",
            "caption": "Korang biasanya sarapan di rumah atau singgah kedai sebelum mula kerja?",
            "hashtags": ["#RutinPagi", "#BorakSantai", "#rutinpagi"],
            "product_type": "community",
            "product_purpose": "start conversation",
            "content_angle": "daily routine",
            "confidence": "high",
            "reasoning": "Open question",
        }


class InvalidTopicBrain(FakeContentBrain):
    def plan_content(self, **kwargs):
        result = super().plan_content(**kwargs)
        result["threads_topic"] = "Daily & Routine.2026"
        return result


class EmptyTopicBrain(FakeContentBrain):
    def plan_content(self, **kwargs):
        result = super().plan_content(**kwargs)
        result["threads_topic"] = "... &&"
        result["topic"] = "Daily Routine 2026"
        return result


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


    def test_generate_content_plan_returns_hashtags_for_live_post_step(self):
        brain = FakeContentBrain()
        with mock.patch.object(post, "build_context", return_value="{}"):
            result = post.generate_content_plan(
                brain=brain,
                mode="community",
                product=None,
                recent=[],
            )

        self.assertEqual(len(result), 5)
        caption, topic, topic_tag, plan, hashtags = result
        self.assertEqual(topic, "Rutin pagi")
        self.assertEqual(topic_tag, "daily-topic")
        self.assertEqual(hashtags, ["#RutinPagi", "#BorakSantai"])
        self.assertIn("#RutinPagi #BorakSantai", caption)
        self.assertEqual(plan["product_type"], "community")

    def test_generate_content_plan_sanitizes_threads_topic_tag(self):
        with mock.patch.object(post, "build_context", return_value="{}"):
            result = post.generate_content_plan(
                brain=InvalidTopicBrain(), mode="community", product=None, recent=[]
            )
        self.assertEqual(result[2], "Daily Routine 2026")

    def test_generate_content_plan_falls_back_to_topic_when_ai_label_is_invalid(self):
        with mock.patch.object(post, "build_context", return_value="{}"):
            result = post.generate_content_plan(
                brain=EmptyTopicBrain(), mode="community", product=None, recent=[]
            )
        self.assertEqual(result[2], "Daily Routine 2026")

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
