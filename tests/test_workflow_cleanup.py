"""Workflow structure regressions for the Qalesya control plane."""

import unittest
from pathlib import Path

WORKFLOWS = Path(".github/workflows")


class WorkflowCleanupTests(unittest.TestCase):
    def test_master_supports_reply_only_mode(self):
        source = (WORKFLOWS / "threads-master-control.yml").read_text()
        self.assertIn("- own_replies", source)
        self.assertIn("mode: ${{ inputs.mode }}", source)
        self.assertIn("inputs.mode == 'all' && inputs.run_external", source)
        self.assertIn("inputs.mode == 'all' && inputs.run_company_meeting", source)

    def test_workers_read_fresh_main_under_shared_concurrency(self):
        for filename in ("threads-ai-control-center.yml", "threads-external-access.yml"):
            source = (WORKFLOWS / filename).read_text()
            self.assertIn("group: threads-ai-control-center", source)
            self.assertIn("ref: main", source)
        core = (WORKFLOWS / "threads-ai-control-center.yml").read_text()
        self.assertIn("$(git rev-parse HEAD)", core)
        self.assertIn("cron: '22,52 * * * *'", core)
        reply = core.split("      - name: Balas komen pada post sendiri")[1].split("      - name:")[
            0
        ]
        self.assertIn('ENABLE_AUTO_POST: "false"', reply)
        self.assertIn('ENABLE_OWN_REPLIES: "true"', reply)

    def test_external_state_save_requires_access(self):
        source = (WORKFLOWS / "threads-external-access.yml").read_text()
        save = source.split("      - name: Simpan rekod pembelajaran dan komen")[1].split(
            "      - name:"
        )[0]
        self.assertIn("steps.access.outputs.enabled == 'true'", save)


if __name__ == "__main__":
    unittest.main()
