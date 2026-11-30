"""Isolated git-worktree task synthesis, patch extraction, and closed-loop verification."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from click_task_factory.config import (
    BaselineReport,
    FeatureBlueprint,
    FileEdit,
    RepoConfig,
    SynthesisAttempt,
    SynthesisResult,
)
from click_task_factory.llm_providers import TaskSynthesisProvider
from click_task_factory.repo_analyzer import (
    _NODE_RECORDER_SNIPPET,
    check_upstream_novelty,
    run_git,
    select_portable_pass_to_pass,
)
from click_task_factory.variation import VariationAxisSpec


def _atomic_write_lf(target_path: Path, text: str) -> None:
    """Write UTF-8 LF text atomically with brief retry to survive Windows AV handle locks."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    payload = text.replace("\r\n", "\n").encode("utf-8")
    last_err: OSError | None = None
    for attempt in range(6):
        tmp_file = target_path.with_name(f".{target_path.name}.tmp.{os.getpid()}.{attempt}")
        try:
            tmp_file.write_bytes(payload)
            os.replace(tmp_file, target_path)
            return
        except OSError as exc:
            last_err = exc
            tmp_file.unlink(missing_ok=True)
            time.sleep(0.15 * (attempt + 1))
    assert last_err is not None
    raise last_err


def _apply_edits(worktree_dir: Path, edits: list[FileEdit]) -> None:
    """Apply structured file edits inside an isolated worktree (grouped per file)."""
    buffered: dict[Path, str] = {}
    for edit in edits:
        target_path = worktree_dir / edit.path
        if edit.action == "create":
            buffered[target_path] = edit.replacement.replace("\r\n", "\n")
        elif edit.action == "append":
            existing = buffered.get(target_path)
            if existing is None:
                existing = target_path.read_text(encoding="utf-8").replace("\r\n", "\n")
            buffered[target_path] = existing + edit.replacement.replace("\r\n", "\n")
        elif edit.action == "replace":
            if target_path not in buffered and not target_path.is_file():
                raise FileNotFoundError(f"Edit target file missing: {edit.path}")
            if not edit.target:
                raise ValueError(f"Missing 'target' string for replace edit on {edit.path}")
            content = buffered.get(target_path)
            if content is None:
                content = target_path.read_text(encoding="utf-8").replace("\r\n", "\n")
            needle = edit.target.replace("\r\n", "\n")
            count = content.count(needle)
            if count != 1:
                raise ValueError(
                    f"Replace target in {edit.path} matched {count} times (expected exactly 1)."
                )
            buffered[target_path] = content.replace(
                needle, edit.replacement.replace("\r\n", "\n"), 1
            )

    for path, content in buffered.items():
        _atomic_write_lf(path, content)


def _extract_git_patch(worktree_dir: Path) -> tuple[str, list[str], int, int]:
    """Generate a clean LF-normalized unified git diff from the worktree."""
    # Stage any newly created files with intent-to-add so `git diff` includes them
    status = run_git(worktree_dir, "status", "--porcelain")
    for line in status.stdout.splitlines():
        if line.startswith("?? "):
            rel = line[3:].strip()
            run_git(worktree_dir, "add", "-N", rel)

    diff = run_git(worktree_dir, "diff", "--no-color", "--binary")
    patch_text = diff.stdout.replace("\r\n", "\n")
    if not patch_text.strip():
        raise RuntimeError("Generated implementation produced an empty git diff.")

    names_proc = run_git(worktree_dir, "diff", "--name-only")
    changed_files = [
        line.strip().replace("\\", "/")
        for line in names_proc.stdout.splitlines()
        if line.strip()
    ]

    added = sum(
        1
        for line in patch_text.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    )
    removed = sum(
        1
        for line in patch_text.splitlines()
        if line.startswith("-") and not line.startswith("---")
    )
    return patch_text, changed_files, added, removed


