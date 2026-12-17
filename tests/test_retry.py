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
