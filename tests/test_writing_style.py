import json
import unittest
from unittest.mock import patch

from ai_brain import AIBrain
from follow_for_follow import generate_invitation
from music_drafts import choose_draft
from post import generate_caption
from writing_style import casual_style_issue


class PublicWritingStyleTests(unittest.TestCase):
    def setUp(self):
        self.brain = AIBrain(api_key="test-key")

    def test_style_respects_everyday_words_and_ignores_case_and_line_breaks(self):
        for text in (
            "Sedap juga makan sup panas masa hujan.",
            "Pandan wangi, bau dia best bila masuk dalam nasi.",
            "Terima kasih, yang ni memang senang nak cari!",
            "Bila family datang rumah, meja pun tak cukup.",
            "Cek saiz dulu, baru senang nak pilih.",
        ):
            with self.subTest(text=text):
                self.assertIsNone(casual_style_issue(text))
        for text in (
            "APAKAH pilihan korang?",
            "Sehubungan\n dengan itu, jom komen.",
            "Terima kasih atas maklum balas yang diberi.",
            "Bagi memudahkan urusan, pilih beg ini.",
            "Pastikan ukuran bersesuaian.",
            "Bila saudara datang makan, guna meja ni.",
            "Produk ini sangat praktikal.",
        ):
            with self.subTest(text=text):
                self.assertIsNotNone(casual_style_issue(text))

    def test_captions_get_the_correction_even_with_long_learning_context(self):
        for mode, life in (("affiliate", None), ("community", None), ("community", "Kerja")):
            product = {"name": "Beg kerja"} if mode == "affiliate" else None
            with (
                self.subTest(mode=mode, life=life),
                patch("post.make_topic", return_value="Beg kerja"),
                patch("post.build_context", return_value="x" * 8000),
                patch.object(self.brain, "research_affiliate_product", return_value="Beg kerja"),
                patch.object(
                    self.brain,
                    "generate",
                    side_effect=[
                        "Sila nyatakan apa yang selalu ada dalam beg kerja. 🎒",
                        "Apa benda paling random dalam beg kerja korang? 🎒",
                    ],
                ) as generate,
            ):
                caption, _ = generate_caption(self.brain, mode, product, [], life_topic=life)
                self.assertEqual(caption, "Apa benda paling random dalam beg kerja korang? 🎒")
                self.assertIn(
                    "Bahasa terlalu formal pada frasa “Sila nyatakan”", generate.call_args.args[0]
                )

    def test_music_and_follower_invitations_retry_formal_copy(self):
        track = {"rank": 4, "title": "Lagu Satu", "artist": "Penyanyi"}
        casual = "Lagu ni masuk playlist balik kampung korang tak? 🎧"
        picks = [
            json.dumps({"rank": 4, "caption": text})
            for text in ("Apakah lagu pilihan anda ketika memandu? 🎧", casual)
        ]
        with patch.object(self.brain, "generate", side_effect=picks) as generate:
            self.assertEqual(choose_draft(self.brain, [track], [], [], [])["caption"], casual)
            self.assertIn("Bahasa terlalu formal", generate.call_args.args[0])

        invitation = "Jom follow sini, dah follow komen DONE ya 🤝"
        with patch.object(
            self.brain, "generate", side_effect=["Sila nyatakan DONE selepas follow 🤝", invitation]
        ) as generate:
            self.assertEqual(generate_invitation(self.brain), invitation)
            self.assertIn("Bahasa terlalu formal", generate.call_args.args[0])

    def test_replies_retry_only_style_and_skip_unresolved_drafts(self):
        formal = "Terima kasih atas pertanyaan tentang lagu tersebut."
        casual = "Yang versi live tu lagi sedap dengar pakai earphone."
        with patch.object(self.brain, "generate", side_effect=[formal, casual]) as generate:
            self.assertEqual(self.brain.draft_reply("Yang versi live tu macam mana?"), casual)
            self.assertIn("Bahasa terlalu formal", generate.call_args.args[0])
        with patch.object(self.brain, "generate", return_value=formal) as generate:
            self.assertEqual(self.brain.draft_comment("Yang versi live tu macam mana?"), "SKIP")
            self.assertEqual(generate.call_count, 2)
        for rejected in ("SKIP", "Sila nyatakan nombor di https://example.com"):
            with patch.object(self.brain, "generate", return_value=rejected) as generate:
                self.assertEqual(self.brain.draft_reply("Yang versi live tu macam mana?"), "SKIP")
                generate.assert_called_once()
