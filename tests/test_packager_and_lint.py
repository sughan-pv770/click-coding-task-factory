"""Integration tests verifying Harbor v0.25.x packaging and `harbor lint --select ALL`."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from click_task_factory.config import RepoConfig, SynthesisResult
from click_task_factory.packager import package_harbor_task
from click_task_factory.validator import (
    run_harbor_lint_all,
    run_structural_and_leakage_checks,
)


def test_packaged_task_passes_harbor_lint_all(tmp_path: Path):
    cfg = RepoConfig()
    res = SynthesisResult(
        slug="sample-synthetic-task",
        title="Sample Synthetic Task",
        variation_axis="custom-param-type-grammar",
        subsystem="types",
        difficulty="medium",
        provider="blueprint",
        model="test",
        novelty_verified=True,
        novelty_details={"NewFeature": True},
        patch_text="diff --git a/src/click/types.py b/src/click/types.py\n",
        changed_files=["src/click/types.py"],
        patch_lines_added=10,
        patch_lines_removed=0,
        fail_to_pass=[f"test_feature_sample.py::test_{i}" for i in range(10)],
        pass_to_pass=[f"tests/test_basic.py::test_{i}" for i in range(60)],
        test_file_name="test_feature_sample.py",
        test_code="def test_0():\n    assert True\n",
        instruction_md="# Feature Request\n\n" + ("Detailed specification text. " * 20),
        tags=["types"],
    )
    task_dir = package_harbor_task(res, tmp_path, cfg)

    lint_ok, findings = run_harbor_lint_all(task_dir)
    assert findings == [], f"Unexpected harbor lint findings: {findings}"
    assert lint_ok is True

    checks, leak_free, warnings, base_commit, axis = run_structural_and_leakage_checks(
        task_dir, repo_dir=None
    )
    assert all(checks.values()), f"Failed structural checks: {checks}"
    assert leak_free is True, f"Leakage warnings: {warnings}"
    assert base_commit == cfg.base_commit
    assert axis == "custom-param-type-grammar"

    raw = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    assert raw["schema_version"] == "1.4"
    assert raw["verifier"]["environment_mode"] == "separate"
    assert raw["agent"]["user"] == "agent"
    assert raw["artifacts"] == ["/app/src"]
    assert len(json.loads((task_dir / "tests" / "fail_to_pass.json").read_text())) == 10
