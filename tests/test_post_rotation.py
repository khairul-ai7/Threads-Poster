import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import post
from ai_brain import AIBrain, GeminiError
from posting_policy import MY_TZ


class CaptionRetryTests(unittest.TestCase):
    def test_model_receives_latest_rejection_even_with_long_history(self):
        brain = AIBrain(api_key="test")
        long_draft = "Korang pernah tengok lampu meja macam ni? " * 6
        no_emoji = "Lampu meja mana yang senang pasang?"
        valid = no_emoji + " 🚗"
        with (
            patch.object(post, "build_context", return_value="sejarah " * 1000),
            patch.object(brain, "research_affiliate_product", return_value=""),
            patch.object(brain, "generate", side_effect=[long_draft, no_emoji, valid]) as model,
        ):
            caption, _ = post.generate_caption(brain, "affiliate", {"name": "Lampu meja"}, [])

        first, second, third = [call.args[0] for call in model.call_args_list]
        self.assertNotIn("Sebab draf ditolak:", first)
        self.assertIn(f"Panjang caption {len(long_draft.strip())} aksara", second)
        self.assertIn(long_draft.strip(), second)
        self.assertIn("sekurang-kurangnya satu emoji", third)
        self.assertIn(no_emoji, third)
        self.assertNotIn(long_draft.strip(), third)
        self.assertEqual(caption, valid)

    def test_reviewed_alternative_avoids_duplicate_hook(self):
        original = "Tunggu bas lama betul, tiket pun dah jadi kipas 😅"
        alternate = "Bas belum nampak, panas dah rasa sampai muka 🥵"
        with (
            patch.object(post, "approved_hook_copy", return_value=(original, "Tip.")),
            patch.object(post, "approved_hook_variants", return_value=[alternate]),
        ):
            caption, topic = post.prepare_affiliate_caption(
                None, {"id": "1", "name": "Kipas"}, [original]
            )
        self.assertEqual(caption, alternate)
        self.assertEqual(topic, "Kipas")

    def test_all_reviewed_hooks_repeated_are_rejected(self):
        original = "Tunggu bas lama betul, tiket pun dah jadi kipas 😅"
        with (
            patch.object(post, "approved_hook_copy", return_value=(original, "Tip.")),
            patch.object(post, "approved_hook_variants", return_value=[original]),
            self.assertRaisesRegex(post.CaptionValidationError, "Hook sama"),
        ):
            post.prepare_affiliate_caption(None, {"id": "1"}, [original])


class PostingTurnTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.object(post, "now_local", return_value=datetime(2026, 12, 12, 12, tzinfo=MY_TZ))
        )
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(post, "STATE_FILE", Path(folder) / "state.json"))
        self.enterContext(patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch"}))
        settings = replace(
            post.settings, threads_token="test", threads_user_id="1", gemini_api_key="test"
        )
        self.enterContext(patch.object(post, "settings", settings))
        self.live = self.enterContext(patch.object(post, "live_posting_allowed", return_value=True))
        self.api = self.enterContext(patch.object(post, "ThreadsAPI")).return_value
        self.api.get_own_posts.return_value = []
        self.api.create_text_post.return_value = "community-1"
        brain = AIBrain(api_key="test")
        self.enterContext(patch.object(post, "AIBrain", return_value=brain))
        self.enterContext(patch.object(brain, "research_affiliate_product", return_value=""))
        self.model = self.enterContext(patch.object(brain, "generate", return_value="x" * 200))
        self.enterContext(patch.object(post, "build_context", return_value="{}"))
        self.enterContext(patch.object(post, "make_topic", return_value="Kopi"))
        self.enterContext(patch.object(post, "memory"))
        product = {
            "id": "1",
            "name": "Kopi",
            "link": "https://s.shopee.com.my/test",
            "value": 10,
            "sales": 5,
            "rate": 1,
        }
        self.enterContext(patch.object(post, "load_products", return_value=[product]))
        self.enterContext(
            patch.object(post, "approved_hook_copy", return_value=("Hook 😅", "Penyelesaian."))
        )
        self.enterContext(
            patch.object(post, "approved_hook_url", return_value="https://example.com/1.jpg")
        )
        self.enterContext(
            patch.object(
                post,
                "prepare_affiliate_caption",
                side_effect=lambda brain, product, recent: post.generate_caption(
                    brain, "affiliate", product, recent
                ),
            )
        )

    def test_three_rejections_give_next_eligible_live_slot_to_community(self):
        with self.assertRaises(post.CaptionValidationError):
            post.main()
        self.assertEqual(self.model.call_count, 3)
        state = post.load_state()
        self.assertEqual(post.choose_mode(state), "community")
        self.assertEqual(state["published"]["affiliate"], 0)
        self.assertFalse(state["used_products"]["affiliate"])
        self.api.create_text_post.assert_not_called()

        with (
            patch.dict(os.environ, {"GITHUB_EVENT_NAME": "schedule"}),
            patch("smart_scheduler.schedule_decision", return_value={"allowed": False}),
        ):
            post.main()
        self.assertEqual(self.model.call_count, 3)

        self.model.return_value = "Korang suka kopi ke teh tarik pagi-pagi? ☕"
        self.live.return_value = False
        post.main()
        self.assertEqual(post.choose_mode(post.load_state()), "community")
        self.api.create_text_post.assert_not_called()

        self.live.return_value = True
        post.main()
        self.api.create_text_post.assert_called_once()
        state = post.load_state()
        self.assertEqual(state["published"]["community"], 1)
        self.assertEqual(state["published"]["affiliate"], 0)
        self.assertEqual(post.choose_mode(state), "affiliate")

    def test_duplicate_only_slot_is_skipped_without_publishing(self):
        with patch.object(
            post,
            "prepare_affiliate_caption",
            side_effect=post.CaptionValidationError("Hook sama dengan post terdahulu."),
        ):
            post.main()
        self.assertEqual(post.choose_mode(post.load_state()), "community")
        self.assertEqual(post.load_state()["published"]["affiliate"], 0)
        self.api.create_image_post.assert_not_called()
        self.api.create_text_post.assert_not_called()

    def test_rejected_product_retries_other_eligible_product(self):
        products = [
            {
                "id": str(i),
                "name": "Kipas",
                "link": f"https://s.shopee.com.my/{i}",
                "value": 10,
                "sales": 5,
                "rate": 1,
            }
            for i in (1, 2)
        ]
        with (
            patch.object(post, "load_products", return_value=products),
            patch.object(
                post,
                "prepare_affiliate_caption",
                side_effect=[
                    post.CaptionValidationError("Hook sama dengan post terdahulu."),
                    ("Korang suka kipas kecik macam ni? 😅", "Kipas"),
                ],
            ) as prepare,
            patch.object(
                post,
                "generate_affiliate_link",
                return_value="Korang rasa okay tak?\\n\\nhttps://s.shopee.com.my/test",
            ),
        ):
            self.live.return_value = False
            post.main()
        self.assertEqual(prepare.call_count, 2)
        self.assertNotEqual(
            prepare.call_args_list[0].args[1]["id"], prepare.call_args_list[1].args[1]["id"]
        )
        self.api.create_image_post.assert_not_called()

    def test_failed_community_attempt_also_releases_turn(self):
        with self.assertRaises(post.CaptionValidationError):
            post.main()
        with self.assertRaises(post.CaptionValidationError):
            post.main()
        self.assertEqual(post.choose_mode(post.load_state()), "affiliate")
        self.api.create_text_post.assert_not_called()

    def test_preview_rejection_and_api_error_do_not_reserve_a_turn(self):
        self.live.return_value = False
        with self.assertRaises(post.CaptionValidationError):
            post.main()
        self.assertEqual(post.choose_mode(post.load_state()), "affiliate")
        self.live.return_value = True
        self.model.side_effect = GeminiError("Service unavailable")
        with self.assertRaisesRegex(GeminiError, "Service unavailable"):
            post.main()
        self.assertEqual(post.choose_mode(post.load_state()), "affiliate")

    def test_preview_never_sends_the_pending_affiliate_reply(self):
        self.live.return_value = False
        state = post.load_state()
        pending = {
            "page_one_id": "1",
            "page_one_text": "Post sedia ada.",
            "status": "page2_ready",
            "product": {"name": "Kopi"},
            "page_two_text": "https://s.shopee.com.my/test",
        }
        state["pending_affiliate_threads"] = [pending]
        post.save_json(post.STATE_FILE, state)
        post.main()
        self.api.create_reply.assert_not_called()
        self.api.create_text_post.assert_not_called()
        self.assertEqual(post.load_state()["pending_affiliate_threads"], [pending])

    def test_turn_survives_midnight_and_respects_daily_limits(self):
        state = post.load_state()
        state.update(date="2000-01-01", community_turn_due=True)
        post.save_json(post.STATE_FILE, state)
        state = post.load_state()
        self.assertEqual(post.choose_mode(state), "community")
        state["published"]["community"] = post.TARGET_COMMUNITY
        self.assertEqual(post.choose_mode(state), "affiliate")
        state["published"]["affiliate"] = post.TARGET_AFFILIATE
        self.assertIsNone(post.choose_mode(state))
