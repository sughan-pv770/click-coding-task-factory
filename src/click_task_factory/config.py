"""Typed configuration and data models for the Click Coding Task Factory."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

DEFAULT_REPO_SLUG = "pallets/click"
DEFAULT_REPO_URL = "https://github.com/pallets/click.git"
DEFAULT_BASE_TAG = "8.5.1"
DEFAULT_BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
DEFAULT_LICENSE = "BSD-3-Clause"

# Multi-arch manifest list digest for python:3.12-slim (amd64 + arm64 + others)
# Verified directly against registry-1.docker.io/v2/library/python/manifests/3.12-slim
DEFAULT_DOCKER_BASE_IMAGE = (
    "python:3.12-slim"
    "@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)
PINNED_FLIT_CORE_VERSION = "3.12.0"
PINNED_PYTEST_VERSION = "8.4.1"
PINNED_CTRF_VERSION = "0.3.5"


class RepoConfig(BaseModel):
    """Target repository and pinned baseline commit metadata."""

    repo_slug: str = DEFAULT_REPO_SLUG
    repo_url: str = DEFAULT_REPO_URL
    base_tag: str = DEFAULT_BASE_TAG
    base_commit: str = DEFAULT_BASE_COMMIT
    license: str = DEFAULT_LICENSE
    docker_base_image: str = DEFAULT_DOCKER_BASE_IMAGE
    flit_core_version: str = PINNED_FLIT_CORE_VERSION
    pytest_version: str = PINNED_PYTEST_VERSION
    ctrf_version: str = PINNED_CTRF_VERSION
    team_name: str = "Team Pirates"
    author_name: str = "Sughan PV"


class FileEdit(BaseModel):
    """A structured file modification applied cleanly to a repository file."""

    path: str = Field(description="POSIX relative path from repository root, e.g. src/click/core.py")
    action: Literal["replace", "create", "append"] = "replace"
    target: str | None = Field(
        default=None,
        description="Exact substring to replace when action='replace'.",
    )
    replacement: str = Field(
        description="Replacement text (action='replace'), full file content (action='create'), or suffix (action='append')."
    )


class FeatureBlueprint(BaseModel):
    """Structured feature-development task specification."""

    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,60}$")
    title: str
    variation_axis: str
    subsystem: str
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    summary: str
    tags: list[str] = Field(default_factory=list)
    target_files: list[str] = Field(default_factory=list)
    novelty_symbols: list[str] = Field(
        default_factory=list,
        description="New public identifiers/parameters that must NOT exist at base_commit.",
    )
    instruction_md: str
    edits: list[FileEdit] = Field(default_factory=list)
    patch: str | None = None
    test_file_name: str
    test_code: str
    regression_focus_files: list[str] = Field(
        default_factory=list,
        description="Upstream test files directly adjacent to the changed subsystem.",
    )


class BaselineReport(BaseModel):
    """Verified baseline test and AST inventory for the pinned commit."""

    repo_slug: str
    base_tag: str
    base_commit: str
    pytest_passed: int
    pytest_skipped: int
    pytest_failed: int
    pytest_duration_sec: float
    portable_pass_to_pass: list[str]
    module_inventory: dict[str, dict[str, list[str]]]
    verified_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class SynthesisAttempt(BaseModel):
    """Telemetry for a single generation or self-repair attempt."""

    attempt: int
    phase: str
    succeeded: bool
    message: str
    duration_sec: float


class SynthesisResult(BaseModel):
    """Output of synthesizing and pre-flight checking one task in a clean worktree."""

    slug: str
    title: str
    variation_axis: str
    subsystem: str
    difficulty: str
    provider: str
    model: str
    novelty_verified: bool
    novelty_details: dict[str, bool]
    patch_text: str
    changed_files: list[str]
    patch_lines_added: int
    patch_lines_removed: int
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    test_file_name: str
    test_code: str
    instruction_md: str
    tags: list[str]
    attempts: list[SynthesisAttempt] = Field(default_factory=list)
    task_dir: Path | None = None


class LintFindingRecord(BaseModel):
    rule: str
    path: str
    line: int | None = None
    message: str


class EvalPassResult(BaseModel):
    """Result of executing a baseline (nop) or oracle verification pass."""

    agent: Literal["nop", "oracle"]
    execution_mode: Literal["harbor-docker", "local-worktree"]
    expected_reward: float
    actual_reward: float | None
    passed_expectation: bool
    f2p_passed: int = 0
    f2p_total: int = 0
    p2p_passed: int = 0
    p2p_total: int = 0
    regression_failed: int = 0
    duration_sec: float = 0.0
    command: str = ""
    notes: str = ""


class MutantResult(BaseModel):
    """Outcome of running the verifier against a deliberately broken mutant."""

    mutant_id: str
    category: Literal[
        "condition-flip",
        "compare-op-flip",
        "boolean-const-flip",
        "validation-removal",
        "return-perturbation",
        "regression-injection",
    ]
    target_file: str
    line: int
    description: str
    reward: float | None
    expected_max_reward: float
    killed: bool
    f2p_passed: int = 0
    f2p_total: int = 0
    regression_failed: int = 0
    duration_sec: float = 0.0


class TaskValidationReport(BaseModel):
    """Full multi-gate validation report for one Harbor task package."""

    slug: str
    task_dir: str
    base_commit: str
    variation_axis: str
    harbor_lint_passed: bool
    harbor_lint_findings: list[LintFindingRecord] = Field(default_factory=list)
    structural_checks: dict[str, bool] = Field(default_factory=dict)
    leakage_free: bool = True
    leakage_warnings: list[str] = Field(default_factory=list)
    nop_result: EvalPassResult | None = None
    oracle_result: EvalPassResult | None = None
    mutants: list[MutantResult] = Field(default_factory=list)
    mutant_kill_rate: float | None = None
    overall_passed: bool = False


class FactoryRunReport(BaseModel):
    """Top-level report covering the full Task Factory run."""

    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    team_name: str = "Team Pirates"
    author_name: str = "Sughan PV"
    repo_slug: str = DEFAULT_REPO_SLUG
    base_tag: str = DEFAULT_BASE_TAG
    base_commit: str = DEFAULT_BASE_COMMIT
    harbor_version: str = "0.25.0"
    docker_available: bool = False
    provider: str = ""
    model: str = ""
    baseline_passed_tests: int = 0
    variation_audit: dict[str, Any] = Field(default_factory=dict)
    tasks: list[TaskValidationReport] = Field(default_factory=list)
