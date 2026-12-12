import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from company_ai import (
    ROLE_ORDER,
    CompanyStateStore,
    ThreadsAICompany,
    dry_run_summary,
)


class FakeBrain:
    def __init__(self, name):
        self.name = name
        self.calls = []

    def generate(self, prompt, temperature=0.7, max_tokens=900):
        self.calls.append(prompt)
        return json.dumps(
            {
                "worker": self.name,
                "stage_result": "Cadangan ujian berdasarkan data yang tersedia.",
                "approved_tests": ["Uji post pendek"],
                "reasons": ["Perlu ukur dahulu"],
            },
            ensure_ascii=False,
        )


class ThreadsAICompanyTests(unittest.TestCase):
    def test_dry_run_never_calls_api_or_publishes(self):
        result = dry_run_summary()
        self.assertEqual(result["mode"], "dry_run_no_api_calls")
        self.assertFalse(result["publishing_enabled"])
        self.assertEqual(len(result["workers"]), 4)
        self.assertEqual(result["followers"]["baseline"], 61)

    def test_company_requires_all_four_roles(self):
        with self.assertRaises(ValueError):
            ThreadsAICompany({"ceo": FakeBrain("ceo")})

    def test_meeting_runs_five_stages_and_persists_shared_memory(self):
        with tempfile.TemporaryDirectory() as folder:
            store = CompanyStateStore(Path(folder) / "company_state.json")
            workers = {role: FakeBrain(role) for role in ROLE_ORDER}
            company = ThreadsAICompany(workers, store)
            result = company.run_meeting(
                metrics={"views": 12, "likes": 2, "replies": 1},
                audience_context={"language": "Malaysian casual"},
            )
            saved = store.load()

        self.assertEqual(result["status"], "plan_ready_not_published")
        self.assertEqual(len(saved["meetings"]), 1)
        self.assertEqual(len(saved["decisions"]), 1)
        self.assertEqual(len(saved["lessons"]), 1)
        self.assertEqual(len(workers["ceo"].calls), 2)
        self.assertEqual(len(workers["manager"].calls), 1)
        self.assertEqual(len(workers["content"].calls), 1)
        self.assertEqual(len(workers["growth"].calls), 1)

    def test_onboarding_resets_active_context_but_preserves_old_history(self):
        with tempfile.TemporaryDirectory() as folder:
            store = CompanyStateStore(Path(folder) / "company_state.json")
            store.save(
                {
                    "meetings": [{"id": "old-meeting"}],
                    "lessons": [{"lesson": "STALE_INSTRUCTION_SHOULD_NOT_ENTER_ONBOARDING"}],
                    "decisions": [{"decision": "OLD_DECISION"}],
                    "worker_scores": {},
                }
            )
            workers = {role: FakeBrain(role) for role in ROLE_ORDER}
            company = ThreadsAICompany(workers, store)
            result = company.run_onboarding_meeting(
                metrics={"availability": "no_verified_analytics_yet"},
                audience_context={"followers_goal": 10000},
            )
            saved = store.load()

        self.assertEqual(result["meeting_type"], "staff_onboarding_and_context_reset")
        self.assertEqual(result["status"], "onboarding_complete_plan_only")
        self.assertTrue(result["context_reset"]["active_context_replaced"])
        self.assertTrue(result["context_reset"]["legacy_history_preserved"])
        self.assertEqual(len(saved["meetings"]), 2)
        self.assertEqual(saved["meetings"][0]["id"], "old-meeting")
        self.assertEqual(
            saved["lessons"][0]["lesson"], "STALE_INSTRUCTION_SHOULD_NOT_ENTER_ONBOARDING"
        )
        self.assertEqual(saved["decisions"][0]["decision"], "OLD_DECISION")
        self.assertEqual(saved["active_charter"]["priority_order"][0], "views_and_discovery")
        self.assertEqual(len(workers["ceo"].calls), 2)
        self.assertEqual(len(workers["manager"].calls), 1)
        self.assertEqual(len(workers["content"].calls), 1)
        self.assertEqual(len(workers["growth"].calls), 2)
        for role in ROLE_ORDER:
            combined_prompts = "\\n".join(workers[role].calls)
            self.assertNotIn("STALE_INSTRUCTION_SHOULD_NOT_ENTER_ONBOARDING", combined_prompts)
            self.assertIn("views_and_discovery", combined_prompts)

    def test_latest_analytics_loads_real_report_and_missing_data_is_not_zero(self):
        from company_ai import load_latest_analytics

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "analytics_history.json"
            missing = load_latest_analytics(path)
            self.assertEqual(missing["availability"], "no_verified_analytics_yet")
            path.write_text(
                json.dumps(
                    [
                        {
                            "generated_at": "2026-12-09T19:00:00+08:00",
                            "learning": {
                                "measured_posts": 3,
                                "owned_post_metrics_totals": {"views": 47},
                            },
                            "engagement": {"public_posts_reviewed": 2},
                        }
                    ]
                ),
                encoding="utf-8",
            )
            loaded = load_latest_analytics(path)
        self.assertEqual(loaded["availability"], "verified_report_loaded")
        self.assertEqual(loaded["learning"]["owned_post_metrics_totals"]["views"], 47)
        self.assertNotIn("likes", loaded["learning"]["owned_post_metrics_totals"])

    def test_existing_shared_api_key_builds_all_four_workers(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "existing-key"}, clear=True):
            with patch("company_ai.AIBrain") as brain:
                company = ThreadsAICompany.from_environment()
        self.assertEqual(set(company.workers), set(ROLE_ORDER))
        self.assertEqual(brain.call_count, 4)
        self.assertTrue(
            all(call.kwargs["api_key"] == "existing-key" for call in brain.call_args_list)
        )

    def test_role_specific_key_overrides_shared_key(self):
        env = {"GEMINI_API_KEY": "shared-key", "GEMINI_API_KEY_CONTENT": "content-key"}
        with patch.dict("os.environ", env, clear=True):
            with patch("company_ai.AIBrain") as brain:
                ThreadsAICompany.from_environment()
        keys = [call.kwargs["api_key"] for call in brain.call_args_list]
        self.assertEqual(keys, ["shared-key", "shared-key", "content-key", "shared-key"])

    def test_missing_api_secrets_fail_closed(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(RuntimeError) as caught:
                ThreadsAICompany.from_environment()
        self.assertIn("GEMINI_API_KEY", str(caught.exception))

    def test_json_parser_tolerates_unescaped_control_characters_in_strings(self):
        from company_ai import _parse_json_object

        parsed = _parse_json_object('{"message": "baris pertama\nbaris kedua"}', "test")
        self.assertEqual(parsed["message"], "baris pertama\nbaris kedua")

    def test_json_parser_rejects_non_object(self):
        from ai_brain import GeminiError
        from company_ai import _parse_json_object

        with self.assertRaises(GeminiError):
            _parse_json_object('["not", "an", "object"]', "test")


if __name__ == "__main__":
    unittest.main()
