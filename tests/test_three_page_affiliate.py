import unittest
from datetime import datetime
from unittest.mock import Mock, call, patch

import post
from posting_policy import MY_TZ


class ThreePageAffiliateTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.object(post, "now_local", return_value=datetime(2026, 12, 12, 12, tzinfo=MY_TZ))
        )

    def pending(self):
        return {
            "format_version": 3,
            "page_one_id": "root",
            "page_one_text": "Hook 🥵",
            "media_attached": True,
            "product": {"id": "123", "link": "https://s.shopee.com.my/test"},
            "page_two_text": "Punca dan penyelesaian.",
            "page_three_text": "Beli di sini: https://s.shopee.com.my/test",
            "status": "page1_published",
        }

    def test_reply_chain(self):
        pending = self.pending()
        state = {"pending_affiliate_threads": [pending]}
        api = Mock()
        api.create_reply.side_effect = [{"id": "second"}, {"id": "third"}]
        with patch.object(post, "save_json"), patch.object(post, "record_published") as record:
            post.complete_pending_affiliate(api, None, state, pending)
        self.assertEqual(
            api.create_reply.call_args_list,
            [
                call("root", pending["page_two_text"], affiliate=True),
                call("second", pending["page_three_text"], affiliate=True),
            ],
        )
        self.assertEqual(state["affiliate_threads"][0]["page_three_id"], "third")
        self.assertEqual(state["pending_affiliate_threads"], [])
        record.assert_called_once()

    def test_resume_third_without_repeating_second(self):
        pending = self.pending()
        pending.update(page_two_id="second", status="page3_sending")
        state = {"pending_affiliate_threads": [pending]}
        api = Mock()
        api.get_post_replies.return_value = [
            {
                "id": "third",
                "username": post.settings.account_username,
                "text": pending["page_three_text"],
            }
        ]
        with patch.object(post, "save_json"), patch.object(post, "record_published"):
            post.complete_pending_affiliate(api, None, state, pending)
        api.create_reply.assert_not_called()
        self.assertEqual(state["affiliate_threads"][0]["page_three_id"], "third")

    def test_uncertain_reply_stops_without_duplicate(self):
        pending = self.pending()
        pending["status"] = "page2_sending"
        api = Mock()
        api.get_post_replies.return_value = []
        with self.assertRaisesRegex(RuntimeError, "belum dapat disahkan"):
            post.complete_pending_affiliate(
                api, None, {"pending_affiliate_threads": [pending]}, pending
            )
        api.create_reply.assert_not_called()

    def test_suggestion_and_question_before_link(self):
        product = dict(self.pending()["product"], id="54966882664")
        text = post.generate_affiliate_link(None, product, "Hook")
        self.assertIn("?", text)
        self.assertNotRegex(text.lower(), "komisen|affiliate|mangkuk")
        self.assertEqual(text.split("\n\n")[-1], product["link"])

    def test_closings_match_the_reviewed_scenes(self):
        for item, topic, count in [
            ("54966882664", "bas|kipas|beg", 7),
            ("51871327134", "bilas|cuci|sental|sisa|rendam", 8),
        ]:
            variants = {
                post.affiliate_recommendation(item, datetime(2026, 12, day).date())
                for day in range(1, count + 1)
            }
            self.assertEqual(len(variants), count)
            for closing in variants:
                self.assertRegex(closing.lower(), topic)

    def test_unsent_legacy_copy_is_replaced_with_current_link_layout(self):
        pending = self.pending()
        pending["page_three_text"] = (
            "Beli di sini: https://s.shopee.com.my/test\nPautan affiliate — aku mungkin dapat komisen."
        )
        api = Mock()
        api.create_reply.side_effect = [{"id": "second"}, {"id": "third"}]
        with patch.object(post, "save_json"), patch.object(post, "record_published"):
            post.complete_pending_affiliate(
                api, None, {"pending_affiliate_threads": [pending]}, pending
            )
        self.assertEqual(
            api.create_reply.call_args_list[-1],
            call("second", pending["page_three_text"], affiliate=True),
        )
        self.assertTrue(pending["page_three_text"].endswith("\nhttps://s.shopee.com.my/test"))

    def test_no_image_never_posts(self):
        state = {"published": {"affiliate": 0, "community": 0}, "used_products": {"affiliate": []}}
        with (
            patch.object(
                post,
                "settings",
                Mock(threads_token="test", threads_user_id="1", gemini_api_key="test"),
            ),
            patch.object(post, "live_posting_allowed", return_value=True),
            patch.object(post, "load_state", return_value=state),
            patch.object(post, "choose_mode", return_value="affiliate"),
            patch.object(post, "get_recent_posts", return_value=[]),
            patch.object(post, "load_products", return_value=[{"id": "123"}]),
            patch.object(post, "approved_hook_copy", return_value=None),
            patch.object(post, "save_json"),
            patch.object(post, "ThreadsAPI") as api,
            patch.object(post, "AIBrain"),
            patch.dict("os.environ", {"GITHUB_EVENT_NAME": "workflow_dispatch"}),
        ):
            post.main()
            api.return_value.create_text_post.assert_not_called()
            api.return_value.create_image_post.assert_not_called()
        self.assertTrue(state["community_turn_due"])
