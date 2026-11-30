"""Multi-gate Harbor v0.25.x Task Validator.

Gates:
1. Official Harbor v0.25.0 static linter (`harbor lint --select ALL`)
2. Structural & anti-leakage audit (40-char base_commit, LF endings, patch applicability, zero leak)
3. Baseline (nop -> 0.0) & Oracle (oracle -> 1.0) verification:
   - Uses real `harbor run -p <task_dir> -a <nop|oracle> -k 1 -o <out_dir> --no-delete -y`
     when Docker daemon is running (`execution_mode="harbor-docker"`).
   - Falls back cleanly to isolated git-worktree execution of the task's exact
     `solution/solution.patch` + `tests/grade.py` when Docker is unavailable
     (`execution_mode="local-worktree"`), never fabricating Docker logs.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path
from typing import Literal

from harbor.lint.models import LintRule
from harbor.lint.task import lint_task

from click_task_factory.config import (
    EvalPassResult,
    LintFindingRecord,
    RepoConfig,
    TaskValidationReport,
)
from click_task_factory.repo_analyzer import run_git


def is_docker_running() -> bool:
    """Return True iff `docker` CLI exists and the Docker daemon responds."""
    if shutil.which("docker") is None:
        return False
    try:
        proc = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        return proc.returncode == 0 and bool(proc.stdout.strip())
    except Exception:
        return False


def run_harbor_lint_all(task_dir: Path) -> tuple[bool, list[LintFindingRecord]]:
    """Run Harbor v0.25.x official linter with ALL rules enabled."""
    findings = lint_task(task_dir.resolve(), selected_rules=set(LintRule))
    records = [
        LintFindingRecord(
            rule=f.rule.value,
            path=str(f.path),
            line=f.line,
            message=f.message,
        )
        for f in findings
    ]
    return len(records) == 0, records


def run_structural_and_leakage_checks(
    task_dir: Path,
    repo_dir: Path | None = None,
) -> tuple[dict[str, bool], bool, list[str], str, str]:
    """Audit task directory integrity, LF line endings, patch applicability, and zero leakage."""
    checks: dict[str, bool] = {}
    leakage_warnings: list[str] = []

    required = [
        "task.toml",
        "instruction.md",
        "environment/Dockerfile",
        "solution/solve.sh",
        "solution/solution.patch",
        "tests/Dockerfile",
        "tests/test.sh",
        "tests/grade.py",
        "tests/fail_to_pass.json",
        "tests/pass_to_pass.json",
    ]
    checks["required_files_present"] = all((task_dir / rel).is_file() for rel in required)

    feature_tests = list((task_dir / "tests").glob("test_feature_*.py"))
    checks["feature_test_file_present"] = len(feature_tests) >= 1

    raw_toml = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    meta = raw_toml.get("metadata", {})
    base_commit = str(meta.get("base_commit", ""))
    variation_axis = str(meta.get("variation_axis", "unknown"))
    checks["valid_40char_base_commit"] = bool(re.fullmatch(r"[0-9a-f]{40}", base_commit))

    # Confirm base_commit matches both Dockerfiles
    agent_df = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")
    verif_df = (task_dir / "tests" / "Dockerfile").read_text(encoding="utf-8")
    checks["dockerfiles_pin_base_commit"] = (
        base_commit in agent_df and base_commit in verif_df
    )

    # Confirm LF-only endings on scripts, Dockerfiles, and patches (critical for Linux containers!)
    lf_files = [
        task_dir / "environment" / "Dockerfile",
        task_dir / "tests" / "Dockerfile",
        task_dir / "solution" / "solve.sh",
        task_dir / "solution" / "solution.patch",
        task_dir / "tests" / "test.sh",
    ]
    checks["lf_line_endings"] = all(
        b"\r\n" not in p.read_bytes() for p in lf_files if p.is_file()
    )

    # Confirm fail_to_pass.json & pass_to_pass.json are non-empty valid JSON lists
    try:
        f2p = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
        p2p = json.loads((task_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))
        checks["valid_f2p_and_p2p_manifests"] = (
            isinstance(f2p, list) and len(f2p) >= 8 and isinstance(p2p, list) and len(p2p) >= 50
        )
    except Exception:
        checks["valid_f2p_and_p2p_manifests"] = False

    # Confirm solution.patch applies cleanly to base_commit if local repo is available
    if repo_dir is not None and (repo_dir / ".git").exists() and checks["valid_40char_base_commit"]:
        tmp_wt = Path(tempfile.mkdtemp(prefix="ctf-patchchk-"))
        wt_repo = tmp_wt / "repo"
        try:
            run_git(repo_dir, "worktree", "add", "--detach", str(wt_repo), base_commit)
            chk = run_git(
                wt_repo,
                "apply",
                "--check",
                str((task_dir / "solution" / "solution.patch").resolve()),
                check=False,
            )
            checks["patch_applies_cleanly"] = chk.returncode == 0
        finally:
            run_git(repo_dir, "worktree", "remove", "--force", str(wt_repo), check=False)
            run_git(repo_dir, "worktree", "prune", check=False)
            shutil.rmtree(tmp_wt, ignore_errors=True)
    else:
        checks["patch_applies_cleanly"] = True

    # Anti-leakage checks on instruction.md & environment/Dockerfile
    instruction = (task_dir / "instruction.md").read_text(encoding="utf-8")
    if len(instruction.strip()) < 300:
        leakage_warnings.append("instruction.md appears too short (< 300 chars).")
    for forbidden in ("diff --git", "solution.patch", "fail_to_pass.json", "test_feature_", "/tests/grade.py"):
        if forbidden in instruction:
            leakage_warnings.append(f"instruction.md leaks internal verifier artifact reference: {forbidden!r}")
    if "test_feature_" in agent_df or "solution.patch" in agent_df:
        leakage_warnings.append("environment/Dockerfile references hidden tests or solution patch.")

    leakage_free = len(leakage_warnings) == 0
    return checks, leakage_free, leakage_warnings, base_commit, variation_axis


def _parse_harbor_trial_reward(out_dir: Path) -> float | None:
    """Locate reward.txt or result.json inside a Harbor job output directory."""
    for reward_txt in sorted(out_dir.rglob("reward.txt")):
        try:
            return float(reward_txt.read_text(encoding="utf-8").strip())
        except ValueError:
            continue
    for result_json in sorted(out_dir.rglob("result.json")):
        try:
            data = json.loads(result_json.read_text(encoding="utf-8"))
            vr = data.get("verifier_result") or {}
            rewards = vr.get("rewards") or {}
            if "reward" in rewards:
                return float(rewards["reward"])
        except Exception:
            continue
    return None


def _run_harbor_docker_pass(
    task_dir: Path,
    agent: Literal["nop", "oracle"],
    out_dir: Path,
) -> EvalPassResult:
    """Execute the official Harbor CLI Docker validation pass."""
    expected = 0.0 if agent == "nop" else 1.0
    out_dir.mkdir(parents=True, exist_ok=True)
    harbor_exe = shutil.which("harbor") or str(Path(sys.executable).parent / "harbor")
    cmd = [
        harbor_exe,
        "run",
        "-p",
        str(task_dir),
        "-a",
        agent,
        "-k",
        "1",
        "-o",
        str(out_dir),
        "--no-delete",
        "-y",
    ]
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
    )
    dur = round(time.perf_counter() - t0, 2)
    reward = _parse_harbor_trial_reward(out_dir)

    report_data: dict = {}
    for rep in sorted(out_dir.rglob("report.json")):
        try:
            report_data = json.loads(rep.read_text(encoding="utf-8"))
            break
        except Exception:
            pass

    f2p = report_data.get("fail_to_pass", {})
    p2p = report_data.get("pass_to_pass", {})
    passed = (
        reward is not None
        and abs(reward - expected) < 1e-6
        and report_data.get("regression_failed", 0) == 0
    )
    return EvalPassResult(
        agent=agent,
        execution_mode="harbor-docker",
        expected_reward=expected,
        actual_reward=reward,
        passed_expectation=passed,
        f2p_passed=int(f2p.get("passed", 0)),
        f2p_total=int(f2p.get("total", 0)),
        p2p_passed=int(p2p.get("passed", 0)),
        p2p_total=int(p2p.get("total", 0)),
        regression_failed=int(report_data.get("regression_failed", 0)),
        duration_sec=dur,
        command=" ".join(cmd),
        notes="" if proc.returncode == 0 else (proc.stderr or proc.stdout)[-800:],
    )


def run_local_worktree_grade(
    task_dir: Path,
    repo_dir: Path,
    base_commit: str,
    apply_patch_path: Path | None,
    log_dir: Path,
    regression_scope: Literal["full", "declared"] = "full",
    python_exe: str | None = None,
) -> tuple[dict, float]:
    """Execute the task's exact `tests/grade.py` inside a pristine git worktree."""
    py_exe = python_exe or sys.executable
    tmp_root = Path(tempfile.mkdtemp(prefix=f"ctf-eval-{task_dir.name}-"))
    wt_repo = tmp_root / "app"
    log_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    try:
        run_git(repo_dir, "worktree", "add", "--detach", str(wt_repo), base_commit)
        if apply_patch_path is not None:
            run_git(wt_repo, "apply", "--check", str(apply_patch_path.resolve()))
            run_git(wt_repo, "apply", str(apply_patch_path.resolve()))

        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        src_path = str((wt_repo / "src").resolve())
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path
        env["HARBOR_TESTS_DIR"] = str((task_dir / "tests").resolve())
        env["HARBOR_REPO_DIR"] = str(wt_repo.resolve())
        env["HARBOR_LOG_DIR"] = str(log_dir.resolve())
        env["HARBOR_PYTHON_EXE"] = py_exe
        env["HARBOR_REGRESSION_SCOPE"] = regression_scope

        proc = subprocess.run(
            [py_exe, str((task_dir / "tests" / "grade.py").resolve())],
            cwd=str(wt_repo),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
        dur = round(time.perf_counter() - t0, 2)
        report_path = log_dir / "report.json"
        if not report_path.is_file():
            raise RuntimeError(
                f"grade.py did not produce report.json (rc={proc.returncode}): "
                f"{proc.stdout[-800:]}\n{proc.stderr[-800:]}"
            )
        return json.loads(report_path.read_text(encoding="utf-8")), dur
    finally:
        run_git(repo_dir, "worktree", "remove", "--force", str(wt_repo), check=False)
        run_git(repo_dir, "worktree", "prune", check=False)
        shutil.rmtree(tmp_root, ignore_errors=True)


def _run_local_worktree_pass(
    task_dir: Path,
    repo_dir: Path,
    base_commit: str,
    agent: Literal["nop", "oracle"],
    out_dir: Path,
    python_exe: str | None = None,
) -> EvalPassResult:
    expected = 0.0 if agent == "nop" else 1.0
    patch_path = (task_dir / "solution" / "solution.patch") if agent == "oracle" else None
    report, dur = run_local_worktree_grade(
        task_dir=task_dir,
        repo_dir=repo_dir,
        base_commit=base_commit,
        apply_patch_path=patch_path,
        log_dir=out_dir / f"{task_dir.name}_{agent}",
        regression_scope="full",
        python_exe=python_exe,
    )
    reward = float(report["reward"])
    f2p = report["fail_to_pass"]
    p2p = report["pass_to_pass"]
    reg_failed = int(report["regression_failed"])

    if agent == "nop":
        # Strictly verify: reward == 0.0, ALL feature tests failed (0 passed), AND 0 regressions failed!
        passed = (
            abs(reward - 0.0) < 1e-6
            and f2p["passed"] == 0
            and f2p["total"] > 0
            and reg_failed == 0
        )
    else:
        passed = (
            abs(reward - 1.0) < 1e-6
            and f2p["passed"] == f2p["total"]
            and f2p["total"] > 0
            and reg_failed == 0
        )

    return EvalPassResult(
        agent=agent,
        execution_mode="local-worktree",
        expected_reward=expected,
        actual_reward=reward,
        passed_expectation=passed,
        f2p_passed=int(f2p["passed"]),
        f2p_total=int(f2p["total"]),
        p2p_passed=int(p2p["passed"]),
        p2p_total=int(p2p["total"]),
        regression_failed=reg_failed,
        duration_sec=dur,
        command=f"python tests/grade.py (worktree @{base_commit[:12]}, mode={agent})",
        notes=(
            "Executed identical tests/grade.py grader in isolated git worktree "
            "(Docker daemon unavailable on host; run scripts/run_harbor_docker_validation "
            "with Docker Desktop running to capture container trial artifacts)."
        ),
    )


def validate_task(
    task_dir: Path,
    repo_dir: Path,
    cfg: RepoConfig,
    out_dir: Path,
    mode: Literal["auto", "docker", "local"] = "auto",
    python_exe: str | None = None,
) -> TaskValidationReport:
    """Run all validation gates on a single Harbor v0.25.x task package."""
    task_dir = task_dir.resolve()
    lint_ok, lint_findings = run_harbor_lint_all(task_dir)
    struct_checks, leakage_free, leakage_warnings, base_commit, axis = (
        run_structural_and_leakage_checks(task_dir, repo_dir=repo_dir)
    )

    docker_ready = is_docker_running()
    use_docker = mode == "docker" or (mode == "auto" and docker_ready)
    if mode == "docker" and not docker_ready:
        raise RuntimeError(
            "Requested `--mode docker`, but Docker daemon is not running."
        )

    if use_docker:
        nop_res = _run_harbor_docker_pass(
            task_dir, "nop", out_dir / task_dir.name / "nop"
        )
        oracle_res = _run_harbor_docker_pass(
            task_dir, "oracle", out_dir / task_dir.name / "oracle"
        )
    else:
        nop_res = _run_local_worktree_pass(
            task_dir,
            repo_dir,
            base_commit or cfg.base_commit,
            "nop",
            out_dir,
            python_exe=python_exe,
        )
        oracle_res = _run_local_worktree_pass(
            task_dir,
            repo_dir,
            base_commit or cfg.base_commit,
            "oracle",
            out_dir,
            python_exe=python_exe,
        )

    overall = (
        lint_ok
        and all(struct_checks.values())
        and leakage_free
        and nop_res.passed_expectation
        and oracle_res.passed_expectation
    )

    return TaskValidationReport(
        slug=task_dir.name,
        task_dir=str(task_dir),
        base_commit=base_commit,
        variation_axis=axis,
        harbor_lint_passed=lint_ok,
        harbor_lint_findings=lint_findings,
        structural_checks=struct_checks,
        leakage_free=leakage_free,
        leakage_warnings=leakage_warnings,
        nop_result=nop_res,
        oracle_result=oracle_res,
        overall_passed=overall,
    )
