"""Repository checkout, AST indexing, baseline pytest verification, and novelty checks."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from click_task_factory.config import BaselineReport, RepoConfig

# Whole-word tokens indicating platform-conditional tests that should NOT be
# placed in cross-platform pass_to_pass.json (they still run during full regression).
_PLATFORM_GUARD_RE = re.compile(
    r"\b(?:WIN|sys\.platform|platform\.system|os\.name|skipif|xfail|termios|fcntl|pty|pwd|msvcrt|CYGWIN|MSYS|windows|posix|needs_fd_capture)\b",
    re.IGNORECASE,
)


def run_git(repo_dir: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run a git subcommand inside *repo_dir*."""
    return subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=check,
    )


def ensure_repo_at_commit(repo_dir: Path, cfg: RepoConfig) -> str:
    """Ensure *repo_dir* is a clean clone of cfg.repo_url checked out at cfg.base_commit."""
    repo_dir = repo_dir.resolve()
    if not (repo_dir / ".git").exists():
        repo_dir.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", cfg.repo_url, str(repo_dir)],
            check=True,
            capture_output=True,
            text=True,
        )

    # Ensure clean working tree and exact commit checkout
    run_git(repo_dir, "reset", "--hard", check=True)
    run_git(repo_dir, "clean", "-fdx", check=True)
    res = run_git(repo_dir, "checkout", cfg.base_commit, check=False)
    if res.returncode != 0:
        run_git(repo_dir, "fetch", "--tags", "origin", check=True)
        run_git(repo_dir, "checkout", cfg.base_commit, check=True)

    actual_sha = run_git(repo_dir, "rev-parse", "HEAD").stdout.strip()
    if actual_sha != cfg.base_commit:
        raise RuntimeError(
            f"Expected commit {cfg.base_commit}, got {actual_sha} in {repo_dir}"
        )
    return actual_sha


def build_module_inventory(repo_dir: Path) -> dict[str, dict[str, list[str]]]:
    """Parse src/click/*.py via AST and extract classes, methods, and public functions."""
    src_dir = repo_dir / "src" / "click"
    inventory: dict[str, dict[str, list[str]]] = {}
    for py_file in sorted(src_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        classes: list[str] = []
        methods: list[str] = []
        functions: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                classes.append(node.name)
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if not item.name.startswith("__") or item.name == "__init__":
                            methods.append(f"{node.name}.{item.name}")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_"):
                    functions.append(node.name)
        inventory[f"src/click/{py_file.name}"] = {
            "classes": classes,
            "functions": sorted(set(functions)),
            "methods": sorted(set(methods)),
        }
    return inventory


def check_upstream_novelty(repo_dir: Path, novelty_symbols: list[str]) -> dict[str, bool]:
    """Return {symbol: is_novel} confirming symbols do NOT exist in src/click/ at base_commit."""
    src_dir = repo_dir / "src" / "click"
    corpus = "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for p in sorted(src_dir.glob("*.py"))
    )
    results: dict[str, bool] = {}
    for sym in novelty_symbols:
        # Match whole identifier token so partial substrings don't cause false collisions
        pattern = re.compile(rf"\b{re.escape(sym)}\b")
        results[sym] = pattern.search(corpus) is None
    return results


def _file_has_platform_guards(path: Path) -> bool:
    text = path.read_text(encoding="utf-8", errors="replace")
    return _PLATFORM_GUARD_RE.search(text) is not None


def _node_function_has_platform_guards(repo_dir: Path, node_id: str) -> bool:
    """Inspect a test file's AST to check if the specific test function or module is platform-guarded."""
    file_part = node_id.split("::", 1)[0]
    func_part = node_id.split("::", 1)[1].split("[", 1)[0] if "::" in node_id else ""
    path = repo_dir / file_part
    if not path.is_file():
        return True
    text = path.read_text(encoding="utf-8", errors="replace")
    if "pytestmark" in text and _PLATFORM_GUARD_RE.search(text):
        return True
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return True

    target_name = func_part.split("::")[-1]
    if _PLATFORM_GUARD_RE.search(target_name):
        return True
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == target_name:
            segments = [ast.get_source_segment(text, node) or ""]
            for dec in node.decorator_list:
                segments.append(ast.get_source_segment(text, dec) or "")
            combined = "\n".join(segments)
            if _PLATFORM_GUARD_RE.search(combined):
                return True
            return False
    return False


