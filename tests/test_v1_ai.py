import unittest
from unittest.mock import patch

from ai_brain import AIBrain, GeminiError
from config import settings
from engage import MAX_PER_DAY, MAX_PER_RUN, is_external_author, run_engagement
from learn import is_external_post
from post import generate_affiliate_reply, generate_caption, make_topic, validate_caption


class V1AIRegressionTests(unittest.TestCase):
    def test_daily_post_targets(self):
        self.assertEqual(settings.target_affiliate, 10)
        self.assertEqual(settings.target_community, 10)

    def test_brand_voice_is_malaysian_rojak_with_light_northern_flavour(self):
        from pathlib import Path

        source = Path("ai_brain.py").read_text(encoding="utf-8")
        self.assertIn("rojak Malay-English Malaysia", source)
        self.assertIn("vibe Utara", source)
        self.assertIn("jangan paksa", source.lower())
        self.assertNotIn("Jangan campur ayat Inggeris tanpa sebab", source)

    def test_public_comment_limits(self):
        self.assertEqual(MAX_PER_DAY, 100)
        self.assertEqual(MAX_PER_RUN, 3)

    def test_own_account_is_excluded_from_external_features(self):
        self.assertFalse(is_external_author("@QalesyaNawra", "qalesyanawra"))
        self.assertTrue(is_external_author("@creator_lain", "qalesyanawra"))
        self.assertFalse(is_external_author("", "qalesyanawra"))
        self.assertFalse(is_external_post({"username": "qalesyanawra"}, "qalesyanawra"))
        self.assertTrue(is_external_post({"username": "creator_lain"}, "qalesyanawra"))
        self.assertFalse(is_external_post({"username": ""}, "qalesyanawra"))

    def test_public_access_block_is_recorded(self):
        class OwnPostsOnly:
            def keyword_search(self, keyword, limit=25, search_type="TOP"):
                return [
                    {
                        "id": "own-post-1",
                        "username": "qalesyanawra",
                        "text": "Ini ialah post sendiri untuk ujian.",
                        "is_reply": False,
                    }
                ]

        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "engagement_state.json"
            with (
                patch("engage.STATE_FILE", state_path),
                patch("engage.KEYWORDS", ["Malaysia"]),
                patch("engage.ThreadsAPI", return_value=OwnPostsOnly()),
                patch("engage.AIBrain", return_value=object()),
            ):
                status = run_engagement()
            saved = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(status, "external_access_missing")
        self.assertEqual(saved["last_search"]["status"], "external_access_missing")
        self.assertEqual(saved["last_search"]["comments_published"], 0)

    def test_reply_prompt_is_for_automatic_publication(self):
        brain = AIBrain(api_key="unit-test-key")
        captured = {}

        def fake_generate(prompt, temperature=0.7, max_tokens=900):
            captured["prompt"] = prompt
            return "Balasan khusus yang menjawab isi post."

        brain.generate = fake_generate
        self.assertTrue(
            brain.draft_reply("Topik khusus yang cukup panjang untuk dianalisis.", author="creator")
        )
        self.assertIn("diterbitkan secara automatik", captured["prompt"])
        self.assertNotIn("semakan manusia", captured["prompt"].lower())

    def test_community_topic_uses_recent_learning(self):
        import json
        import tempfile
        from datetime import datetime
        from pathlib import Path as FilePath

        with tempfile.TemporaryDirectory() as folder:
            root = FilePath(folder)
            (root / "learning_state.json").write_text(
                json.dumps(
                    {
                        "sessions": [
                            {
                                "created_at": datetime.now().astimezone().isoformat(),
                                "posts_analyzed": 5,
                                "themes": ["Tema hasil pembelajaran luar"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (root / "affiliate_learning_state.json").write_text("{}", encoding="utf-8")

            def redirected_path(name):
                return root / name

            with (
                patch("post.Path", side_effect=redirected_path),
                patch("post.load_state", return_value={"used_topics": []}),
            ):
                topic = make_topic("community", None)
        self.assertEqual(topic, "Tema hasil pembelajaran luar")

    def test_community_topic_reads_own_analytics_generated_at(self):
        import json
        import tempfile
        from datetime import datetime
        from pathlib import Path as FilePath

        with tempfile.TemporaryDirectory() as folder:
            root = FilePath(folder)
            (root / "learning_state.json").write_text(
                json.dumps(
                    {
                        "sessions": [
                            {
                                "generated_at": datetime.now().astimezone().isoformat(),
                                "source": "own_threads_insights",
                                "themes": ["Tema daripada analytics post sendiri"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (root / "affiliate_learning_state.json").write_text("{}", encoding="utf-8")

            def redirected_path(name):
                return root / name

            with (
                patch("post.Path", side_effect=redirected_path),
                patch("post.load_state", return_value={"used_topics": []}),
            ):
                topic = make_topic("community", None)
        self.assertEqual(topic, "Tema daripada analytics post sendiri")

    def test_caption_retries_after_length_validator_rejects(self):
        too_long = "Korang suka kopi atau teh waktu pagi? " + (
            "Topik santai untuk sembang ramai. " * 7
        )
        short = "Korang team kopi O atau teh tarik waktu pagi? ☕"

        class SequenceBrain:
            def __init__(self):
                self.calls = 0

            def draft_post(self, **kwargs):
                self.calls += 1
                return too_long if self.calls == 1 else short

            @staticmethod
            def clean_text(value):
                return str(value).strip()

        brain = SequenceBrain()
        with (
            patch("post.make_topic", return_value="topik ujian"),
            patch("post.build_context", return_value="{}"),
        ):
            caption, _ = generate_caption(brain, "community", None, [])
        self.assertEqual(caption, short)
        self.assertEqual(brain.calls, 2)

    def test_community_caption_is_limited_to_one_short_line(self):
        valid = "Korang team kopi atau teh?"
        invalid = "Korang team kopi atau teh?\nJom sembang!"
        self.assertIsNone(validate_caption(valid, [], 90, max_lines=1))
        reason = validate_caption(invalid, [], 90, max_lines=1)
        self.assertIn("1 baris", reason)

    def test_community_caption_rejects_long_post(self):
        caption = "Korang rasa apa pilihan paling sesuai untuk kehidupan harian sekarang bila semua benda makin mahal dan banyak benda nak fikir?"
        reason = validate_caption(caption, [], 90, max_lines=1)
        self.assertIn("had 20 hingga 90", reason)

    def test_similar_topic_hooks_are_not_false_positive_duplicates(self):
        old = "Korang suka beli barang online masa sale atau biasa?"
        new = "Korang suka beli barang online masa promo atau biasa?"
        self.assertIsNone(validate_caption(new, [old], 220, max_lines=2))

    def test_exact_duplicate_hook_is_rejected(self):
        caption = "Korang suka beli barang online masa sale atau biasa?"
        self.assertIn("Hook sama", validate_caption(caption, [caption], 220, max_lines=2))

    def test_caption_retries_until_community_post_is_short_and_one_line(self):
        class SequenceBrain:
            def __init__(self):
                self.calls = 0

            def draft_post(self, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    return "Korang suka kopi waktu pagi?\nAtau team teh tarik?"
                if self.calls == 2:
                    return "Korang rasa apa pilihan paling sesuai untuk kehidupan harian sekarang bila semua benda makin mahal dan banyak benda nak fikir?"
                return "Korang team kopi atau teh? ☕"

            @staticmethod
            def clean_text(value):
                return str(value).strip()

        brain = SequenceBrain()
        with (
            patch("post.make_topic", return_value="topik ujian"),
            patch("post.build_context", return_value="{}"),
        ):
            caption, _ = generate_caption(brain, "community", None, [])
        self.assertEqual(caption, "Korang team kopi atau teh? ☕")
        self.assertEqual(brain.calls, 3)

    def test_daily_follower_invitation_uses_follower_threads_topic(self):
        import tempfile
        from pathlib import Path

        import follow_for_follow as tracker

        class FakeAPI:
            def __init__(self):
                self.topic_tag = None

            def create_text_post(self, text, topic_tag=None):
                self.topic_tag = topic_tag
                return "post-123"

        api = FakeAPI()
        state = {"posts": []}
        with tempfile.TemporaryDirectory() as folder:
            with (
                patch.object(tracker, "STATE_FILE", Path(folder) / "state.json"),
                patch.object(tracker, "ENABLED", True),
                patch.object(tracker, "DRY_RUN", False),
                patch.object(
                    tracker,
                    "generate_invitation",
                    return_value="Jom tambah kenalan Threads secara santai.",
                ),
            ):
                tracker.publish_daily_post(api, object(), state, "2026-12-10")
        self.assertEqual(api.topic_tag, "Follower Threads")
        self.assertEqual(state["posts"][0]["post_id"], "post-123")

    def test_affiliate_research_quota_falls_back_to_listing_metadata(self):
        class FallbackBrain:
            def __init__(self):
                self.received = None

            def research_affiliate_product(self, product):
                raise GeminiError("Gemini Search API HTTP 429: quota exceeded")

            def draft_post(self, **kwargs):
                self.received = kwargs["affiliate_product"]
                return "Lampu meja ni antara barang yang korang tengah survey? 🚗"

            @staticmethod
            def clean_text(value):
                return str(value).strip()

        brain = FallbackBrain()
        product = {
            "id": "123",
            "name": "Lampu meja LED",
            "price": 89.0,
            "rate": 5.0,
            "sales": 100,
        }
        with (
            patch("post.make_topic", return_value="Lampu meja LED"),
            patch("post.build_context", return_value="{}"),
        ):
            caption, _ = generate_caption(brain, "affiliate", product, [])
        self.assertEqual(caption, "Lampu meja ni antara barang yang korang tengah survey? 🚗")
        self.assertIn("Google Search unavailable", brain.received["research_status"])
        self.assertEqual(brain.received["name"], "Lampu meja LED")
        self.assertEqual(brain.received["price_from_database"], 89.0)

    def test_affiliate_research_empty_result_still_uses_safe_fallback(self):
        class EmptyResearchBrain:
            def research_affiliate_product(self, product):
                return ""

            def draft_post(self, **kwargs):
                self.asserted = kwargs["affiliate_product"]
                return "Lampu ni korang tengah cari untuk meja belajar? 💡"

            @staticmethod
            def clean_text(value):
                return str(value).strip()

        brain = EmptyResearchBrain()
        product = {"id": "456", "name": "Lampu meja", "price": 99, "rate": 4}
        with (
            patch("post.make_topic", return_value="Lampu meja"),
            patch("post.build_context", return_value="{}"),
        ):
            caption, _ = generate_caption(brain, "affiliate", product, [])
        self.assertEqual(caption, "Lampu ni korang tengah cari untuk meja belajar? 💡")
        self.assertIn("Google Search unavailable", brain.asserted["research_status"])

    def test_gemini_failure_does_not_use_local_template(self):
        class OfflineGemini:
            def draft_post(self, **kwargs):
                raise GeminiError("Gemini unavailable")

        with (
            patch("post.make_topic", return_value="topik ujian"),
            patch("post.build_context", return_value="{}"),
        ):
            with self.assertRaises(GeminiError):
                generate_caption(OfflineGemini(), "community", None, [])

    def test_gemini_google_search_uses_interactions_and_keeps_sources(self):
        import json

        brain = AIBrain(api_key="unit-test-key")
        response_data = {
            "status": "completed",
            "steps": [
                {
                    "type": "model_output",
                    "content": [
                        {
                            "type": "text",
                            "text": "Produk ini menggunakan material cotton.",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "title": "Product source",
                                    "url": "https://example.com/product",
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(response_data).encode("utf-8")

        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            captured["timeout"] = timeout
            return FakeResponse()

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            result = brain.generate_with_google_search("Cari maklumat produk ini.")

        self.assertEqual(
            captured["url"], "https://generativelanguage.googleapis.com/v1beta/interactions"
        )
        self.assertEqual(captured["payload"]["tools"], [{"type": "google_search"}])
        self.assertIn("Produk ini menggunakan material cotton.", result)
        self.assertIn("https://example.com/product", result)
        self.assertIn("Product source", result)

    def test_affiliate_caption_researches_before_drafting_and_stays_short(self):
        calls = []

        class ResearchBrain:
            def research_affiliate_product(self, product):
                calls.append(("research", product["id"]))
                return "Padanan produk tinggi. Sumber: https://example.com/item"

            def draft_post(self, **kwargs):
                calls.append(("draft", kwargs["affiliate_product"]))
                return "Bekas transparent ni nampak kemas atas meja ✨"

            @staticmethod
            def clean_text(value):
                return str(value).strip()

        product = {
            "id": "item-1",
            "name": "Bekas simpanan transparent",
            "price": 5.90,
            "link": "https://s.shopee.com.my/example",
        }
        brain = ResearchBrain()
        with (
            patch("post.make_topic", return_value=product["name"]),
            patch("post.build_context", return_value="{}"),
        ):
            caption, _ = generate_caption(brain, "affiliate", product, [])

        self.assertEqual(calls[0], ("research", "item-1"))
        self.assertEqual(calls[1][0], "draft")
        self.assertIn("Padanan produk tinggi", calls[1][1]["web_research_notes"])
        self.assertEqual(caption, "Bekas transparent ni nampak kemas atas meja ✨")
        self.assertLessEqual(len(caption), 130)

    def test_affiliate_validator_rejects_formal_rare_words(self):
        formal = "Bekas telus pandang ini amat sesuai untuk penggunaan harian."
        casual = "Bekas transparent ni nampak kemas untuk pakai hari-hari."
        reason = validate_caption(formal, [], 130, max_lines=1, require_casual=True)
        self.assertIn("Bahasa terlalu formal", reason)
        self.assertIsNone(validate_caption(casual, [], 130, max_lines=1, require_casual=True))

    def test_affiliate_caption_must_be_one_line(self):
        caption = "Bekas transparent ni nampak kemas.\nSenang susun barang."
        reason = validate_caption(caption, [], 130, max_lines=1, require_casual=True)
        self.assertIn("1 baris", reason)

    def test_affiliate_page_two_contains_only_product_link(self):
        class FakeBrain:
            def generate(self, *args, **kwargs):
                raise AssertionError("Page 2 mesti menggunakan link sahaja tanpa panggilan AI.")

        product = {
            "name": "Produk Contoh",
            "price": 19.90,
            "link": "https://s.shopee.com.my/example",
        }
        reply = generate_affiliate_reply(FakeBrain(), product, "Cerita pembuka.")
        self.assertEqual(reply, product["link"])
        self.assertNotRegex(reply, r"(?i)affiliate|komisen|commission")

    def test_affiliate_page_two_rejects_invalid_product_link(self):
        product = {"name": "Produk Contoh", "link": "https://example.com/product"}
        with self.assertRaises(RuntimeError):
            generate_affiliate_reply(object(), product, "Cerita pembuka.")

    def test_external_access_is_not_reported_as_green_success(self):
        from pathlib import Path

        for filename in ("engage.py", "learn.py", "affiliate_learning.py"):
            source = Path(filename).read_text(encoding="utf-8")
            self.assertIn('result == "external_access_missing"', source)
            self.assertIn("raise SystemExit(message)", source)

    def test_meta_advanced_access_operations_are_isolated(self):
        from pathlib import Path

        core = Path(".github/workflows/threads-ai-control-center.yml").read_text(encoding="utf-8")
        external = Path(".github/workflows/threads-external-access.yml").read_text(encoding="utf-8")
        self.assertNotIn("vars.THREADS_EXTERNAL_SEARCH_ENABLED", core)
        self.assertNotIn("run: python learn.py", core)
        self.assertNotIn("run: python affiliate_learning.py", core)
        self.assertNotIn("run: python engage.py", core)
        self.assertIn("threads_keyword_search", external)
        self.assertIn("THREADS_EXTERNAL_SEARCH_ENABLED", external)
        self.assertIn("run: python learn.py", external)
        self.assertIn("run: python affiliate_learning.py", external)
        self.assertIn("run: python engage.py", external)
        self.assertIn("cron: '17,47 * * * *'", external)
        self.assertIn("cron: '29 */4 * * *'", external)
        self.assertIn("SCHEDULED_CRON: ${{ github.event.schedule }}", external)
        self.assertIn('"17,47 * * * *"', external)
        self.assertIn('"29 */4 * * *"', external)
        self.assertNotIn("minute_number", external)
        self.assertIn("GITHUB_STEP_SUMMARY", external)
        self.assertIn("BLOCKED — not executed", external)
        self.assertIn("steps.access.outputs.enabled == 'true'", external)
        self.assertIn("enabled=false", external)
        self.assertIn("continue-on-error: true", external)
        self.assertIn("always() && steps.checkout.outcome == 'success'", external)

    def test_public_comment_publication_has_its_own_switch(self):
        from pathlib import Path

        workflow = Path(".github/workflows/threads-external-access.yml").read_text()
        step = workflow.split("      - name: Komen pada perbualan yang sesuai")[1].split(
            "      - name:"
        )[0]
        self.assertIn("steps.access.outputs.enabled == 'true'", step)
        self.assertIn("vars.THREADS_PUBLIC_COMMENTS_ENABLED || 'false'", step)
        self.assertIn("vars.THREADS_PUBLIC_COMMENTS_ENABLED == 'true' && 'false' || 'true'", step)

    def test_supabase_sync_is_wired_to_unified_state_saver(self):
        from pathlib import Path

        self.assertIn(
            "python supabase_sync.py",
            Path(".github/scripts/save-state.sh").read_text(encoding="utf-8"),
        )
        source = Path(".github/workflows/threads-ai-control-center.yml").read_text(encoding="utf-8")
        external = Path(".github/workflows/threads-external-access.yml").read_text(encoding="utf-8")
        self.assertIn("SUPABASE_SERVICE_ROLE_KEY", source)
        self.assertIn("vars.SUPABASE_URL", source)
        self.assertIn("company_state.json", source)
        self.assertIn("follow_for_follow_state.json", source)
        self.assertIn("vars.SUPABASE_URL", external)
        self.assertIn("learning_state.json", external)
        self.assertIn("engagement_state.json", external)

    def test_news_publishing_module_is_removed(self):
        from pathlib import Path

        self.assertFalse(Path("current_affairs.py").exists())
        for filename in (
            "post.py",
            "ai_brain.py",
            "README.md",
            ".github/workflows/threads-ai-control-center.yml",
        ):
            source = Path(filename).read_text(encoding="utf-8").casefold()
            self.assertNotIn("current_affairs.py", source)
            self.assertNotIn("target_current_affairs", source)

    def test_core_scheduler_uses_cron_event_identity_not_runner_clock(self):
        from pathlib import Path

        source = Path(".github/workflows/threads-ai-control-center.yml").read_text(encoding="utf-8")
        self.assertIn("cron: '7,37 0-15,23 * * *'", source)
        self.assertIn("cron: '23 */6 * * *'", source)
        self.assertIn("SCHEDULED_CRON: ${{ github.event.schedule }}", source)
        self.assertIn('"7,37 0-15,23 * * *"', source)
        self.assertIn('"23 */6 * * *"', source)
        self.assertNotIn("minute_number", source)
        self.assertIn("GITHUB_STEP_SUMMARY", source)

    def test_operational_workflows_are_split_by_access_requirements(self):
        from pathlib import Path

        workflow_dir = Path(".github/workflows")
        names = {path.name for path in workflow_dir.glob("*.yml")}
        self.assertIn("threads-ai-control-center.yml", names)
        self.assertIn("threads-external-access.yml", names)
        self.assertNotIn("threads-autopilot.yml", names)
        self.assertNotIn("threads-learning.yml", names)
        self.assertNotIn("threads-public-commenter.yml", names)
        self.assertNotIn("threads-follow-for-follow.yml", names)
        self.assertNotIn("threads-company-meeting.yml", names)
        self.assertIn("python-checks.yml", names)
        self.assertIn("test-gemini-keys.yml", names)

    def test_state_saver_uses_safe_rebase_without_force_push(self):
        from pathlib import Path

        saver = Path(".github/scripts/save-state.sh").read_text(encoding="utf-8")
        self.assertIn("git stash push --include-untracked", saver)
        self.assertIn("git rebase origin/main", saver)
        self.assertIn("git push origin HEAD:main", saver)
        self.assertNotIn("git push --force", saver)

    def test_generated_posts_require_emoji_and_allow_two_short_lines(self):
        self.assertIsNone(
            validate_caption(
                "Korang dah lunch? 🍜\nNak makan apa petang ni?",
                [],
                140,
                max_lines=2,
                require_emoji=True,
            )
        )
        self.assertIn(
            "emoji",
            validate_caption(
                "Korang dah lunch sekarang?", [], 140, max_lines=2, require_emoji=True
            ),
        )
        self.assertIn(
            "2 baris",
            validate_caption(
                "Satu baris\nDua baris\nTiga 😂", [], 140, max_lines=2, require_emoji=True
            ),
        )


if __name__ == "__main__":
    unittest.main()
