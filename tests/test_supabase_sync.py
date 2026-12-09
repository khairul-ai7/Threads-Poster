import json
import tempfile
import unittest
from pathlib import Path

from supabase_sync import (
    load_state_files,
    merge_snapshot_data,
    normalize_supabase_url,
)


class SupabaseSyncTests(unittest.TestCase):
    def test_merge_preserves_other_dashboard_data(self):
        old = {"dashboard_settings": {"theme": "dark"}, "memory": {"old": True}}
        updates = {"post_state": {"published": {"affiliate": 2}}}
        result = merge_snapshot_data(
            old, updates, synced_at="2026-12-09T00:00:00+00:00"
        )
        self.assertEqual(result["dashboard_settings"], old["dashboard_settings"])
        self.assertEqual(result["post_state"], updates["post_state"])
        self.assertEqual(result["memory"], {"old": True})
        self.assertEqual(result["automation_sync"]["state_keys_updated"], ["post_state"])

    def test_unknown_file_is_ignored(self):
        self.assertEqual(load_state_files(["unknown.json"]), {})

    def test_company_state_is_included_in_supabase_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "company_state.json"
            expected = {"active_charter": {"version": 1}, "meetings": []}
            path.write_text(json.dumps(expected), encoding="utf-8")
            self.assertEqual(
                load_state_files([str(path)]),
                {"company_state": expected},
            )

    def test_supabase_url_accepts_one_trailing_slash(self):
        self.assertEqual(
            normalize_supabase_url(" https://project-ref.supabase.co/ "),
            "https://project-ref.supabase.co",
        )

    def test_supabase_url_rejects_dashboard_or_non_project_urls(self):
        for value in (
            "https://supabase.com/dashboard/project/project-ref",
            "http://project-ref.supabase.co",
            "https://project-ref.supabase.co/rest/v1",
            "project-ref.supabase.co",
            "",
        ):
            with self.subTest(value=value):
                with self.assertRaises(RuntimeError):
                    normalize_supabase_url(value)


if __name__ == "__main__":
    unittest.main()
