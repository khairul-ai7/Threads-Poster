import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import post
from threads_api import ThreadsAPIError


class ThreePageAffiliateTests(unittest.TestCase):
    def setUp(self):
        self.product = {"id": "1", "name": "Cable organizer", "link": "https://s.shopee.com.my/test"}
        self.brain = Mock()
        self.brain.generate.return_value = json.dumps({
            "solution": "Bila kabel letak sekali, mudah bersimpul. Cuba asingkan ikut kegunaan.",
            "image_idea": "Ambil foto sendiri kabel berselirat atas meja.",
        })
        self.pages = post.prepare_affiliate_pages(self.brain, self.product, "Wayar charger atas meja serabut betul 😩")
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(post, "STATE_FILE", Path(self.folder) / "state.json"))
        self.enterContext(patch.object(post, "memory"))
        self.pending = {**self.pages, "product": self.product, "page_one_id": "root",
                        "topic": "Kabel", "status": "page1_published"}
        self.state = post.load_state()
        self.state["pending_affiliate_threads"] = [self.pending]
        self.api = Mock()

    def test_link_and_photo_advice(self):
        self.assertEqual(self.pages["page_one_text"], "Wayar charger atas meja serabut betul 😩")
        self.assertFalse(self.pages["page_two_text"].startswith("Iklan: "))
        self.assertNotIn("https://", self.pages["page_two_text"])
        self.assertEqual(self.pages["page_three_text"].splitlines()[-2:],
                         ["Beli disini:", self.product["link"]])
        self.assertEqual(self.pages["page_three_text"].splitlines()[0], "Pautan berkomisen.")
        self.assertIn("foto sendiri", self.pages["image_idea"])
        self.assertNotIn(self.pages["image_idea"], self.pages["page_one_text"])

    def test_nested_replies_are_counted_as_one_affiliate_thread(self):
        self.api.create_reply.side_effect = [{"id": "two"}, {"id": "three"}]
        result = post.complete_pending_affiliate(self.api, self.brain, self.state, self.pending)
        self.assertEqual(self.api.create_reply.call_args_list[0].args, ("root", self.pages["page_two_text"]))
        self.assertEqual(self.api.create_reply.call_args_list[1].args, ("two", self.pages["page_three_text"]))
        self.assertIn("[PAGE 3 REPLY]", result)
        self.assertEqual(self.state["published"]["affiliate"], 1)
        self.assertFalse(self.state["pending_affiliate_threads"])
        self.assertEqual(self.state["affiliate_threads"][0]["page_three_id"], "three")

    def test_retry_recovers_page_three_without_duplicate(self):
        self.api.create_reply.side_effect = [{"id": "two"}, ThreadsAPIError("lost response")]
        with self.assertRaises(ThreadsAPIError):
            post.complete_pending_affiliate(self.api, self.brain, self.state, self.pending)
        self.assertEqual(self.pending["status"], "page3_sending")
        self.assertEqual(self.pending["page_two_id"], "two")
        self.api.get_post_replies.return_value = [
            {"username": post.settings.account_username, "id": "three", "text": self.pages["page_three_text"]}
        ]
        post.complete_pending_affiliate(self.api, self.brain, self.state, self.pending)
        self.assertEqual(self.api.create_reply.call_count, 2)
        self.assertEqual(self.state["published"]["affiliate"], 1)
        self.assertFalse(self.state["pending_affiliate_threads"])

    def test_invalid_solution_is_rejected(self):
        self.brain.generate.return_value = json.dumps({"solution": "Beli di https://example.com", "image_idea": "Ambil gambar meja."})
        with self.assertRaises(post.CaptionValidationError):
            post.prepare_affiliate_pages(self.brain, self.product, "Wayar berselirat 😩")


if __name__ == "__main__":
    unittest.main()
