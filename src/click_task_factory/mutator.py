"""Automated AST-Based Mutation Testing Engine for Harbor Task Packages.

Proves two critical benchmark quality invariants for every generated task:
1. Feature tests detect deliberately broken implementations (reward < 1.0):
   - Condition / comparison operator flip inside patch-added lines
   - Validation / error-raising removal inside patch-added lines
   - Return / value perturbation inside patch-added lines
2. Regression tests detect breaking changes to untouched existing Click functionality
   even when the new feature works (reward == 0.0).
"""

from __future__ import annotations

import ast
import copy
import re
import shutil
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from click_task_factory.config import MutantResult
from click_task_factory.repo_analyzer import run_git
from click_task_factory.synthesizer import _atomic_write_lf
from click_task_factory.validator import run_local_worktree_grade

_COMPARE_FLIPS: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
}


@dataclass
class _CandidateMutant:
    category: str
    rel_file: str
    line: int
    description: str
    mutated_source: str


def parse_added_lines_by_file(patch_text: str) -> dict[str, set[int]]:
    """Parse unified diff hunks to map each modified file -> set of added 1-based line numbers."""
    added: dict[str, set[int]] = {}
    current_file: str | None = None
    cur_new_line = 0

    for line in patch_text.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip()
            added.setdefault(current_file, set())
        elif line.startswith("@@ ") and current_file is not None:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                cur_new_line = int(m.group(1))
        elif current_file is not None and not line.startswith("---"):
            if line.startswith("+"):
                added[current_file].add(cur_new_line)
                cur_new_line += 1
            elif line.startswith("-"):
                pass
            else:
                cur_new_line += 1
    return {k: v for k, v in added.items() if k.endswith(".py") and v}


def _node_inside_added(node: ast.AST, added_lines: set[int]) -> bool:
    lineno = getattr(node, "lineno", None)
    return lineno is not None and lineno in added_lines


def _replace_ast_node_in_tree(
    source: str,
    target_path: tuple[tuple[str, int | None], ...],
    mutator_fn,
) -> str | None:
    """Clone AST, navigate to exact node path, apply mutator_fn, and unparse."""
    tree = ast.parse(source)
    parent: ast.AST | list | None = None
    key: str | int | None = None
    curr: object = tree

    for attr, idx in target_path:
        parent = curr  # type: ignore[assignment]
        val = getattr(curr, attr)
        if idx is not None:
            parent = val
            key = idx
            curr = val[idx]
        else:
            key = attr
            curr = val

    replacement = mutator_fn(copy.deepcopy(curr))
    if replacement is None:
        return None
    if isinstance(parent, list) and isinstance(key, int):
        parent[key] = replacement
    elif isinstance(parent, ast.AST) and isinstance(key, str):
        setattr(parent, key, replacement)
    else:
        return None

    ast.fix_missing_locations(tree)
    return ast.unparse(tree) + "\n"


def _walk_with_paths(
    node: ast.AST, path: tuple[tuple[str, int | None], ...] = ()
):
    yield node, path
    for field, value in ast.iter_fields(node):
        if isinstance(value, ast.AST):
            yield from _walk_with_paths(value, (*path, (field, None)))
        elif isinstance(value, list):
            for idx, item in enumerate(value):
                if isinstance(item, ast.AST):
                    yield from _walk_with_paths(item, (*path, (field, idx)))


