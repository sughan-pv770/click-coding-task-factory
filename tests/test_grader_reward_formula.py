"""Unit tests for the exact Innodata Hackathon reward formula in grade.py.tmpl."""

from __future__ import annotations

from importlib.machinery import SourceFileLoader
import importlib.util
from pathlib import Path

import pytest


def _load_grader_module():
    tmpl = (
        Path(__file__).resolve().parent.parent
        / "src"
        / "click_task_factory"
        / "templates"
        / "grade.py.tmpl"
    )
    loader = SourceFileLoader("harbor_grade_module", str(tmpl))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_reward_is_one_when_all_f2p_and_p2p_pass():
    grader = _load_grader_module()
    res = grader.compute_reward(
        f2p_expected=["test_feature_x.py::test_a", "test_feature_x.py::test_b"],
        f2p_outcomes={
            "/tests/test_feature_x.py::test_a": "passed",
            "/tests/test_feature_x.py::test_b": "passed",
        },
        p2p_expected=["tests/test_basic.py::test_ok"],
        p2p_outcomes={"tests/test_basic.py::test_ok": "passed"},
        p2p_returncode=0,
        tests_dir=Path("/tests"),
        repo_dir=Path("/app"),
    )
    assert res["reward"] == 1.0
    assert res["regression_failed"] == 0


def test_reward_is_zero_when_all_f2p_fail_and_p2p_pass():
    grader = _load_grader_module()
    res = grader.compute_reward(
        f2p_expected=["test_feature_x.py::test_a", "test_feature_x.py::test_b"],
        f2p_outcomes={
            "/tests/test_feature_x.py::test_a": "failed",
            "/tests/test_feature_x.py::test_b": "failed",
        },
        p2p_expected=["tests/test_basic.py::test_ok"],
        p2p_outcomes={"tests/test_basic.py::test_ok": "passed"},
        p2p_returncode=0,
        tests_dir=Path("/tests"),
        repo_dir=Path("/app"),
    )
    assert res["reward"] == 0.0
    assert res["regression_failed"] == 0


def test_partial_reward_reflects_exact_share_of_passing_feature_tests():
    grader = _load_grader_module()
    res = grader.compute_reward(
        f2p_expected=[
            "test_feature_x.py::test_1",
            "test_feature_x.py::test_2",
            "test_feature_x.py::test_3",
            "test_feature_x.py::test_4",
        ],
        f2p_outcomes={
            "/tests/test_feature_x.py::test_1": "passed",
            "/tests/test_feature_x.py::test_2": "passed",
            "/tests/test_feature_x.py::test_3": "passed",
            "/tests/test_feature_x.py::test_4": "failed",
        },
        p2p_expected=["tests/test_basic.py::test_ok"],
        p2p_outcomes={"tests/test_basic.py::test_ok": "passed"},
        p2p_returncode=0,
        tests_dir=Path("/tests"),
        repo_dir=Path("/app"),
    )
    assert res["reward"] == pytest.approx(0.75)
    assert res["regression_failed"] == 0


def test_any_regression_failure_forces_reward_zero_even_if_all_f2p_pass():
    grader = _load_grader_module()
    res = grader.compute_reward(
        f2p_expected=["test_feature_x.py::test_a"],
        f2p_outcomes={"/tests/test_feature_x.py::test_a": "passed"},
        p2p_expected=["tests/test_basic.py::test_ok"],
        p2p_outcomes={
            "tests/test_basic.py::test_ok": "passed",
            "tests/test_options.py::test_other": "failed",
        },
        p2p_returncode=1,
        tests_dir=Path("/tests"),
        repo_dir=Path("/app"),
    )
    assert res["reward"] == 0.0
    assert res["regression_failed"] >= 1
