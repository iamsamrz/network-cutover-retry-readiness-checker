"""Check whether a revised network cutover is ready for a retry."""

import argparse
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import sys


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("timestamps must include a UTC offset")
    parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if parsed.utcoffset() is None:
        raise ValueError("timestamps must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key}")
        obj[key] = value
    return obj


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def assess(closeout, plan, rehearsal, observations):
    closed_at = timestamp(closeout["followup_at"])
    open_items = closeout["open_items"]
    if (not isinstance(open_items, list)
            or closeout["status"] != ("open" if open_items else "ready_to_close")):
        raise ValueError("closeout status conflicts with its open items")

    deadline = timestamp(plan["rollback_deadline"])
    finish = timestamp(plan["planned_finish"])
    slack = (deadline - finish).total_seconds()
    if (type(plan["rollback_slack_seconds"]) is not int
            or plan["rollback_slack_seconds"] != slack
            or plan["status"] != ("fits" if slack >= 0 else "insufficient_rollback_time")):
        raise ValueError("planner status, timestamps, and slack disagree")
    rows = plan["timeline"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("planner report must contain a task timeline")
    spans = [(timestamp(row["start"]), timestamp(row["finish"])) for row in rows]
    if any(start >= end for start, end in spans) or max(end for _, end in spans) != finish:
        raise ValueError("task timeline conflicts with the reported planned finish")
    start = min(begins for begins, _ in spans)

    differences = rehearsal["differences"]
    if (not isinstance(differences, list)
            or rehearsal["status"] != ("incomplete" if differences else "restored")):
        raise ValueError("rehearsal status conflicts with its differences")
    checks = observations["checks"]
    if not isinstance(checks, dict) or not checks or any(
        not name.strip() or result not in ("pass", "fail", "pending")
        for name, result in checks.items()
    ):
        raise ValueError("checks must contain named pass, fail, or pending results")

    blockers = []
    if open_items:
        blockers.append({"code": "previous_cutover_open",
                         "reason": "The previous cutover still has open closeout items."})
    if start <= closed_at:
        blockers.append({"code": "retry_precedes_closeout",
                         "reason": "The retry starts at or before the previous closeout assessment."})
    if slack < 0:
        blockers.append({"code": "short_window", "shortfall_seconds": int(-slack),
                         "reason": f"The planned finish is {int(-slack)} seconds past the rollback cutoff."})
    if differences:
        blockers.append({"code": "rollback_incomplete",
                         "reason": "The retry rollback rehearsal did not restore its baseline."})
    for name, result in sorted(checks.items()):
        if result != "pass":
            blockers.append({"code": "check_unresolved", "check": name, "check_status": result,
                             "reason": f"{name} is {result}."})
    return {
        "status": "blocked" if blockers else "ready_for_retry",
        "retry_start": start.isoformat(),
        "planned_finish": finish.isoformat(),
        "rollback_deadline": deadline.isoformat(),
        "rollback_slack_seconds": int(slack),
        "blockers": blockers,
    }


def markdown_text(value):
    return "".join("\\" + char if char in "\\`*_{}[]~|" else char
                   for char in escape(" ".join(value.split()), quote=False))


def markdown(report):
    label = "BLOCKED" if report["blockers"] else "READY FOR RETRY"
    lines = [
        "# Network cutover retry readiness", "", f"**{label}**", "",
        f"- Retry starts: {report['retry_start']}",
        f"- Planned finish: {report['planned_finish']}",
        f"- Rollback cutoff: {report['rollback_deadline']}",
        f"- Rollback slack in seconds: {report['rollback_slack_seconds']}",
        "", "## Blockers", "",
    ]
    lines.extend([f"- {markdown_text(item['reason'])}" for item in report["blockers"]]
                 or ["No blockers found."])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("closeout", "plan", "rollback", "checks"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    args = parser.parse_args(argv)
    try:
        report = assess(read_json(args.closeout), read_json(args.plan),
                        read_json(args.rollback), read_json(args.checks))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        print(f"Invalid retry input: {exc}", file=sys.stderr)
        return 2
    print(markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
    return int(bool(report["blockers"]))


if __name__ == "__main__":
    sys.exit(main())