def discover_ast_mutants(
    worktree_dir: Path,
    added_by_file: dict[str, set[int]],
    max_feature_mutants: int = 10,
) -> list[_CandidateMutant]:
    """Discover diverse AST mutants restricted to newly added feature code across 5 feature operators."""
    buckets: dict[str, list[_CandidateMutant]] = {
        "validation-removal": [],
        "condition-flip": [],
        "compare-op-flip": [],
        "boolean-const-flip": [],
        "return-perturbation": [],
    }
    seen_sigs: set[tuple[str, str, int]] = set()

    for rel_file, added_lines in sorted(added_by_file.items()):
        full = worktree_dir / rel_file
        if not full.is_file():
            continue
        source = full.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_file)

        for node, path in _walk_with_paths(tree):
            if not _node_inside_added(node, added_lines):
                continue

            # 1. Validation / error-raise removal (`raise ...` -> `pass`)
            if isinstance(node, ast.Raise) and len(buckets["validation-removal"]) < 4:
                key = ("validation-removal", rel_file, node.lineno)
                if key not in seen_sigs:
                    mutated = _replace_ast_node_in_tree(source, path, lambda _: ast.Pass())
                    if mutated:
                        seen_sigs.add(key)
                        buckets["validation-removal"].append(
                            _CandidateMutant(
                                category="validation-removal",
                                rel_file=rel_file,
                                line=node.lineno,
                                description=f"Removed `raise` validation guard at {rel_file}:{node.lineno}",
                                mutated_source=mutated,
                            )
                        )

            # 2. Comparison / boundary operator flip (`<` <-> `<=`, `>` <-> `>=`, `==` <-> `!=`, `in` <-> `not in`)
            if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(buckets["compare-op-flip"]) < 5:
                op_cls = type(node.ops[0])
                flipped_cls = _COMPARE_FLIPS.get(op_cls)
                if flipped_cls is not None:
                    seg = ast.unparse(node)
                    key = ("compare-op-flip", rel_file, node.lineno)
                    if "TYPE_CHECKING" not in seg and key not in seen_sigs:
                        mutated = _replace_ast_node_in_tree(
                            source,
                            (*path, ("ops", 0)),
                            lambda _, fc=flipped_cls: fc(),
                        )
                        if mutated:
                            seen_sigs.add(key)
                            buckets["compare-op-flip"].append(
                                _CandidateMutant(
                                    category="compare-op-flip",
                                    rel_file=rel_file,
                                    line=node.lineno,
                                    description=f"Flipped comparison `{seg[:46]}` ({op_cls.__name__}->{flipped_cls.__name__}) at {rel_file}:{node.lineno}",
                                    mutated_source=mutated,
                                )
                            )

            # 3. Branch condition inversion (`if cond:` -> `if not cond:`)
            if isinstance(node, ast.If) and len(buckets["condition-flip"]) < 4:
                seg = ast.unparse(node.test)
                key = ("condition-flip", rel_file, node.lineno)
                if "TYPE_CHECKING" not in seg and key not in seen_sigs:
                    mutated = _replace_ast_node_in_tree(
                        source,
                        (*path, ("test", None)),
                        lambda test_node: ast.UnaryOp(op=ast.Not(), operand=test_node),
                    )
                    if mutated:
                        seen_sigs.add(key)
                        buckets["condition-flip"].append(
                            _CandidateMutant(
                                category="condition-flip",
                                rel_file=rel_file,
                                line=node.lineno,
                                description=f"Inverted branch condition `if {seg[:44]}` at {rel_file}:{node.lineno}",
                                mutated_source=mutated,
                            )
                        )

            # 4. Boolean constant flip (`True` <-> `False`)
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, bool)
                and len(buckets["boolean-const-flip"]) < 4
            ):
                key = ("boolean-const-flip", rel_file, node.lineno)
                if key not in seen_sigs:
                    orig_val = node.value
                    mutated = _replace_ast_node_in_tree(
                        source,
                        path,
                        lambda _, v=orig_val: ast.Constant(value=not v),
                    )
                    if mutated:
                        seen_sigs.add(key)
                        buckets["boolean-const-flip"].append(
                            _CandidateMutant(
                                category="boolean-const-flip",
                                rel_file=rel_file,
                                line=node.lineno,
                                description=f"Flipped boolean literal `{orig_val}` -> `{not orig_val}` at {rel_file}:{node.lineno}",
                                mutated_source=mutated,
                            )
                        )

            # 5. Return value perturbation (`return expr` -> `return None`)
            if (
                isinstance(node, ast.Return)
                and node.value is not None
                and not (isinstance(node.value, ast.Constant) and node.value.value is None)
                and len(buckets["return-perturbation"]) < 4
            ):
                seg = ast.unparse(node.value)
                key = ("return-perturbation", rel_file, node.lineno)
                if key not in seen_sigs:
                    mutated = _replace_ast_node_in_tree(
                        source,
                        (*path, ("value", None)),
                        lambda _: ast.Constant(value=None),
                    )
                    if mutated:
                        seen_sigs.add(key)
                        buckets["return-perturbation"].append(
                            _CandidateMutant(
                                category="return-perturbation",
                                rel_file=rel_file,
                                line=node.lineno,
                                description=f"Replaced `return {seg[:40]}` with `return None` at {rel_file}:{node.lineno}",
                                mutated_source=mutated,
                            )
                        )

    # Round-robin across all 5 feature mutation categories up to max_feature_mutants
    order = (
        "compare-op-flip",
        "validation-removal",
        "condition-flip",
        "boolean-const-flip",
        "return-perturbation",
    )
    selected: list[_CandidateMutant] = []
    idx = 0
    while len(selected) < max_feature_mutants:
        added_any = False
        for cat in order:
            if idx < len(buckets[cat]):
                selected.append(buckets[cat][idx])
                added_any = True
                if len(selected) >= max_feature_mutants:
                    break
        if not added_any:
            break
        idx += 1
    return selected


