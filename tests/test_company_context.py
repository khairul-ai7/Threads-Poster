import json
import tempfile
import unittest
from pathlib import Path

from company_context import company_context_text, load_company_context


class CompanyContextTests(unittest.TestCase):
    def test_active_charter_and_recent_lessons_are_read_without_mutation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "company_state.json"
            original = {
                "active_charter": {"version": 3, "priority_order": ["views"]},
                "decisions": [{"decision": {"approved_tests": ["short hooks"]}}],
                "lessons": [{"lesson": {"measured_metrics": {"views": 50}}}],
            }
            path.write_text(json.dumps(original), encoding="utf-8")
            result = load_company_context(path)
            rendered = company_context_text(path)
            after = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(result["active_charter"]["version"], 3)
        self.assertEqual(result["recent_decisions"][0]["decision"]["approved_tests"], ["short hooks"])
        self.assertEqual(result["recent_lessons"][0]["lesson"]["measured_metrics"]["views"], 50)
        self.assertIn("active_charter", rendered)
        self.assertEqual(after, original)

    def test_older_stored_charter_uses_current_code_charter_without_rewriting_history(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "company_state.json"
            original = {"active_charter": {"version": 2}, "decisions": [], "lessons": []}
            path.write_text(json.dumps(original), encoding="utf-8")
            result = load_company_context(path)
            after = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(result["active_charter"]["version"], 3)
        self.assertEqual(after, original)

    def test_missing_company_state_uses_current_charter_and_empty_history(self):
        with tempfile.TemporaryDirectory() as folder:
            result = load_company_context(Path(folder) / "missing.json")
        self.assertEqual(result["active_charter"]["version"], 3)
        self.assertEqual(result["recent_decisions"], [])
        self.assertEqual(result["recent_lessons"], [])


if __name__ == "__main__":
    unittest.main()
