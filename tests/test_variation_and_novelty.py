"""Unit tests for the 5-axis Variation Strategy auditor and upstream novelty verifier."""

from __future__ import annotations

from pathlib import Path

from click_task_factory.config import FeatureBlueprint
from click_task_factory.repo_analyzer import check_upstream_novelty
from click_task_factory.variation import CLICK_VARIATION_AXES, audit_variation, jaccard_similarity


def test_six_orthogonal_axes_defined():
    assert len(CLICK_VARIATION_AXES) == 6
    axis_ids = [a.axis_id for a in CLICK_VARIATION_AXES]
    assert len(set(axis_ids)) == 6


def test_variation_audit_passes_on_six_distinct_specs():
    specs_dir = Path(__file__).resolve().parent.parent / "specs"
    blueprints = [
        FeatureBlueprint.model_validate_json(p.read_text(encoding="utf-8"))
        for p in sorted(specs_dir.glob("*.json"))
    ]
    assert len(blueprints) == 6
    report = audit_variation(blueprints)
    assert report["variation_passed"] is True
    assert report["unique_axes"] == 6
    assert report["unique_subsystems"] == 6
    assert report["max_instruction_3gram_jaccard"] < 0.25


def test_variation_audit_rejects_duplicate_reworded_tasks():
    bp = FeatureBlueprint(
        slug="task-alpha",
        title="Alpha",
        variation_axis="cross-parameter-validation",
        subsystem="core",
        summary="Alpha",
        instruction_md="Implement feature alpha on click option parsing with error handling.",
        test_file_name="test_feature_a.py",
        test_code="def test_x(): pass",
    )
    dup = bp.model_copy(update={"slug": "task-beta"})
    report = audit_variation([bp, dup])
    assert report["variation_passed"] is False
    assert jaccard_similarity(bp.instruction_md, dup.instruction_md) == 1.0


def test_novelty_checker_detects_existing_vs_novel_symbols(tmp_path: Path):
    src = tmp_path / "src" / "click"
    src.mkdir(parents=True)
    (src / "core.py").write_text("class Option:\n    pass\n", encoding="utf-8")
    res = check_upstream_novelty(tmp_path, ["Option", "exclusive_group", "Duration"])
    assert res == {"Option": False, "exclusive_group": True, "Duration": True}
