import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from malaysia_topic_discovery import _keywords_from_posts
from memory import MY_TZ, Memory, caption_digest
from music_drafts import parse_chart, prepare, recent_topics, shortlist, update_results
from supabase_sync import load_state_files

NOW = datetime(2026, 12, 11, 12, tzinfo=MY_TZ)
TRACK = dict(rank=4, movement="+2", track_id="trk04", artist="Hazama", title="Sampai Mati")
CAPTION = "Kalau lagu ni keluar masa kemas bilik, korang nyanyi sekali ke? 🎧"
ROW = """<tr><td>4</td><td>+2</td><td><div><a href="../artist/art04.html">Hazama</a> -
<a href="../track/trk04.html">Sampai Mati</a> (w/ <a href="../artist/guest.html">Guest</a>)</div></td>
<td>500</td><td>4</td><td></td><td>81,400</td></tr>"""


class MusicTests(unittest.TestCase):
    def test_chart_credits_market_and_freshness(self):
        html = "<span>Spotify Daily Chart - Malaysia - 2026/12/09 | </span>" + ROW
        self.assertEqual(parse_chart(html, NOW.date()), ("2026-12-09", [TRACK]))
        for invalid in (
            html.replace("Malaysia", "Singapore"),
            html.replace("/09", "/07"),
            html.replace("/09", "/12"),
            html.replace(ROW, ""),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_chart(invalid, NOW.date())

    def test_local_topics_count_distinct_posts_and_expire(self):
        topics = _keywords_from_posts(
            [{"text": "muzik Muzik! https://music.com/hello @piano"}, {"text": "muzik #santai"}]
        )
        self.assertEqual(
            topics, [{"topic": "muzik", "mentions": 2}, {"topic": "santai", "mentions": 1}]
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "topics.json"
            path.write_text(
                json.dumps(
                    {
                        "source": "official_threads_keyword_search",
                        "generated_at": NOW.isoformat(),
                        "topics": topics,
                    }
                )
            )
            self.assertEqual(recent_topics(path, NOW), ["muzik"])
            self.assertEqual(recent_topics(path, NOW + timedelta(days=4)), [])

    def test_once_daily_validated_selection_and_sync(self):
        chart = Mock(return_value=("2026-12-09", [TRACK]))
        brain = Mock()
        # Reject an invented rank, and use official metadata for the next valid choice.
        brain.generate.side_effect = [
            json.dumps({"rank": 1, "caption": CAPTION}),
            json.dumps({"rank": 4, "caption": CAPTION, "title": "invented"}),
        ]
        factory = Mock(return_value=brain)
        state = {}
        for when in (NOW, NOW + timedelta(hours=5)):
            prepare(state, when, {}, chart, factory, topics=["muzik"])
        self.assertEqual(
            state["drafts"],
            [
                {
                    **TRACK,
                    "caption": CAPTION,
                    "day": "2026-12-11",
                    "chart_date": "2026-12-09",
                    "created_at": NOW.isoformat(),
                }
            ],
        )
        self.assertEqual(brain.generate.call_count, 2)
        self.assertIn('"muzik"', brain.generate.call_args.args[0])
        self.assertEqual(chart.call_count, 1)
        self.assertEqual(shortlist([TRACK], state["drafts"], NOW.date() + timedelta(days=7)), [])
        self.assertEqual(
            shortlist([TRACK], state["drafts"], NOW.date() + timedelta(days=8)), [TRACK]
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "music_drafts.json"
            path.write_text(json.dumps(state))
            self.assertEqual(load_state_files([path]), {"music_drafts": state})

    def test_deferred_chart_and_bad_captions_never_become_drafts(self):
        state, chart, brain = {}, Mock(side_effect=OSError("unavailable")), Mock()
        prepare(state, NOW, {}, chart, brain)
        prepare(state, NOW + timedelta(hours=3), {}, chart, brain)
        chart.assert_called_once()
        brain.assert_not_called()
        chart.side_effect = None
        chart.return_value = ("2026-12-09", [TRACK])
        brain.return_value.generate.return_value = json.dumps({"rank": 4, "caption": "Too short"})
        prepare(state, NOW + timedelta(hours=4), {}, chart, brain)
        self.assertEqual(state["drafts"], [])
        self.assertEqual(state["status"], "retry_pending")
        self.assertEqual(brain.return_value.generate.call_count, 2)

    def test_views_observation_uses_only_current_views_in_window(self):
        with tempfile.TemporaryDirectory() as folder:
            storage = Memory(Path(folder) / "memory.json")
            for age, metrics in [
                (22, {"views": 96}),
                (24, {"likes": 6}),
                (25, {"views": 0}),
                (27, {"views": 105}),
                (31, {"views": 120}),
            ]:
                with patch("memory.now_iso", return_value=(NOW + timedelta(hours=age)).isoformat()):
                    storage.record_performance(
                        "p", metrics, created_at=NOW.isoformat(), observed_text=CAPTION
                    )
                row = storage.load()["performance"][0]
                if age < 25:
                    self.assertNotIn("day_one", row)
            self.assertEqual(
                row["day_one"], {"views": 0, "observed_at": (NOW + timedelta(hours=25)).isoformat()}
            )
            self.assertEqual(row["metrics"]["views"], 120)
            self.assertEqual(row["caption_digest"], caption_digest(CAPTION))

    def test_unique_full_caption_match_and_comparable_median(self):
        post = dict(
            id="music",
            created_at=NOW.isoformat(),
            caption_digest=caption_digest(CAPTION),
            day_one={"views": 150, "observed_at": (NOW + timedelta(days=1)).isoformat()},
        )
        draft = dict(created_at=(NOW - timedelta(hours=1)).isoformat(), caption=CAPTION)
        account = {"performance": [post], "posts": []}
        for i, (days, hours, views, mode) in enumerate(
            [
                (1, -1, 0, "community"),
                (2, 0, 40, "community"),
                (3, 1, 60, "community"),
                (1, 5, 900, "community"),
                (40, 0, 900, "community"),
                (1, 0, 900, "affiliate"),
                (-1, 0, 900, "community"),
            ]
        ):
            stamp = NOW - timedelta(days=days) + timedelta(hours=hours)
            account["performance"].append(
                dict(id=str(i), created_at=stamp.isoformat(), day_one={"views": views})
            )
            account["posts"].append(dict(id=str(i), status="published", mode=mode))
        update_results([draft], account)
        self.assertEqual(
            (draft["result"]["comparisons"], draft["result"]["baseline_views"]), (3, 40)
        )
        account["posts"].pop(0)
        update_results([draft], account)
        self.assertNotIn("baseline_views", draft["result"])
        account["performance"].append(dict(post, id="second"))
        update_results([draft], account)
        self.assertNotIn("result", draft)
