# Network Cutover Retry Readiness Checker

[![Tests](https://github.com/iamsamrz/network-cutover-retry-readiness-checker/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/iamsamrz/network-cutover-retry-readiness-checker/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/iamsamrz/network-cutover-retry-readiness-checker)](https://github.com/iamsamrz/network-cutover-retry-readiness-checker/releases/latest)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#quick-start)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fiamsamrz%2Fnetwork-cutover-retry-readiness-checker%2Fcoverage-badge%2Fcoverage-badge.json)](https://github.com/iamsamrz/network-cutover-retry-readiness-checker/actions/workflows/tests.yml)

Review a revised network cutover before retrying it. The offline CLI combines the previous closeout, the revised window and rollback rehearsal, and prereq check results into a Markdown review or JSON blockers.

## Quick start

Use Python 3.9 or later from the repository root. The CLI uses the standard library.

```sh
python3 retry.py --closeout examples/closeout-report.json --plan examples/short-report.json \
  --rollback examples/rollback-report.json --checks examples/checks.json --format markdown
python3 retry.py --closeout examples/closeout-report.json --plan examples/corrected-report.json \
  --rollback examples/rollback-report.json --checks examples/checks.json --format json
```

In the fictional two-site retry, the previous cutover is closed and both replacement optics checks passed. The retry starts at 11:00 p.m. and finishes at 11:45 p.m. local time (UTC−05:00).

| Retry window | Rollback cutoff | Result |
| --- | --- | --- |
| Ends at midnight | 11:35 p.m. | BLOCKED, 10 minutes short |
| Ends at 12:10 a.m. | 11:45 p.m. | READY FOR RETRY, exact fit |

## Inputs and exit codes

- Use the JSON report from [Closeout Checker](https://github.com/iamsamrz/network-cutover-closeout-checker) for the preceding attempt. Its open items must be resolved, and the retry must start after its follow-up assessment.
- Supply the JSON report from [Change Window Planner](https://github.com/iamsamrz/network-change-window-planner). The planned finish must fall on or before the rollback cutoff.
- Supply a restored result from [Rollback Rehearsal](https://github.com/iamsamrz/network-rollback-rehearsal) for the retry plan.
- Supply current results from [Check Evaluator](https://github.com/iamsamrz/network-cutover-check-evaluator) for the retry prerequisites. The checker uses the evaluator’s pass, fail, and pending results. Collect and evaluate those observations for the retry when preparing the inputs.

Use reports associated with the same change and retry. Exit 0 means READY FOR RETRY, exit 1 means BLOCKED, and exit 2 means invalid input. The JSON report includes the retry start, planned finish, rollback cutoff, signed slack in seconds, and individual blockers. Output timestamps use UTC.

CI pins the four upstream v1.0.0 tools and regenerates both two-site cases. See the [changelog](CHANGELOG.md) and [contribution guide](CONTRIBUTING.md).
