import io
import unittest
import urllib.error
from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import post
import posting_policy
import smart_scheduler
from posting_policy import MY_TZ, AffiliateWindowClosed, affiliate_posting_allowed
from threads_api import ThreadsAPI


def local(hour, minute=0, second=0):
    return datetime(2026, 12, 12, hour, minute, second, tzinfo=MY_TZ)


class AffiliateHoursTests(unittest.TestCase):
    def test_boundaries_and_utc_conversion(self):
        for instant, allowed in (
            (local(0), False),
            (local(6, 59, 59), False),
            (local(7), True),
            (local(23, 59, 59), True),
            (datetime(2026, 12, 11, 23, tzinfo=timezone.utc), True),
            (datetime(2026, 12, 12, 16, tzinfo=timezone.utc), False),
        ):
            with self.subTest(instant=instant):
                self.assertEqual(affiliate_posting_allowed(instant), allowed)

    def test_manual_and_learned_windows_cannot_override_owner_hours(self):
        rows = [{"hour": hour, "posts": 10, "average_engagement_rate": 1} for hour in (1, 2, 3)]
        with patch.object(smart_scheduler, "collect_posting_windows", return_value=rows):
            for manual in (True, False):
                self.assertFalse(
                    smart_scheduler.schedule_decision(local(1), manual, affiliate=True)["allowed"]
                )
            # Overnight historical results must not suppress all daytime slots.
            self.assertTrue(smart_scheduler.schedule_decision(local(12), affiliate=True)["allowed"])

    def test_delayed_schedule_and_manual_run_hold_pending_affiliate(self):
        for event in ("schedule", "workflow_dispatch"):
            with self.subTest(event=event):
                state = {
                    "published": {"affiliate": 0, "community": post.TARGET_COMMUNITY},
                    "pending_affiliate_threads": [{"page_one_id": "existing"}],
                }
                settings = replace(
                    post.settings, threads_token="test", threads_user_id="1", gemini_api_key="test"
                )
                with (
                    patch.object(post, "settings", settings),
                    patch.object(post, "live_posting_allowed", return_value=True),
                    patch.object(post, "now_local", return_value=local(0, 5)),
                    patch.object(post, "load_state", return_value=state),
                    patch.object(post, "ThreadsAPI") as api,
                    patch.object(post, "AIBrain"),
                    patch.object(post, "complete_pending_affiliate") as resume,
                    patch.object(post, "load_products") as products,
                    patch.dict("os.environ", {"GITHUB_EVENT_NAME": event}),
                ):
                    post.main()
                resume.assert_not_called()
                products.assert_not_called()
                api.return_value.create_image_post.assert_not_called()
                api.return_value.create_reply.assert_not_called()
                self.assertEqual(state["published"]["affiliate"], 0)
                self.assertEqual(state["pending_affiliate_threads"], [{"page_one_id": "existing"}])

    def test_closed_window_does_not_block_ordinary_posts(self):
        state = {"published": {"affiliate": 0, "community": 0}, "used_topics": []}
        settings = replace(
            post.settings, threads_token="test", threads_user_id="1", gemini_api_key="test"
        )
        with (
            patch.object(post, "settings", settings),
            patch.object(post, "live_posting_allowed", return_value=True),
            patch.object(post, "now_local", return_value=local(1)),
            patch.object(post, "load_state", return_value=state),
            patch.object(post, "ThreadsAPI") as api,
            patch.object(post, "AIBrain"),
            patch.object(post, "get_recent_posts", return_value=[]),
            patch.object(post, "make_topic", return_value="Kopi"),
            patch.object(
                post,
                "generate_caption",
                return_value=("Kopi dah sejuk, kerja tak siap lagi 😅", "Kopi"),
            ),
            patch.object(post, "record_published"),
            patch.dict("os.environ", {"GITHUB_EVENT_NAME": "workflow_dispatch"}),
        ):
            api.return_value.create_text_post.return_value = "ordinary"
            post.main()
        api.return_value.create_text_post.assert_called_once()
        api.return_value.create_image_post.assert_not_called()

    def test_unsent_reply_can_resume_after_midnight(self):
        pending = {"page_two_text": "Kipas mini ni senang bawa.", "status": "page1_published"}
        api = Mock()
        api.create_reply.side_effect = AffiliateWindowClosed()
        with (
            patch.object(post, "now_local", return_value=local(23, 59, 59)),
            patch.object(post, "save_json"),
        ):
            with self.assertRaises(AffiliateWindowClosed):
                post.publish_pending_reply(api, {}, pending, 2, "root")
        self.assertEqual(pending["status"], "page2_ready")
        self.assertNotIn("page_two_id", pending)

    def test_uncertain_publication_stays_pending_for_reconciliation(self):
        pending = {"page_two_text": "Kipas mini ni senang bawa.", "status": "page1_published"}
        api = Mock()
        api.create_reply.side_effect = AffiliateWindowClosed(may_have_published=True)
        with (
            patch.object(post, "now_local", return_value=local(23, 59, 59)),
            patch.object(post, "save_json"),
        ):
            with self.assertRaises(AffiliateWindowClosed):
                post.publish_pending_reply(api, {}, pending, 2, "root")
        self.assertEqual(pending["status"], "page2_sending")


class AffiliateNetworkHoursTests(unittest.TestCase):
    def test_midnight_after_container_creation_stops_publish(self):
        api = ThreadsAPI(token="test", user_id="123")
        with (
            patch("posting_policy.datetime") as clock,
            patch("threads_api.time.sleep"),
            patch("threads_api.urllib.request.urlopen") as network,
        ):
            clock.now.side_effect = [local(23, 59, 59), local(0)]
            network.return_value.__enter__.return_value.read.return_value = b'{"id":"container"}'
            with self.assertRaises(AffiliateWindowClosed) as caught:
                api.create_reply("parent", "https://s.shopee.com.my/test", affiliate=True)
            network.assert_called_once()
            self.assertTrue(network.call_args.args[0].full_url.endswith("/threads"))
            self.assertFalse(caught.exception.may_have_published)

    def test_network_retry_cannot_publish_after_midnight(self):
        api = ThreadsAPI(token="test", user_id="123", retries=2)
        with (
            patch("posting_policy.datetime") as clock,
            patch("threads_api.time.sleep"),
            patch("threads_api.urllib.request.urlopen") as network,
        ):
            clock.now.side_effect = [local(23, 59, 59), local(0)]
            network.side_effect = urllib.error.HTTPError(
                "https://graph.threads.net", 503, "retry", {}, io.BytesIO(b"unavailable")
            )
            with self.assertRaises(AffiliateWindowClosed) as caught:
                api._request(
                    "POST", "123/threads_publish", {"creation_id": "container"}, affiliate=True
                )
            network.assert_called_once()
            self.assertTrue(caught.exception.may_have_published)

    def test_ordinary_comment_is_not_subject_to_affiliate_hours(self):
        api = ThreadsAPI(token="test", user_id="123")
        with (
            patch("threads_api.urllib.request.urlopen") as network,
            patch.object(posting_policy, "datetime") as clock,
        ):
            clock.now.return_value = local(0)
            network.return_value.__enter__.return_value.read.return_value = b'{"id":"published"}'
            self.assertEqual(
                api._request("POST", "123/threads_publish", {"creation_id": "comment"}),
                {"id": "published"},
            )
            network.assert_called_once()
