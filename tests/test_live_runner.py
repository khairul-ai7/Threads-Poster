import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import live_runner
import learn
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
    def test_choose_mode_returns_category_string_for_least_filled_target(self):
        state = {
            "published": {
                "affiliate": 7,
                "community": 4,
                "organic": 0,
            }
        }
        with mock.patch.object(post, "TARGET_AFFILIATE", 10), \
             mock.patch.object(post, "TARGET_COMMUNITY", 5), \
             mock.patch.object(post, "TARGET_ORGANIC", 10):
            mode = post.choose_mode(state)

        self.assertEqual(mode, "organic")
        self.assertIsInstance(mode, str)

    def test_choose_mode_skips_organic_when_external_learning_is_unavailable(self):
        state = {
            "published": {
                "affiliate": 7,
                "community": 4,
                "organic": 0,
            }
        }
        with mock.patch.object(post, "TARGET_AFFILIATE", 10), \
             mock.patch.object(post, "TARGET_COMMUNITY", 5), \
             mock.patch.object(post, "TARGET_ORGANIC", 10):
            mode = post.choose_mode(state, unavailable_categories={"organic"})

        # Affiliate has the lower completion ratio and must continue instead
        # of allowing an unavailable organic category to block the queue.
        self.assertEqual(mode, "affiliate")

    def test_choose_mode_can_continue_community_when_organic_is_deferred(self):
        state = {
            "published": {
                "affiliate": 10,
                "community": 4,
                "organic": 0,
            }
        }
        with mock.patch.object(post, "TARGET_AFFILIATE", 10), \
             mock.patch.object(post, "TARGET_COMMUNITY", 5), \
             mock.patch.object(post, "TARGET_ORGANIC", 10):
            mode = post.choose_mode(state, unavailable_categories={"organic"})

        self.assertEqual(mode, "community")

    def test_has_public_creator_learning_requires_external_public_session(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "learning_state.json"
            state_path.write_text(json.dumps({
                "sessions": [{
                    "source": "own_threads_insights",
                    "posts_analyzed": 8,
                    "themes": ["Topik akaun sendiri"],
                }]
            }), encoding="utf-8")
            self.assertFalse(post.has_public_creator_learning(state_path))

            state_path.write_text(json.dumps({
                "sessions": [{
                    "source": "public_threads",
                    "posts_analyzed": 2,
                    "hook_patterns": ["Soalan pilihan ringkas"],
                }]
            }), encoding="utf-8")
            self.assertTrue(post.has_public_creator_learning(state_path))

    def test_organic_learning_falls_back_to_measured_own_account_insights(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "learning_state.json"
            state_path.write_text(json.dumps({
                "sessions": [{
                    "source": "own_threads_insights",
                    "measured_posts": 6,
                    "qualified_posts": 2,
                    "themes": ["Teknologi harian"],
                    "hook_patterns": [{"hook_reference": "Soalan ringkas"}],
                    "lessons": ["Uji satu idea pada satu masa"],
                }]
            }), encoding="utf-8")
            self.assertFalse(post.has_public_creator_learning(state_path))
            self.assertTrue(post.has_usable_organic_learning(state_path))

    def test_organic_learning_rejects_empty_or_unmeasured_sessions(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "learning_state.json"
            state_path.write_text(json.dumps({
                "sessions": [{
                    "source": "own_threads_insights",
                    "measured_posts": 0,
                    "themes": ["Tiada sampel"],
                }]
            }), encoding="utf-8")
            self.assertFalse(post.has_usable_organic_learning(state_path))

    def test_choose_mode_returns_none_when_all_targets_are_met(self):
        state = {
            "published": {
                "affiliate": 10,
                "community": 5,
                "organic": 10,
            }
        }
        with mock.patch.object(post, "TARGET_AFFILIATE", 10), \
             mock.patch.object(post, "TARGET_COMMUNITY", 5), \
             mock.patch.object(post, "TARGET_ORGANIC", 10):
            mode = post.choose_mode(state)

        self.assertIsNone(mode)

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

    def test_public_search_reset_preserves_own_insight_sessions(self):
        state = {
            "sessions": [
                {"source": "own_threads_insights", "lessons": ["Keep this"]},
                {"source": "public_threads", "lessons": ["Remove this"]},
                {"lessons": ["Legacy public learning; remove this"]},
            ],
            "pending_posts": [{"id": "public-post-1"}],
        }

        removed = learn.clear_external_learning_sessions(state)

        self.assertEqual(removed, 2)
        self.assertEqual(
            state["sessions"],
            [{"source": "own_threads_insights", "lessons": ["Keep this"]}],
        )
        self.assertEqual(state["pending_posts"], [])

    def test_workflow_schedules_and_state_ownership_are_consistent(self):
        root = Path(__file__).resolve().parents[1]
        autopilot = (root / ".github/workflows/threads-autopilot.yml").read_text(encoding="utf-8")
        commenter = (root / ".github/workflows/threads-public-commenter.yml").read_text(encoding="utf-8")
        auto_reply = (root / ".github/workflows/threads-auto-reply.yml").read_text(encoding="utf-8")
        learning = (root / ".github/workflows/threads-learning.yml").read_text(encoding="utf-8")
        dashboard = (root / "dashboard/index.html").read_text(encoding="utf-8")

        self.assertIn("cron: '0,30 0-15,23 * * *'", autopilot)
        self.assertIn("cron: '0 16 * * *'", autopilot)
        self.assertIn('TARGET_ORGANIC: "10"', autopilot)
        engage = (root / "engage.py").read_text(encoding="utf-8")
        self.assertIn("MAX_REVIEWED_PER_DAY = 100", engage)
        self.assertIn('"required_permission": "threads_keyword_search"', engage)
        self.assertIn("Meta hanya pulangkan post sendiri", engage)
        self.assertIn("live_publish:", autopilot)
        self.assertIn("github.event_name == 'schedule' || inputs.live_publish", autopilot)
        self.assertIn("live_comments:", commenter)
        self.assertIn("github.event_name == 'schedule' || inputs.live_comments", commenter)
        self.assertIn("live_replies:", auto_reply)
        self.assertIn("github.event_name == 'schedule' || inputs.live_replies", auto_reply)
        self.assertIn("TARGET_ORGANIC", (root / "post.py").read_text(encoding="utf-8"))
        self.assertIn("cron: '*/30 0-15,23 * * *'", commenter)
        self.assertIn("cron: '0 16 * * *'", commenter)
        self.assertIn("cron: '*/15 0-15,23 * * *'", auto_reply)
        self.assertIn("cron: '0 16 * * *'", auto_reply)
        self.assertIn("cron: '*/30 * * * *'", learning)
        autopilot_save = autopilot.split("- name: Save AI memory and state", 1)[1]
        self.assertIn("learning_state.json", autopilot_save)
        self.assertIn("git status --short", autopilot_save)
        self.assertNotIn("name: Discover public posts and prepare suggestions", autopilot)
        self.assertNotIn("name: Review replies on own posts", autopilot)
        self.assertIn("for file in engagement_state.json gemini_budget.json; do", commenter)
        self.assertIn("git restore --worktree -- memory.json", commenter)
        self.assertIn("for file in own_reply_state.json own_reply_suggestions.json gemini_budget.json; do", auto_reply)
        self.assertIn("git restore --worktree -- memory.json", auto_reply)
        self.assertIn("targetA=10,targetC=5", dashboard)
        self.assertIn("10 affiliate + 5 community", dashboard)
        self.assertEqual(dashboard.count("||0)+' / 6'"), 2)
        self.assertIn("MAX_DAILY_GEMINI_CALLS = 6", (root / "learn.py").read_text(encoding="utf-8"))
        self.assertIn("MAX_DAILY_GEMINI_CALLS = 6", (root / "affiliate_learning.py").read_text(encoding="utf-8"))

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
