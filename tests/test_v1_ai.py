import unittest
from unittest.mock import patch

from ai_brain import GeminiError
from config import settings
from engage import MAX_PER_DAY, MAX_PER_RUN, is_external_author
from learn import is_external_post
from post import generate_caption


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

    def test_gemini_failure_never_uses_a_local_caption_template(self):
        class OfflineGemini:
            def draft_post(self, **kwargs):
                raise GeminiError("Gemini is unavailable")

        with patch("post.make_topic", return_value="topik ujian"), patch(
            "post.build_context", return_value="{}"
        ):
            with self.assertRaises(GeminiError):
                generate_caption(OfflineGemini(), "community", None, [])


if __name__ == "__main__":
    unittest.main()
