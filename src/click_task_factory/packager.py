"""Harbor v0.25.x Task Package builder.

Emits standardized, lint-clean Harbor task directories adhering strictly to:
- Harbor v0.25.x schema_version = "1.4"
- Separate verifier environment (tamper-proof /app/tests isolation)
- Non-root agent sandbox user
- SHA-256 pinned multi-arch Docker base image & exact Python package pins
- SWE-bench-style fail_to_pass.json & pass_to_pass.json
- Exact Innodata Hackathon reward formula in tests/grade.py
- LF (\n) line endings on all scripts, Dockerfiles, and patches
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import toml

from click_task_factory.config import RepoConfig, SynthesisResult

_TEMPLATES_DIR = Path(__file__).parent / "templates"


def _render_template(name: str, replacements: dict[str, str]) -> str:
    text = (_TEMPLATES_DIR / name).read_text(encoding="utf-8").replace("\r\n", "\n")
    for key, val in replacements.items():
        text = text.replace(f"{{{{{key}}}}}", val)
    return text


def _write_lf(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = content.replace("\r\n", "\n")
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    path.write_text(normalized, encoding="utf-8", newline="\n")


def package_harbor_task(
    result: SynthesisResult,
    output_root: Path,
    cfg: RepoConfig,
) -> Path:
    """Write a complete Harbor v0.25.x task package under output_root/<slug>/."""
    task_dir = (output_root / result.slug).resolve()
    if task_dir.exists():
        shutil.rmtree(task_dir)

    env_dir = task_dir / "environment"
    sol_dir = task_dir / "solution"
    tests_dir = task_dir / "tests"
    for d in (env_dir, sol_dir, tests_dir):
        d.mkdir(parents=True, exist_ok=True)

    replacements = {
        "DOCKER_BASE_IMAGE": cfg.docker_base_image,
        "FLIT_CORE_VERSION": cfg.flit_core_version,
        "PYTEST_VERSION": cfg.pytest_version,
        "CTRF_VERSION": cfg.ctrf_version,
        "REPO_URL": cfg.repo_url,
        "BASE_COMMIT": cfg.base_commit,
    }

    # 1. task.toml (Harbor v0.25.x schema_version 1.4)
    task_toml_dict = {
        "schema_version": "1.4",
        "artifacts": ["/app/src"],
        "metadata": {
            "title": result.title,
            "author_name": cfg.author_name,
            "team_name": cfg.team_name,
            "repo": cfg.repo_slug,
            "repo_url": cfg.repo_url,
            "base_tag": cfg.base_tag,
            "base_commit": cfg.base_commit,
            "license": cfg.license,
            "difficulty": result.difficulty,
            "category": "feature-development",
            "variation_axis": result.variation_axis,
            "subsystem": result.subsystem,
            "changed_files": result.changed_files,
            "tags": sorted(set(["python", "click", "feature-development", *result.tags])),
            "generator_provider": result.provider,
            "generator_model": result.model,
        },
        "verifier": {
            "timeout_sec": 300.0,
            "environment_mode": "separate",
        },
        "agent": {
            "timeout_sec": 900.0,
            "user": "agent",
        },
        "environment": {
            "build_timeout_sec": 600.0,
            "cpus": 2,
            "memory_mb": 2048,
            "storage_mb": 4096,
            "network_mode": "no-network",
        },
    }
    _write_lf(task_dir / "task.toml", toml.dumps(task_toml_dict))

    # 2. instruction.md (the ONLY file visible to the evaluated AI coding agent)
    _write_lf(task_dir / "instruction.md", result.instruction_md)

    # 3. environment/Dockerfile (agent container, zero test/solution leakage)
    _write_lf(
        env_dir / "Dockerfile",
        _render_template("Dockerfile.agent.tmpl", replacements),
    )

    # 4. solution/ (reference implementation patch + Harbor oracle runner)
    _write_lf(sol_dir / "solution.patch", result.patch_text)
    _write_lf(sol_dir / "solve.sh", _render_template("solve.sh.tmpl", replacements))

    # 5. tests/ (separate verifier image, test.sh, grade.py, F2P/P2P manifests, feature tests)
    _write_lf(
        tests_dir / "Dockerfile",
        _render_template("Dockerfile.verifier.tmpl", replacements),
    )
    _write_lf(tests_dir / "test.sh", _render_template("test.sh.tmpl", replacements))
    _write_lf(tests_dir / "grade.py", _render_template("grade.py.tmpl", replacements))
    _write_lf(
        tests_dir / "fail_to_pass.json",
        json.dumps(result.fail_to_pass, indent=2),
    )
    _write_lf(
        tests_dir / "pass_to_pass.json",
        json.dumps(result.pass_to_pass, indent=2),
    )
    _write_lf(tests_dir / result.test_file_name, result.test_code)

    result.task_dir = task_dir
    return task_dir
