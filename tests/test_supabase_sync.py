import unittest
from supabase_sync import merge_snapshot_data, load_state_files

class SupabaseSyncTests(unittest.TestCase):
    def test_merge_preserves_other_dashboard_data(self):
        old={"dashboard_settings":{"theme":"dark"},"memory":{"old":True}}
        updates={"post_state":{"published":{"affiliate":2}}}
        result=merge_snapshot_data(old,updates,synced_at="2026-12-09T00:00:00+00:00")
        self.assertEqual(result["dashboard_settings"],old["dashboard_settings"])
        self.assertEqual(result["post_state"],updates["post_state"])
        self.assertEqual(result["memory"],{"old":True})
        self.assertEqual(result["automation_sync"]["state_keys_updated"],["post_state"])
    def test_unknown_file_is_ignored(self):
        self.assertEqual(load_state_files(["unknown.json"]),{})
if __name__ == "__main__":
    unittest.main()
