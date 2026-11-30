"""Integration tests proving closed-loop pytest self-repair in synthesizer.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from click_task_factory.config import BaselineReport, FeatureBlueprint, FileEdit, RepoConfig
from click_task_factory.llm_providers import TaskSynthesisProvider
from click_task_factory.synthesizer import synthesize_task
from click_task_factory.variation import CLICK_VARIATION_AXES


class _SelfRepairMockProvider(TaskSynthesisProvider):
    """Emits a deliberately broken blueprint on Attempt 1 and repairs it on Attempt 2
    after receiving real pytest diagnostics from synthesize_task()."""

    provider_name = "mock-live-llm"
    model_name = "mock-self-repair-v1"
    supports_repair = True

    def __init__(self, initial_mode: str) -> None:
        self.initial_mode = initial_mode
        self.repair_calls: list[tuple[str, str]] = []

    def _working_blueprint(self) -> FeatureBlueprint:
        return FeatureBlueprint(
            slug="click-demo-self-repair",
            title="Demo Self-Repair Feature",
            variation_axis="custom-param-type-grammar",
            subsystem="types",
            difficulty="easy",
            summary="Synthetic test feature for verifying closed-loop self-repair.",
            tags=["test"],
            target_files=["src/click/utils.py"],
            novelty_symbols=["demo_self_repair_helper"],
            instruction_md="# Demo Self-Repair\n\n" + ("Detailed black-box spec. " * 20),
            edits=[
                FileEdit(
                    path="src/click/utils.py",
                    action="append",
                    replacement="\n\ndef demo_self_repair_helper(x: int) -> int:\n    return x * 2\n",
                )
            ],
            test_file_name="test_feature_demo_self_repair.py",
            test_code=(
                "import click.utils\n\n"
                "def test_helper_doubles_value():\n"
                "    assert click.utils.demo_self_repair_helper(3) == 6\n"
            ),
            regression_focus_files=["tests/test_basic.py"],
        )

    def synthesize_for_axis(self, axis, baseline, existing_slugs, repo_dir) -> FeatureBlueprint:
        bp = self._working_blueprint()
        if self.initial_mode == "broken-impl":
            # Buggy initial implementation: returns x + 1 instead of x * 2
            bp.edits = [
                FileEdit(
                    path="src/click/utils.py",
                    action="append",
                    replacement="\n\ndef demo_self_repair_helper(x: int) -> int:\n    return x + 1\n",
                )
            ]
        elif self.initial_mode == "vacuous-test":
            # Vacuous test that passes on unmodified base_commit (must be rejected in preflight-nop!)
            bp.test_code = "def test_always_true():\n    assert 1 == 1\n"
        return bp

    def repair_blueprint(
        self, blueprint: FeatureBlueprint, failure_phase: str, diagnostics: str
    ) -> FeatureBlueprint:
        self.repair_calls.append((failure_phase, diagnostics))
        return self._working_blueprint()


@pytest.mark.skipif(
    not Path(".cache/repos/click/.git").exists(),
    reason="Requires local pallets/click clone under .cache/repos/click",
)
def test_synthesizer_catches_broken_impl_and_self_repairs():
    repo_dir = Path(".cache/repos/click").resolve()
    cfg = RepoConfig()
    baseline = BaselineReport(
        repo_slug=cfg.repo_slug,
        base_tag=cfg.base_tag,
        base_commit=cfg.base_commit,
        pytest_passed=2350,
        pytest_skipped=108,
        pytest_failed=0,
        pytest_duration_sec=10.0,
        portable_pass_to_pass=[],
        module_inventory={},
    )
    provider = _SelfRepairMockProvider("broken-impl")
    res = synthesize_task(
        axis=CLICK_VARIATION_AXES[1],
        repo_dir=repo_dir,
        cfg=cfg,
        baseline=baseline,
        provider=provider,
        existing_slugs=[],
        max_repair_attempts=3,
    )
    assert len(provider.repair_calls) == 1
    assert provider.repair_calls[0][0] == "preflight-oracle-f2p"
    assert "AssertionError" in provider.repair_calls[0][1] or "assert 4 == 6" in provider.repair_calls[0][1]
    assert any(a.phase == "preflight-oracle-f2p" and not a.succeeded for a in res.attempts)
    assert any(a.phase == "preflight-oracle" and a.succeeded for a in res.attempts)
    assert res.fail_to_pass == ["test_feature_demo_self_repair.py::test_helper_doubles_value"]


@pytest.mark.skipif(
    not Path(".cache/repos/click/.git").exists(),
    reason="Requires local pallets/click clone under .cache/repos/click",
)
def test_synthesizer_rejects_vacuous_nop_test_and_self_repairs():
    repo_dir = Path(".cache/repos/click").resolve()
    cfg = RepoConfig()
    baseline = BaselineReport(
        repo_slug=cfg.repo_slug,
        base_tag=cfg.base_tag,
        base_commit=cfg.base_commit,
        pytest_passed=2350,
        pytest_skipped=108,
        pytest_failed=0,
        pytest_duration_sec=10.0,
        portable_pass_to_pass=[],
        module_inventory={},
    )
    provider = _SelfRepairMockProvider("vacuous-test")
    res = synthesize_task(
        axis=CLICK_VARIATION_AXES[1],
        repo_dir=repo_dir,
        cfg=cfg,
        baseline=baseline,
        provider=provider,
        existing_slugs=[],
        max_repair_attempts=3,
    )
    assert len(provider.repair_calls) == 1
    assert provider.repair_calls[0][0] == "preflight-nop"
    assert any(a.phase == "preflight-nop" and not a.succeeded for a in res.attempts)
    assert any(a.phase == "preflight-oracle" and a.succeeded for a in res.attempts)
