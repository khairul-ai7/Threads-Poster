import unittest
from follow_for_follow import generate_invitation, looks_like_follow_claim, normalized_username


class FakeBrain:
    def __init__(self, result): self.result = result; self.prompt = ""

    def generate(self, prompt, temperature=0.7, max_tokens=900):
        self.prompt = prompt
        return self.result

    @staticmethod
    def clean_text(value): return str(value).strip()


class FollowForFollowTests(unittest.TestCase):
    def test_done_detection(self):
        for value in ("DONE", "done follow", "dah follow", "sudah follow", "followed", "settle"):
            self.assertTrue(looks_like_follow_claim(value))

    def test_unrelated_comments_are_ignored(self):
        for value in ("hi semua", "cantik post", "setuju sangat"):
            self.assertFalse(looks_like_follow_claim(value))

    def test_username_normalization(self):
        self.assertEqual(normalized_username("@Contoh_User"), "contoh_user")

    def test_invitation_uses_gemini_and_discloses_manual_followback(self):
        brain = FakeBrain("Jom tambah geng Threads! Follow & komen DONE ya. Follow-back aku semak manual 🤝")
        self.assertIn("DONE", generate_invitation(brain))
        self.assertIn("manual", brain.prompt.lower())

    def test_invitation_rejects_links(self):
        with self.assertRaises(Exception):
            generate_invitation(FakeBrain("https://example.com"))


if __name__ == "__main__":
    unittest.main()
