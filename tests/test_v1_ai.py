import unittest
from unittest.mock import patch

from ai_brain import AIBrain, GeminiError
from config import settings
from engage import MAX_PER_DAY, MAX_PER_RUN, is_external_author, run_engagement
from learn import is_external_post
from post import generate_caption, make_topic


class V1AIRegressionTests(unittest.TestCase):
    def test_daily_post_targets(self):
        self.assertEqual(settings.target_affiliate, 10)
        self.assertEqual(settings.target_community, 10)

    def test_public_comment_limits(self):
        self.assertEqual(MAX_PER_DAY, 100)
        self.assertEqual(MAX_PER_RUN, 3)

    def test_public_commenter_rejects_own_account(self):
        self.assertFalse(is_external_author("@QalesyaNawra", "qalesyanawra"))
        self.assertTrue(is_external_author("@creator_lain", "qalesyanawra"))
        self.assertFalse(is_external_author("", "qalesyanawra"))

    def test_learning_rejects_own_posts(self):
        self.assertFalse(is_external_post({"username": "qalesyanawra"}, "qalesyanawra"))
        self.assertTrue(is_external_post({"username": "creator_lain"}, "qalesyanawra"))
        self.assertFalse(is_external_post({"username": ""}, "qalesyanawra"))

    def test_public_access_block_is_reported_and_saved(self):
        class OwnPostsOnly:
            def keyword_search(self, keyword, limit=25, search_type="TOP"):
                return [{
                    "id": "own-post-1",
                    "username": "qalesyanawra",
                    "text": "Ini ialah post akaun sendiri untuk ujian.",
                    "is_reply": False,
                }]

        class NoGemini:
            pass

        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "engagement_state.json"
            with patch("engage.STATE_FILE", state_path), patch(
                "engage.KEYWORDS", ["Malaysia"]
            ), patch("engage.ThreadsAPI", return_value=OwnPostsOnly()), patch(
                "engage.AIBrain", return_value=NoGemini()
            ):
                status = run_engagement()
            saved = json.loads(state_path.read_text(encoding="utf-8"))

        self.assertEqual(status, "external_access_missing")
        self.assertEqual(saved["last_search"]["status"], "external_access_missing")
        self.assertEqual(saved["last_search"]["comments_published"], 0)

    def test_reply_prompt_matches_automatic_publication_flow(self):
        brain = AIBrain(api_key="unit-test-key")
        captured = {}

        def fake_generate(prompt, temperature=0.7, max_tokens=900):
            captured["prompt"] = prompt
            return "Balasan khusus yang menjawab isi post."

        brain.generate = fake_generate
        reply = brain.draft_reply(
            "Topik khusus yang cukup panjang untuk dianalisis.",
            author="creator",
        )

        self.assertTrue(reply)
        self.assertIn("diterbitkan secara automatik", captured["prompt"])
        self.assertNotIn("semakan manusia", captured["prompt"].lower())

    def test_workflows_have_separate_state_writers(self):
        from pathlib import Path

        auto = Path(".github/workflows/threads-autopilot.yml").read_text(encoding="utf-8")
        learning = Path(".github/workflows/threads-learning.yml").read_text(encoding="utf-8")
        commenter = Path(".github/workflows/threads-public-commenter.yml").read_text(encoding="utf-8")

        self.assertIn("group: threads-autopilot", auto)
        self.assertIn("group: threads-learning", learning)
        self.assertIn("group: threads-public-commenter", commenter)

    def test_learning_and_commenter_do_not_write_shared_memory_file(self):
        from pathlib import Path

        for filename in ("engage.py", "learn.py", "affiliate_learning.py"):
            source = Path(filename).read_text(encoding="utf-8")
            self.assertNotIn("from memory import memory", source)

    def test_community_topic_comes_from_recent_external_learning(self):
        import json
        import tempfile
        from datetime import datetime
        from pathlib import Path as FilePath

        with tempfile.TemporaryDirectory() as folder:
            root = FilePath(folder)
            (root / "learning_state.json").write_text(
                json.dumps({
                    "sessions": [{
                        "created_at": datetime.now().astimezone().isoformat(),
                        "posts_analyzed": 5,
                        "themes": ["Tema hasil pembelajaran luar"],
                    }]
                }),
                encoding="utf-8",
            )
            (root / "affiliate_learning_state.json").write_text("{}", encoding="utf-8")

            def redirected_path(name):
                return root / name

            with patch("post.Path", side_effect=redirected_path), patch(
                "post.load_state", return_value={"used_topics": []}
            ):
                topic = make_topic("community", None)

        self.assertEqual(topic, "Tema hasil pembelajaran luar")

    def test_affiliate_learning_is_consumed_by_post_generation(self):
        from pathlib import Path

        source = Path("post.py").read_text(encoding="utf-8")
        self.assertIn("affiliate_learning_state.json", source)
        self.assertIn("affiliate_learning_hook_formulas", source)

    def test_gemini_failure_never_uses_a_local_caption_template(self):
        class OfflineGemini:
            def draft_post(self, **kwargs):
                raise GeminiError("Gemini is unavailable")

        with patch("post.make_topic", return_value="topik ujian"), patch(
            "post.build_context", return_value="{}"
        ):
            with self.assertRaises(GeminiError):
                generate_caption(OfflineGemini(), "community", None, [])

    def test_all_state_writers_use_the_shared_race_safe_saver(self):
        from pathlib import Path

        saver = Path(".github/scripts/save-state.sh").read_text(encoding="utf-8")
        self.assertIn("git stash push --include-untracked", saver)
        self.assertIn("git rebase origin/main", saver)
        self.assertIn("git push origin HEAD:main", saver)
        self.assertNotIn("git push --force", saver)

        for filename in (
            ".github/workflows/threads-autopilot.yml",
            ".github/workflows/threads-learning.yml",
            ".github/workflows/threads-public-commenter.yml",
        ):
            workflow = Path(filename).read_text(encoding="utf-8")
            self.assertIn("bash .github/scripts/save-state.sh", workflow)

    def test_meta_external_access_block_is_reported_as_warning_not_hidden(self):
        from pathlib import Path

        for filename in ("engage.py", "learn.py", "affiliate_learning.py"):
            source = Path(filename).read_text(encoding="utf-8")
            self.assertIn('result == "external_access_missing"', source)
            self.assertIn("::warning::Meta has not granted usable external Threads keyword-search access.", source)

    def test_meta_access_requirements_are_documented(self):
        from pathlib import Path

        guide = Path("META_ACCESS_REQUIREMENTS.md").read_text(encoding="utf-8")
        self.assertIn("threads_keyword_search", guide)
        self.assertIn("reauthorize", guide)
        self.assertIn("THREADS_TOKEN", guide)


if __name__ == "__main__":
    unittest.main()
