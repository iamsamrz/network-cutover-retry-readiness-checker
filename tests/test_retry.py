import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from retry import assess, main, read_json

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.closeout = read_json(EXAMPLES / "closeout-report.json")
        self.plan = read_json(EXAMPLES / "corrected-report.json")
        self.rehearsal = read_json(EXAMPLES / "rollback-report.json")
        self.checks = read_json(EXAMPLES / "checks.json")

    def test_two_site_demo_in_both_formats(self):
        for case, code, status, title, cutoff, slack in [
            ("short", 1, "blocked", "BLOCKED", "04:35", -600),
            ("corrected", 0, "ready_for_retry", "READY FOR RETRY", "04:45", 0),
        ]:
            with self.subTest(case=case):
                args = [
                    "--closeout", str(EXAMPLES / "closeout-report.json"),
                    "--plan", str(EXAMPLES / f"{case}-report.json"),
                    "--rollback", str(EXAMPLES / "rollback-report.json"),
                    "--checks", str(EXAMPLES / "checks.json"),
                ]
                result = subprocess.run([sys.executable, str(ROOT / "retry.py"), *args],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                for fmt in ("markdown", "json"):
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(main([*args, "--format", fmt]), code)
                    if fmt == "markdown":
                        self.assertEqual(out.getvalue(), result.stdout)
                        self.assertIn(f"**{title}**", result.stdout)
                        self.assertIn(f"Rollback cutoff: 2026-12-20T{cutoff}:00+00:00", result.stdout)
                    else:
                        report = json.loads(out.getvalue())
                        self.assertEqual(report["status"], status)
                        self.assertEqual(report["rollback_slack_seconds"], slack)
                        if code:
                            blocker, = report["blockers"]
                            self.assertEqual((blocker["code"], blocker["shortfall_seconds"]),
                                             ("short_window", 600))
                        else:
                            self.assertEqual(report["blockers"], [])

    def test_all_other_blockers_are_reported(self):
        self.closeout.update(status="open", open_items=[{"check": "Site B neighbor"}],
                             followup_at="2026-12-20T04:00:00Z")
        self.rehearsal.update(status="incomplete", differences=[{"key": "temporary VLAN"}])
        self.checks["checks"]["<Site B>"] = "pending"
        self.checks["checks"]["Site A replacement optics"] = "fail"
        report = assess(self.closeout, self.plan, self.rehearsal, self.checks)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual([item["code"] for item in report["blockers"]], [
            "previous_cutover_open", "retry_precedes_closeout", "rollback_incomplete",
            "check_unresolved", "check_unresolved",
        ])
        self.assertEqual([item["check_status"] for item in report["blockers"][-2:]],
                         ["pending", "fail"])

    def test_invalid_timestamps_and_inconsistent_statuses(self):
        sources = [self.closeout, self.plan, self.rehearsal, self.checks]
        for index, changes in [
            (0, {"status": "open"}), (0, {"open_items": {}}),
            (0, {"followup_at": None}), (0, {"followup_at": "2026-12-20T03:46:00"}),
            (1, {"rollback_slack_seconds": False}), (1, {"rollback_slack_seconds": 1}),
            (1, {"status": "insufficient_rollback_time"}), (1, {"timeline": []}),
            (1, {"timeline": {}}),
            (1, {"timeline": [{"start": "2026-12-20T04:45:00Z", "finish": "2026-12-20T04:45:00Z"}]}),
            (1, {"timeline": [{"start": "2026-12-20T04:00:00Z", "finish": "2026-12-20T04:44:00Z"}]}),
            (2, {"status": "incomplete"}), (2, {"differences": {}}),
            (3, {"checks": {}}), (3, {"checks": []}), (3, {"checks": {"x": "unknown"}}),
            (3, {"checks": {" ": "pass"}}),
        ]:
            args = sources.copy()
            args[index] = {**args[index], **changes}
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                assess(*args)

    def test_duplicate_json_writes_no_report(self):
        with tempfile.TemporaryDirectory() as folder:
            invalid = Path(folder) / "duplicate.json"
            invalid.write_text('{"a": 1, "a": 2}')
            args = [item for key in ("closeout", "plan", "rollback", "checks")
                    for item in (f"--{key}", str(invalid))]
            with contextlib.redirect_stderr(io.StringIO()) as error, contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(args), 2)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("duplicate JSON key", error.getvalue())
