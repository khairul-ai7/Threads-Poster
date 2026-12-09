import unittest

from follow_for_follow import looks_like_follow_claim, normalized_username


class FollowForFollowTests(unittest.TestCase):
    def test_detects_common_done_phrases(self):
        for value in ("DONE", "done follow", "dah follow", "sudah follow", "followed", "settle"):
            with self.subTest(value=value):
                self.assertTrue(looks_like_follow_claim(value))

    def test_ignores_unrelated_comments(self):
        for value in ("hi semua", "cantik post", "setuju sangat"):
            with self.subTest(value=value):
                self.assertFalse(looks_like_follow_claim(value))

    def test_username_normalization(self):
        self.assertEqual(normalized_username("@Contoh_User"), "contoh_user")


if __name__ == "__main__":
    unittest.main()