def _run_pytest_with_worktree_src(
    worktree_dir: Path,
    targets: list[str],
    ctrf_path: Path,
    extra_args: list[str] | None = None,
    python_exe: str | None = None,
) -> tuple[int, dict[str, str], str]:
    """Run pytest using worktree_dir/src on PYTHONPATH and record exact per-nodeid outcomes."""
    py_exe = python_exe or sys.executable
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    src_path = str((worktree_dir / "src").resolve())
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path
    )

    cmd = [
        py_exe,
        "-c",
        _NODE_RECORDER_SNIPPET,
        str(ctrf_path),
        "-q",
        "--tb=short",
        *(extra_args or []),
        *targets,
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(worktree_dir),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    outcomes: dict[str, str] = {}
    if ctrf_path.is_file():
        outcomes = json.loads(ctrf_path.read_text(encoding="utf-8"))
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    return proc.returncode, outcomes, output


def synthesize_task(
    axis: VariationAxisSpec,
    repo_dir: Path,
    cfg: RepoConfig,
    baseline: BaselineReport,
    provider: TaskSynthesisProvider,
    existing_slugs: list[str],
    max_repair_attempts: int = 3,
    python_exe: str | None = None,
) -> SynthesisResult:
    """Synthesize, pre-flight verify, and self-repair one feature task in an isolated worktree."""
    attempts: list[SynthesisAttempt] = []
    t0 = time.perf_counter()
    blueprint = provider.synthesize_for_axis(axis, baseline, existing_slugs, repo_dir)
    attempts.append(
        SynthesisAttempt(
            attempt=1,
            phase="blueprint-generation",
            succeeded=True,
            message=f"Synthesized blueprint '{blueprint.slug}' via {provider.provider_name}",
            duration_sec=round(time.perf_counter() - t0, 2),
        )
    )

    last_error = ""
    for attempt_idx in range(1, max_repair_attempts + 1):
        # Step 1: Verify upstream novelty at base_commit
        novelty_map = check_upstream_novelty(repo_dir, blueprint.novelty_symbols)
        non_novel = [sym for sym, is_novel in novelty_map.items() if not is_novel]
        if non_novel:
            msg = f"Upstream novelty check failed; symbols already exist at base_commit: {non_novel}"
            attempts.append(
                SynthesisAttempt(
                    attempt=attempt_idx,
                    phase="novelty-check",
                    succeeded=False,
                    message=msg,
                    duration_sec=0.0,
                )
            )
            if provider.supports_repair and attempt_idx < max_repair_attempts:
                blueprint = provider.repair_blueprint(blueprint, "novelty-check", msg)
                continue
            raise RuntimeError(msg)

        # Step 2: Create isolated git worktree at exact base_commit
        tmp_root = Path(tempfile.mkdtemp(prefix=f"ctf-wt-{blueprint.slug}-"))
        worktree_dir = tmp_root / "repo"
        test_staging = tmp_root / "tests"
        test_staging.mkdir(parents=True, exist_ok=True)
        try:
            run_git(
                repo_dir,
                "worktree",
                "add",
                "--detach",
                str(worktree_dir),
                cfg.base_commit,
            )

            test_file = test_staging / blueprint.test_file_name
            test_file.write_text(
                blueprint.test_code.replace("\r\n", "\n"),
                encoding="utf-8",
                newline="\n",
            )

            # Pre-flight A: Verify ALL new feature tests FAIL on unmodified base_commit (nop)
            t_nop = time.perf_counter()
            nop_ctrf = tmp_root / "nop_f2p.json"
            nop_rc, nop_outcomes, nop_out = _run_pytest_with_worktree_src(
                worktree_dir=worktree_dir,
                targets=[str(test_file)],
                ctrf_path=nop_ctrf,
                extra_args=["-o", "addopts="],
                python_exe=python_exe,
            )
            nop_dur = round(time.perf_counter() - t_nop, 2)
            unexpectedly_passing = [
                k for k, v in nop_outcomes.items() if v == "passed"
            ]
            if nop_rc == 0 or not nop_outcomes or unexpectedly_passing:
                msg = (
                    f"Pre-flight baseline check failed: expected all feature tests to FAIL at base_commit "
                    f"(rc={nop_rc}, observed={len(nop_outcomes)}, unexpectedly_passing={unexpectedly_passing}).\n"
                    f"{nop_out[-1500:]}"
                )
                attempts.append(
                    SynthesisAttempt(
                        attempt=attempt_idx,
                        phase="preflight-nop",
                        succeeded=False,
                        message=msg[:500],
                        duration_sec=nop_dur,
                    )
                )
                last_error = msg
                if provider.supports_repair and attempt_idx < max_repair_attempts:
                    blueprint = provider.repair_blueprint(blueprint, "preflight-nop", msg)
                    continue
                raise RuntimeError(msg)

            attempts.append(
                SynthesisAttempt(
                    attempt=attempt_idx,
                    phase="preflight-nop",
                    succeeded=True,
                    message=f"All {len(nop_outcomes)} feature tests failed as expected on base_commit.",
                    duration_sec=nop_dur,
                )
            )

            # Pre-flight B: Apply implementation edits & extract clean unified diff patch
            t_patch = time.perf_counter()
            try:
                if blueprint.edits:
                    _apply_edits(worktree_dir, blueprint.edits)
                elif blueprint.patch:
                    patch_file = tmp_root / "candidate.patch"
                    patch_file.write_text(
                        blueprint.patch.replace("\r\n", "\n"),
                        encoding="utf-8",
                        newline="\n",
                    )
                    run_git(worktree_dir, "apply", "--check", str(patch_file))
                    run_git(worktree_dir, "apply", str(patch_file))
                else:
                    raise ValueError("Blueprint must specify either `edits` or `patch`.")

                patch_text, changed_files, added, removed = _extract_git_patch(
                    worktree_dir
                )
            except Exception as exc:
                msg = f"Patch generation failed: {exc}"
                attempts.append(
                    SynthesisAttempt(
                        attempt=attempt_idx,
                        phase="patch-apply",
                        succeeded=False,
                        message=msg,
                        duration_sec=round(time.perf_counter() - t_patch, 2),
                    )
                )
                last_error = msg
                if provider.supports_repair and attempt_idx < max_repair_attempts:
                    blueprint = provider.repair_blueprint(blueprint, "patch-apply", msg)
                    continue
                raise

            # Pre-flight C: Verify ALL feature tests PASS with patch applied (oracle F2P)
            t_ora = time.perf_counter()
            ora_f2p_ctrf = tmp_root / "oracle_f2p.json"
            ora_rc, ora_outcomes, ora_out = _run_pytest_with_worktree_src(
                worktree_dir=worktree_dir,
                targets=[str(test_file)],
                ctrf_path=ora_f2p_ctrf,
                extra_args=["-o", "addopts="],
                python_exe=python_exe,
            )
            ora_dur = round(time.perf_counter() - t_ora, 2)
            failed_f2p = [k for k, v in ora_outcomes.items() if v != "passed"]
            if ora_rc != 0 or failed_f2p or not ora_outcomes:
                msg = (
                    f"Pre-flight oracle feature tests failed (rc={ora_rc}, failed={failed_f2p}):\n"
                    f"{ora_out[-2000:]}"
                )
                attempts.append(
                    SynthesisAttempt(
                        attempt=attempt_idx,
                        phase="preflight-oracle-f2p",
                        succeeded=False,
                        message=msg[:500],
                        duration_sec=ora_dur,
                    )
                )
                last_error = msg
                if provider.supports_repair and attempt_idx < max_repair_attempts:
                    blueprint = provider.repair_blueprint(
                        blueprint, "preflight-oracle-f2p", msg
                    )
                    continue
                raise RuntimeError(msg)

            # Pre-flight D: Verify ZERO regressions across the entire Click test suite!
            t_reg = time.perf_counter()
            ora_reg_ctrf = tmp_root / "oracle_reg.json"
            reg_rc, reg_outcomes, reg_out = _run_pytest_with_worktree_src(
                worktree_dir=worktree_dir,
                targets=[str(worktree_dir / "tests")],
                ctrf_path=ora_reg_ctrf,
                extra_args=["-m", "not stress"],
                python_exe=python_exe,
            )
            reg_dur = round(time.perf_counter() - t_reg, 2)
            reg_failed = [k for k, v in reg_outcomes.items() if v == "failed"]
            if reg_rc != 0 or reg_failed:
                msg = (
                    f"Pre-flight regression check failed (rc={reg_rc}, failed={reg_failed[:10]}):\n"
                    f"{reg_out[-2000:]}"
                )
                attempts.append(
                    SynthesisAttempt(
                        attempt=attempt_idx,
                        phase="preflight-oracle-regression",
                        succeeded=False,
                        message=msg[:500],
                        duration_sec=reg_dur,
                    )
                )
                last_error = msg
                if provider.supports_repair and attempt_idx < max_repair_attempts:
                    blueprint = provider.repair_blueprint(
                        blueprint, "preflight-oracle-regression", msg
                    )
                    continue
                raise RuntimeError(msg)

            attempts.append(
                SynthesisAttempt(
                    attempt=attempt_idx,
                    phase="preflight-oracle",
                    succeeded=True,
                    message=(
                        f"All {len(ora_outcomes)} feature tests passed + "
                        f"{sum(1 for v in reg_outcomes.values() if v == 'passed')} regression tests passed (0 failures)."
                    ),
                    duration_sec=round(ora_dur + reg_dur, 2),
                )
            )

            # Normalize fail_to_pass IDs relative to tests/<test_file_name>
            fail_to_pass = []
            for raw_id in sorted(ora_outcomes.keys()):
                suffix = raw_id.split("::", 1)[1] if "::" in raw_id else ""
                fail_to_pass.append(f"{blueprint.test_file_name}::{suffix}")

            passed_reg_ids = [
                k for k, v in reg_outcomes.items() if v == "passed"
            ]
            pass_to_pass = select_portable_pass_to_pass(
                repo_dir=repo_dir,
                passed_node_ids=passed_reg_ids,
                focus_files=blueprint.regression_focus_files,
                max_total=160,
            )

            return SynthesisResult(
                slug=blueprint.slug,
                title=blueprint.title,
                variation_axis=blueprint.variation_axis,
                subsystem=blueprint.subsystem,
                difficulty=blueprint.difficulty,
                provider=provider.provider_name,
                model=provider.model_name,
                novelty_verified=True,
                novelty_details=novelty_map,
                patch_text=patch_text,
                changed_files=changed_files,
                patch_lines_added=added,
                patch_lines_removed=removed,
                fail_to_pass=fail_to_pass,
                pass_to_pass=pass_to_pass,
                test_file_name=blueprint.test_file_name,
                test_code=blueprint.test_code.replace("\r\n", "\n"),
                instruction_md=blueprint.instruction_md.replace("\r\n", "\n"),
                tags=blueprint.tags,
                attempts=attempts,
            )
        finally:
            run_git(repo_dir, "worktree", "remove", "--force", str(worktree_dir), check=False)
            run_git(repo_dir, "worktree", "prune", check=False)
            shutil.rmtree(tmp_root, ignore_errors=True)

    raise RuntimeError(f"Synthesis failed after {max_repair_attempts} attempts: {last_error}")