def build_regression_mutant(worktree_dir: Path) -> _CandidateMutant:
    """Inject a subtle regression into untouched core Click logic to verify pass_to_pass catches it."""
    rel_file = "src/click/utils.py"
    path = worktree_dir / rel_file
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=rel_file)
    for node, ast_path in _walk_with_paths(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "format_filename":
            mutated = _replace_ast_node_in_tree(
                source,
                (*ast_path, ("body", 0)),
                lambda _: ast.Return(value=ast.Constant(value="__BROKEN_REGRESSION__")),
            )
            if mutated:
                return _CandidateMutant(
                    category="regression-injection",
                    rel_file=rel_file,
                    line=node.lineno,
                    description="Injected baseline regression into untouched click.utils.format_filename()",
                    mutated_source=mutated,
                )
    raise RuntimeError("Could not build baseline regression mutant in click/utils.py")


def run_mutation_suite_for_task(
    task_dir: Path,
    repo_dir: Path,
    out_dir: Path,
    python_exe: str | None = None,
) -> tuple[list[MutantResult], float]:
    """Generate and execute AST mutants + regression mutant against a packaged Harbor task."""
    task_dir = task_dir.resolve()
    raw_toml = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    base_commit = str(raw_toml["metadata"]["base_commit"])
    patch_path = task_dir / "solution" / "solution.patch"
    patch_text = patch_path.read_text(encoding="utf-8")
    added_by_file = parse_added_lines_by_file(patch_text)

    # First materialize the oracle-patched tree once to discover AST mutants cleanly
    tmp_discover = Path(tempfile.mkdtemp(prefix=f"ctf-mutdisc-{task_dir.name}-"))
    wt_discover = tmp_discover / "repo"
    try:
        run_git(repo_dir, "worktree", "add", "--detach", str(wt_discover), base_commit)
        run_git(wt_discover, "apply", str(patch_path.resolve()))
        candidates = discover_ast_mutants(wt_discover, added_by_file)
        candidates.append(build_regression_mutant(wt_discover))

        # Convert each candidate into a clean unified patch relative to base_commit
        mutant_patches: list[tuple[_CandidateMutant, Path]] = []
        patch_store = Path(tempfile.mkdtemp(prefix=f"ctf-mutpatch-{task_dir.name}-"))
        for idx, cand in enumerate(candidates, 1):
            # Reset to oracle-patched state
            run_git(wt_discover, "reset", "--hard", base_commit)
            run_git(wt_discover, "clean", "-fdx")
            run_git(wt_discover, "apply", str(patch_path.resolve()))

            target = wt_discover / cand.rel_file
            _atomic_write_lf(target, cand.mutated_source)
            # Stage any untracked new files if present
            st = run_git(wt_discover, "status", "--porcelain")
            for ln in st.stdout.splitlines():
                if ln.startswith("?? "):
                    run_git(wt_discover, "add", "-N", ln[3:].strip())
            diff_text = run_git(wt_discover, "diff", "--no-color").stdout.replace("\r\n", "\n")
            mp = patch_store / f"mutant_{idx}.patch"
            mp.write_text(diff_text, encoding="utf-8", newline="\n")
            mutant_patches.append((cand, mp))
    finally:
        run_git(repo_dir, "worktree", "remove", "--force", str(wt_discover), check=False)
        run_git(repo_dir, "worktree", "prune", check=False)
        shutil.rmtree(tmp_discover, ignore_errors=True)

    results: list[MutantResult] = []
    try:
        for idx, (cand, mp) in enumerate(mutant_patches, 1):
            mutant_id = f"{task_dir.name}::M{idx}-{cand.category}"
            # Regression mutants must be evaluated against the full regression suite;
            # feature mutants can use declared p2p for speed while still validating reward logic!
            scope = "full" if cand.category == "regression-injection" else "declared"
            report, dur = run_local_worktree_grade(
                task_dir=task_dir,
                repo_dir=repo_dir,
                base_commit=base_commit,
                apply_patch_path=mp,
                log_dir=out_dir / "mutants" / f"{task_dir.name}_M{idx}",
                regression_scope=scope,  # type: ignore[arg-type]
                python_exe=python_exe,
            )
            reward = float(report["reward"])
            f2p = report["fail_to_pass"]
            reg_failed = int(report["regression_failed"])

            if cand.category == "regression-injection":
                expected_max = 0.0
                killed = abs(reward - 0.0) < 1e-6 and reg_failed > 0
            else:
                expected_max = 0.999999
                killed = int(f2p["passed"]) < int(f2p["total"]) and reward < 1.0

            results.append(
                MutantResult(
                    mutant_id=mutant_id,
                    category=cand.category,  # type: ignore[arg-type]
                    target_file=cand.rel_file,
                    line=cand.line,
                    description=cand.description,
                    reward=reward,
                    expected_max_reward=expected_max,
                    killed=killed,
                    f2p_passed=int(f2p["passed"]),
                    f2p_total=int(f2p["total"]),
                    regression_failed=reg_failed,
                    duration_sec=dur,
                )
            )
    finally:
        shutil.rmtree(patch_store, ignore_errors=True)

    kill_rate = (
        round(100.0 * sum(1 for r in results if r.killed) / len(results), 1)
        if results
        else 0.0
    )
    return results, kill_rate
