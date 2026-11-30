#!/usr/bin/env python3
"""Harbor v0.25.x verifier & exact Innodata Hackathon reward calculator.

Reward formula (from Innodata AI Hackathon Participant Guide):
- If ANY regression test fails (either in pass_to_pass.json or the full upstream suite):
    reward = 0.0
- Else if ALL feature tests in fail_to_pass.json pass:
    reward = 1.0
- Else:
    reward = passed_fail_to_pass / total_fail_to_pass

Uses a lightweight pytest plugin (`pytest_runtest_logreport`) to capture exact
per-nodeid outcomes (including every parametrized test case) while also emitting
standard Harbor CTRF reports.

Writes:
- <LOG_DIR>/reward.txt    (numeric float consumed by Harbor Verifier)
- <LOG_DIR>/report.json   (detailed machine-readable grading breakdown)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

_RUNNER_SNIPPET = r"""
import json, sys, pytest

out_json = sys.argv[1]
pytest_args = sys.argv[2:]

class _NodeRecorder:
    def __init__(self):
        self.outcomes = {}

    def pytest_runtest_logreport(self, report):
        nid = report.nodeid.replace("\\", "/")
        if report.when == "call":
            if getattr(report, "wasxfail", None):
                self.outcomes[nid] = "xfailed" if report.outcome == "skipped" else report.outcome
            else:
                self.outcomes[nid] = report.outcome
        elif report.when == "setup" and report.outcome != "passed":
            if getattr(report, "wasxfail", None):
                self.outcomes[nid] = "xfailed"
            else:
                self.outcomes[nid] = report.outcome
        elif report.when == "teardown" and report.outcome == "failed":
            self.outcomes[nid] = "failed"

rec = _NodeRecorder()
rc = int(pytest.main(pytest_args, plugins=[rec]))
with open(out_json, "w", encoding="utf-8", newline="\n") as fh:
    json.dump(rec.outcomes, fh)