def select_portable_pass_to_pass(
    repo_dir: Path,
    passed_node_ids: list[str],
    focus_files: list[str] | None = None,
    max_total: int = 160,
) -> list[str]:
    """Select deterministic, OS-independent passing test node IDs spanning core Click suites."""
    priority_prefixes = [
        *(focus_files or []),
        "tests/test_basic.py",
        "tests/test_commands.py",
        "tests/test_context.py",
        "tests/test_options.py",
        "tests/test_arguments.py",
        "tests/test_defaults.py",
        "tests/test_formatting.py",
        "tests/test_info_dict.py",
        "tests/test_chain.py",
        "tests/test_testing.py",
        "tests/test_termui.py",
        "tests/test_shell_completion.py",
        "tests/test_types/",
    ]
    # Deduplicate priority list preserving order
    seen_pref: set[str] = set()
    ordered_prefixes: list[str] = []
    for pref in priority_prefixes:
        norm = pref.replace("\\", "/")
        if norm not in seen_pref:
            seen_pref.add(norm)
            ordered_prefixes.append(norm)

    # Filter out parameterized tests with OS-dependent reprs or platform guards
    clean_by_prefix: dict[str, list[str]] = {p: [] for p in ordered_prefixes}
    guard_cache: dict[tuple[str, str], bool] = {}

    for raw_id in sorted(passed_node_ids):
        nid = raw_id.replace("\\", "/")
        # Skip tests whose parametrize IDs contain Windows paths or OS tokens
        if "\\" in nid or "WindowsPath" in nid or "PosixPath" in nid:
            continue
        file_part = nid.split("::", 1)[0]
        func_key = (file_part, nid.split("::", 1)[1].split("[", 1)[0] if "::" in nid else "")
        if func_key not in guard_cache:
            guard_cache[func_key] = _node_function_has_platform_guards(repo_dir, nid)
        if guard_cache[func_key]:
            continue

        for pref in ordered_prefixes:
            if nid.startswith(pref):
                clean_by_prefix[pref].append(nid)
                break

    selected: list[str] = []
    selected_set: set[str] = set()

    # Round-robin across focus files and core subsystems so every task protects all subsystems
    per_bucket_cap = 25
    # First take up to 25 from each focus file
    for pref in (focus_files or []):
        norm = pref.replace("\\", "/")
        for nid in clean_by_prefix.get(norm, [])[:per_bucket_cap]:
            if nid not in selected_set and len(selected) < max_total:
                selected.append(nid)
                selected_set.add(nid)

    # Then distribute evenly across all remaining core buckets
    remaining_buckets = [p for p in ordered_prefixes if clean_by_prefix.get(p)]
    idx = 0
    while len(selected) < max_total and remaining_buckets:
        added_any = False
        for pref in list(remaining_buckets):
            bucket = clean_by_prefix[pref]
            if idx < len(bucket):
                nid = bucket[idx]
                if nid not in selected_set:
                    selected.append(nid)
                    selected_set.add(nid)
                    added_any = True
                    if len(selected) >= max_total:
                        break
        if not added_any:
            break
        idx += 1

    return selected


_NODE_RECORDER_SNIPPET = r"""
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
            self.outcomes[nid] = "xfailed" if getattr(report, "wasxfail", None) else report.outcome
        elif report.when == "teardown" and report.outcome == "failed":
            self.outcomes[nid] = "failed"

rec = _NodeRecorder()
rc = int(pytest.main(pytest_args, plugins=[rec]))
with open(out_json, "w", encoding="utf-8", newline="\n") as fh:
    json.dump(rec.outcomes, fh)
raise SystemExit(rc)
"""


def verify_baseline(
    repo_dir: Path,
    cfg: RepoConfig,
    python_exe: str | None = None,
) -> BaselineReport:
    """Verify clean checkout at base_commit, run full baseline pytest, and collect AST map."""
    sha = ensure_repo_at_commit(repo_dir, cfg)
    py_exe = python_exe or sys.executable

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="click-baseline-") as tmp:
        outcomes_path = Path(tmp) / "baseline_outcomes.json"
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        src_path = str((repo_dir / "src").resolve())
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = (
            f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path
        )
        proc = subprocess.run(
            [py_exe, "-c", _NODE_RECORDER_SNIPPET, str(outcomes_path), "-q", "--tb=short"],
            cwd=str(repo_dir),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        duration = round(time.perf_counter() - t0, 2)
        if proc.returncode != 0:
            raise RuntimeError(
                f"Baseline pytest failed at {sha} (rc={proc.returncode}):\n"
                f"{proc.stdout[-2000:]}\n{proc.stderr[-1000:]}"
            )
        outcomes: dict[str, str] = json.loads(outcomes_path.read_text(encoding="utf-8"))

    passed_ids: list[str] = []
    skipped = 0
    failed = 0
    for nid, st in outcomes.items():
        if st == "passed":
            passed_ids.append(nid.replace("\\", "/"))
        elif st in ("skipped", "xfailed"):
            skipped += 1
        elif st == "failed":
            failed += 1

    if failed > 0:
        raise RuntimeError(f"Expected 0 baseline failures at {sha}, observed {failed}")

    portable = select_portable_pass_to_pass(repo_dir, passed_ids, max_total=160)
    inventory = build_module_inventory(repo_dir)

    return BaselineReport(
        repo_slug=cfg.repo_slug,
        base_tag=cfg.base_tag,
        base_commit=sha,
        pytest_passed=len(passed_ids),
        pytest_skipped=skipped,
        pytest_failed=failed,
        pytest_duration_sec=duration,
        portable_pass_to_pass=portable,
        module_inventory=inventory,
    )