raise SystemExit(rc)
"""


def _normalize_node_id(node_id: str, tests_dir: Path, repo_dir: Path) -> str:
    """Normalize a pytest node ID to its canonical relative POSIX form."""
    norm = node_id.replace("\\", "/")
    for prefix_path in (tests_dir, repo_dir):
        prefix = prefix_path.as_posix().rstrip("/") + "/"
        if norm.startswith(prefix):
            norm = norm[len(prefix) :]
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _run_pytest_exact(
    python_exe: str,
    cwd: Path,
    targets: list[str],
    outcomes_path: Path,
    ctrf_path: Path,
    extra_args: list[str] | None = None,
) -> tuple[int, dict[str, str], str]:
    """Execute pytest in a clean subprocess recording exact per-nodeid outcomes + CTRF."""
    cmd = [
        python_exe,
        "-c",
        _RUNNER_SNIPPET,
        str(outcomes_path),
        "--ctrf",
        str(ctrf_path),
        "-q",
        "--tb=short",
        *(extra_args or []),
        *targets,
    ]
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    outcomes: dict[str, str] = {}
    if outcomes_path.is_file():
        outcomes = json.loads(outcomes_path.read_text(encoding="utf-8"))
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    return proc.returncode, outcomes, combined


def _match_outcome(
    expected_id: str,
    outcomes: dict[str, str],
    tests_dir: Path,
    repo_dir: Path,
) -> str | None:
    """Resolve expected node ID against exact pytest nodeid outcomes."""
    expected_norm = _normalize_node_id(expected_id, tests_dir, repo_dir)
    expected_base = Path(expected_norm.split("::", 1)[0]).name
    expected_suffix = (
        expected_norm.split("::", 1)[1] if "::" in expected_norm else ""
    )

    for raw_name, status in outcomes.items():
        cand = _normalize_node_id(raw_name, tests_dir, repo_dir)
        if cand == expected_norm:
            return status
        if "::" in cand:
            cand_file, cand_suffix = cand.split("::", 1)
            if (
                Path(cand_file).name == expected_base
                and cand_suffix == expected_suffix
                and (
                    cand.endswith(expected_norm)
                    or expected_norm.endswith(cand)
                    or cand_file == expected_norm.split("::", 1)[0]
                )
            ):
                return status
    return None


def compute_reward(
    f2p_expected: list[str],
    f2p_outcomes: dict[str, str],
    p2p_expected: list[str],
    p2p_outcomes: dict[str, str],
    p2p_returncode: int,
    tests_dir: Path,
    repo_dir: Path,
) -> dict[str, Any]:
    """Compute exact hackathon reward and detailed test diagnostics."""
    f2p_results: dict[str, str] = {}
    for node_id in f2p_expected:
        status = _match_outcome(node_id, f2p_outcomes, tests_dir, repo_dir)
        f2p_results[node_id] = status or "missing"

    f2p_passed = sum(1 for s in f2p_results.values() if s == "passed")
    f2p_total = len(f2p_expected)

    p2p_results: dict[str, str] = {}
    for node_id in p2p_expected:
        status = _match_outcome(node_id, p2p_outcomes, tests_dir, repo_dir)
        p2p_results[node_id] = status or "missing"

    p2p_passed = sum(1 for s in p2p_results.values() if s == "passed")
    p2p_total = len(p2p_expected)

    suite_failed_tests = [
        name for name, status in p2p_outcomes.items() if status == "failed"
    ]
    missing_or_failed_p2p = [
        nid for nid, status in p2p_results.items() if status != "passed"
    ]

    regression_failed = len(suite_failed_tests) + len(
        [nid for nid in missing_or_failed_p2p if nid not in suite_failed_tests]
    )
    if p2p_returncode not in (0,) and regression_failed == 0:
        regression_failed = 1

    if regression_failed > 0 or f2p_total == 0:
        reward = 0.0
    elif f2p_passed == f2p_total:
        reward = 1.0
    else:
        reward = round(f2p_passed / f2p_total, 6)

    return {
        "reward": reward,
        "fail_to_pass": {
            "passed": f2p_passed,
            "total": f2p_total,
            "details": f2p_results,
        },
        "pass_to_pass": {
            "passed": p2p_passed,
            "total": p2p_total,
            "suite_total_observed": len(p2p_outcomes),
            "suite_failed_tests": suite_failed_tests,
            "missing_or_failed_declared": missing_or_failed_p2p,
            "pytest_returncode": p2p_returncode,
        },
        "regression_failed": regression_failed,
    }


def main() -> int:
    tests_dir = Path(os.environ.get("HARBOR_TESTS_DIR", "/tests")).resolve()
    repo_dir = Path(os.environ.get("HARBOR_REPO_DIR", "/app")).resolve()
    log_dir = Path(os.environ.get("HARBOR_LOG_DIR", "/logs/verifier")).resolve()
    python_exe = os.environ.get("HARBOR_PYTHON_EXE", sys.executable)

    log_dir.mkdir(parents=True, exist_ok=True)

    f2p_expected: list[str] = json.loads(
        (tests_dir / "fail_to_pass.json").read_text(encoding="utf-8")
    )
    p2p_expected: list[str] = json.loads(
        (tests_dir / "pass_to_pass.json").read_text(encoding="utf-8")
    )

    feature_test_files = sorted(str(p) for p in tests_dir.glob("test_feature_*.py"))
    if not feature_test_files:
        (log_dir / "reward.txt").write_text("0.0\n", encoding="utf-8", newline="\n")
        return 1

    with tempfile.TemporaryDirectory(prefix="harbor-grade-") as tmp:
        tmp_path = Path(tmp)
        f2p_outcomes_path = tmp_path / "f2p_outcomes.json"
        p2p_outcomes_path = tmp_path / "p2p_outcomes.json"
        f2p_ctrf = log_dir / "ctrf_fail_to_pass.json"
        p2p_ctrf = log_dir / "ctrf_pass_to_pass.json"

        # 1. Run new feature tests (fail_to_pass)
        f2p_rc, f2p_outcomes, f2p_output = _run_pytest_exact(
            python_exe=python_exe,
            cwd=repo_dir,
            targets=feature_test_files,
            outcomes_path=f2p_outcomes_path,
            ctrf_path=f2p_ctrf,
            extra_args=["-o", "addopts="],
        )

        # 2. Run upstream regression tests (pass_to_pass)
        p2p_mode = os.environ.get("HARBOR_REGRESSION_SCOPE", "full")
        if p2p_mode == "declared":
            p2p_targets = sorted(
                {nid.split("::", 1)[0] for nid in p2p_expected if "::" in nid}
            )
        else:
            p2p_targets = ["tests"]

        p2p_rc, p2p_outcomes, p2p_output = _run_pytest_exact(
            python_exe=python_exe,
            cwd=repo_dir,
            targets=p2p_targets,
            outcomes_path=p2p_outcomes_path,
            ctrf_path=p2p_ctrf,
            extra_args=["-c", "pyproject.toml", "--rootdir=.", "-m", "not stress"],
        )

    summary = compute_reward(
        f2p_expected=f2p_expected,
        f2p_outcomes=f2p_outcomes,
        p2p_expected=p2p_expected,
        p2p_outcomes=p2p_outcomes,
        p2p_returncode=p2p_rc,
        tests_dir=tests_dir,
        repo_dir=repo_dir,
    )
    summary["f2p_pytest_returncode"] = f2p_rc
    summary["f2p_output_tail"] = f2p_output[-4000:]
    summary["p2p_output_tail"] = p2p_output[-4000:]

    (log_dir / "reward.txt").write_text(
        f"{summary['reward']}\n", encoding="utf-8", newline="\n"
    )
    (log_dir / "report.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    print(
        f"[harbor-grade] reward={summary['reward']} "
        f"f2p={summary['fail_to_pass']['passed']}/{summary['fail_to_pass']['total']} "
        f"p2p={summary['pass_to_pass']['passed']}/{summary['pass_to_pass']['total']} "
        f"regression_failed={summary['regression_failed']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
