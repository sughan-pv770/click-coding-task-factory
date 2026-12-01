#!/usr/bin/env python3
"""Independent cross-vendor (non-Gemini) blind coding evaluation via LiteLLM.

Runs an external non-Gemini model (e.g., `groq/openai/gpt-oss-20b`, OpenAI
open-weights hosted on Groq) in a minimal standalone Python blind coding harness
(completely independent of Antigravity IDE) across all 6 packaged tasks inside
pristine `git worktree` sandboxes at `pallets/click@8.5.1`.

Strict Blind Isolation Contract:
- Model receives ONLY `tasks/<slug>/instruction.md` plus requested slices of
  pristine `pallets/click@8.5.1` files under `src/click/`.
- Zero access to `tasks/`, `specs/`, `solution/`, or hidden tests.
- Only `git diff -- src/` is extracted, archived in `reports/agent_evals/`, and
  graded strictly via `tasks/<slug>/tests/grade.py`.

Protocol (Aider-style SEARCH/REPLACE blocks — avoids JSON-escaping corruption):
1. Phase 1: Model receives `instruction.md` + dynamic AST outline of `src/click/*.py`
   and outputs JSON (`response_format=json_object`) requesting up to 5 focused
   `(path, start_line, end_line)` slices.
2. Phase 2: Model receives those exact slices and emits raw Python edits using
   `<<<EDIT path="..." mode="replace|lines|append">>>` blocks (no JSON escaping).
3. Smoke-check & Repair: Harness verifies non-empty `src/` diff, Python imports,
   and upstream `tests/test_info_dict.py` + `tests/test_imports.py` (NO hidden
   tests), giving up to 2 repair turns on apply/import/smoke errors.
4. Grading: Extracts `git diff -- src/` and grades via `tasks/<slug>/tests/grade.py`.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def _strip_think(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def _extract_json(text: str) -> dict[str, Any]:
    text = _strip_think(text)
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence:
        return json.loads(fence.group(1))
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError(f"No JSON object found (len={len(text)})")


def _build_ast_outline(worktree: Path) -> str:
    """Build a compact dynamic AST symbol outline of src/click/*.py (<1,400 tokens)."""
    lines_out: list[str] = []
    for py_file in sorted((worktree / "src" / "click").glob("*.py")):
        rel = py_file.relative_to(worktree).as_posix()
        src = py_file.read_text(encoding="utf-8", errors="replace")
        n_lines = len(src.splitlines())
        try:
            tree = ast.parse(src)
        except SyntaxError:
            lines_out.append(f"{rel} ({n_lines}L)")
            continue
        classes = [f"{n.name}(L{n.lineno}-{n.end_lineno})" for n in tree.body if isinstance(n, ast.ClassDef)]
        funcs = [f"{n.name}(L{n.lineno})" for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        summary = ", ".join((classes[:12] + funcs[:8]))
        lines_out.append(f"{rel} ({n_lines}L): {summary}")
    return "\n".join(lines_out)


def _read_slices(worktree: Path, requests: list[dict[str, Any]]) -> str:
    chunks: list[str] = []
    wt = worktree.resolve()
    total_chars = 0
    for req in requests[:5]:
        rel = str(req.get("path", "")).replace("\\", "/").lstrip("/")
        if not rel.startswith("src/"):
            continue
        p = (worktree / rel).resolve()
        if (p != wt and wt not in p.parents) or not p.is_file():
            continue
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        s = max(1, int(req.get("start_line", 1)))
        e = min(len(lines), max(s, min(s + 119, int(req.get("end_line", s + 90)))))
        body = "\n".join(f"{i:4d}| {lines[i - 1]}" for i in range(s, e + 1))
        chunk = f"### {rel} (L{s}-L{e} of {len(lines)})\n```python\n{body}\n```"
        if total_chars + len(chunk) > 12500:
            chunk = chunk[: max(500, 12500 - total_chars)] + "\n... (trimmed)\n```"
            chunks.append(chunk)
            break
        chunks.append(chunk)
        total_chars += len(chunk)
    return "\n\n".join(chunks)


_EDIT_BLOCK_RE = re.compile(
    r"<<<EDIT\s+([^>]+)>>>\s*\n(.*?)\n<<<END>>>",
    flags=re.DOTALL,
)


def _parse_edit_blocks(raw_text: str) -> list[dict[str, Any]]:
    text = _strip_think(raw_text).replace("\r\n", "\n")
    edits: list[dict[str, Any]] = []
    for m in _EDIT_BLOCK_RE.finditer(text):
        header, body = m.group(1), m.group(2)
        attrs = dict(re.findall(r'(\w+)\s*=\s*"([^"]*)"', header))
        path = attrs.get("path", "").strip()
        mode = attrs.get("mode", "replace").strip().lower()
        if mode == "replace" and "<<<SEARCH>>>" in body and "<<<REPLACE>>>" in body:
            after_s = body.split("<<<SEARCH>>>\n", 1)[1] if "<<<SEARCH>>>\n" in body else body.split("<<<SEARCH>>>", 1)[1]
            parts = after_s.split("\n<<<REPLACE>>>\n", 1)
            if len(parts) != 2:
                parts = after_s.split("<<<REPLACE>>>", 1)
            edits.append({"path": path, "action": "replace", "target": parts[0], "replacement": parts[1].lstrip("\n") if len(parts) == 2 else ""})
        elif mode == "lines":
            edits.append({
                "path": path,
                "action": "replace_lines",
                "start_line": int(attrs.get("start", "1")),
                "end_line": int(attrs.get("end", attrs.get("start", "1"))),
                "new_text": body,
            })
        elif mode == "append":
            edits.append({"path": path, "action": "append", "replacement": body + "\n"})
    return edits


def _apply_edits(worktree: Path, edits: list[dict[str, Any]]) -> list[str]:
    if not edits:
        return ["No <<<EDIT ...>>> blocks found in response. You MUST emit at least one edit block under src/click/."]
    errors: list[str] = []
    wt = worktree.resolve()
    for idx, ed in enumerate(edits, 1):
        rel = str(ed.get("path", "")).replace("\\", "/").lstrip("/")
        if not rel.startswith("src/"):
            errors.append(f"Edit {idx}: path '{rel}' is outside src/.")
            continue
        p = (worktree / rel).resolve()
        if (p != wt and wt not in p.parents) or not p.is_file():
            errors.append(f"Edit {idx}: file missing or invalid: {rel}")
            continue
        content = p.read_text(encoding="utf-8").replace("\r\n", "\n")
        action = ed["action"]
        if action == "append":
            if content and not content.endswith("\n"):
                content += "\n"
            p.write_text(content + ed["replacement"], encoding="utf-8", newline="\n")
        elif action == "replace_lines":
            lines = content.splitlines()
            s = max(1, int(ed["start_line"]))
            e = int(ed["end_line"])
            new_lines = ed["new_text"].splitlines() if ed["new_text"] != "" else []
            if e < s:
                pos = min(len(lines), s - 1)
                updated = lines[:pos] + new_lines + lines[pos:]
            else:
                updated = lines[: s - 1] + new_lines + lines[min(len(lines), e) :]
            p.write_text("\n".join(updated) + "\n", encoding="utf-8", newline="\n")
        else:
            target = ed["target"]
            cnt = content.count(target) if target else 0
            if cnt != 1:
                errors.append(f"Edit {idx} ({rel}): SEARCH block matched {cnt} times (expected 1). Use exact lines or mode=\"lines\".")
                continue
            p.write_text(content.replace(target, ed["replacement"], 1), encoding="utf-8", newline="\n")
    return errors


def _smoke_check_worktree(worktree: Path) -> tuple[bool, str]:
    diff_chk = subprocess.run(["git", "-C", str(worktree), "diff", "--", "src/"], capture_output=True, text=True)
    if not diff_chk.stdout.strip():
        return False, "No changes produced in src/ (empty git diff)."
    env = dict(os.environ)
    env["PYTHONPATH"] = str((worktree / "src").resolve())
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p1 = subprocess.run(
        [sys.executable, "-c", "import click, click.core, click.types, click.termui, click.exceptions, click.shell_completion; print('OK')"],
        cwd=str(worktree), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
    )
    if p1.returncode != 0:
        return False, f"Import/Syntax failed:\n{(p1.stdout + p1.stderr)[-1600:]}"
    p2 = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=short", "tests/test_info_dict.py", "tests/test_imports.py"],
        cwd=str(worktree), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45,
    )
    if p2.returncode != 0:
        return False, f"Upstream smoke tests failed:\n{(p2.stdout + p2.stderr)[-1600:]}"
    return True, "OK"


def _parse_retry_delay(err_text: str, default_s: float) -> float:
    m = re.search(r"try again in\s+([0-9]+(?:\.[0-9]+)?)s", err_text, re.I)
    if m:
        return min(60.0, max(2.0, float(m.group(1)) + 1.5))
    return default_s


def _call_llm(
    model: str,
    system_prompt: str,
    user_prompt: str,
    seed: int,
    max_tokens: int,
    stats: dict[str, int],
    json_mode: bool = False,
) -> str:
    import litellm

    litellm.suppress_debug_info = True
    last_err: Exception | None = None
    for retry in range(6):
        try:
            call_kwargs: dict[str, Any] = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
                "max_tokens": max_tokens,
                "seed": seed,
            }
            if "gpt-oss" in model.lower():
                call_kwargs["reasoning_effort"] = "low"
            if json_mode:
                call_kwargs["response_format"] = {"type": "json_object"}
            resp = litellm.completion(**call_kwargs)
            stats["api_calls"] += 1
            usage = getattr(resp, "usage", None)
            if usage is not None:
                stats["prompt_tokens"] += int(getattr(usage, "prompt_tokens", 0) or 0)
                stats["completion_tokens"] += int(getattr(usage, "completion_tokens", 0) or 0)
                stats["total_tokens"] += int(getattr(usage, "total_tokens", 0) or 0)
            return resp.choices[0].message.content or ""
        except Exception as exc:
            last_err = exc
            msg = str(exc)
            if "RateLimit" in type(exc).__name__ or "429" in msg:
                if "tokens per day" in msg.lower() or "tpd" in msg.lower() or "request too large" in msg.lower():
                    raise RuntimeError(f"Groq limit: {msg[:240]}") from exc
                wait_s = _parse_retry_delay(msg, 12.0 * (retry + 1))
                print(f"    [429 TPM, sleeping {wait_s:.1f}s]", flush=True)
                time.sleep(wait_s)
                continue
            raise
    assert last_err is not None
    raise last_err


def _solve_task_blind(
    model: str,
    instruction_md: str,
    worktree: Path,
    seed: int,
) -> dict[str, Any]:
    stats: dict[str, Any] = {"api_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "repair_turns": 0}
    outline = _build_ast_outline(worktree)

    # Phase 1: Select source slices (JSON mode)
    p1_sys = (
        "You are a Python engineer working on pallets/click 8.5.1. "
        "Output valid JSON: {\"reads\": [{\"path\": \"src/click/...\", \"start_line\": 1, \"end_line\": 120}]}. "
        "Request 2 to 5 focused line ranges (max 120 lines each) covering the exact code to inspect."
    )
    p1_user = (
        f"## Feature Specification\n{instruction_md}\n\n"
        f"## Repository AST Outline (src/click/)\n{outline}\n\n"
        "Output JSON with key `reads`."
    )
    raw_plan = _call_llm(model, p1_sys, p1_user, seed=seed, max_tokens=1000, stats=stats, json_mode=True)
    plan = _extract_json(raw_plan)
    reads = plan.get("reads") or [
        {"path": "src/click/__init__.py", "start_line": 1, "end_line": 144},
        {"path": "src/click/core.py", "start_line": 1000, "end_line": 1120},
    ]
    code_context = _read_slices(worktree, reads)
    time.sleep(8.0)

    # Phase 2: Emit raw Python edits using SEARCH/REPLACE / LINES / APPEND blocks (zero JSON escaping!)
    p2_sys = (
        "You are a Python library engineer implementing a feature in pallets/click 8.5.1. "
        "Output ONLY edit blocks using this exact format (NO line-number prefixes in your code!):\n\n"
        "<<<EDIT path=\"src/click/core.py\" mode=\"replace\">>>\n"
        "<<<SEARCH>>>\n"
        "<exact existing lines from file>\n"
        "<<<REPLACE>>>\n"
        "<new Python lines>\n"
        "<<<END>>>\n\n"
        "You may also use `mode=\"append\"` (appends body to EOF, great for adding a new class in types.py) "
        "or `mode=\"lines\" start=\"100\" end=\"115\"` (replaces 1-based inclusive line range). "
        "Edit ONLY files under src/click/. Preserve 100% backward compatibility (to_info_dict defaults & light imports)."
    )
    p2_user = (
        f"## Feature Specification\n{instruction_md}\n\n"
        f"## Source Code Slices (line numbers 'NNNN| ' are for reference ONLY — omit them!)\n{code_context}\n\n"
        "Emit the complete <<<EDIT ...>>> blocks implementing the entire feature cleanly."
    )

    raw_edits = _call_llm(model, p2_sys, p2_user, seed=seed, max_tokens=4500, stats=stats, json_mode=False)
    last_error: str | None = None

    for attempt in range(3):
        subprocess.run(["git", "-C", str(worktree), "checkout", "--", "."], check=True, capture_output=True)
        edits = _parse_edit_blocks(raw_edits)
        apply_errs = _apply_edits(worktree, edits)
        if not apply_errs:
            ok, smoke_msg = _smoke_check_worktree(worktree)
            if ok:
                last_error = None
                break
            diag = smoke_msg
        else:
            diag = "Edit application errors:\n" + "\n".join(apply_errs)
        last_error = diag
        if attempt < 2:
            stats["repair_turns"] += 1
            time.sleep(15.0)
            repair_user = (
                f"Your previous edits failed:\n```\n{diag[:1500]}\n```\n\n"
                f"Reference slices:\n{code_context[:6500]}\n\n"
                f"Your previous output (truncated):\n{raw_edits[:3500]}\n\n"
                "Re-emit ALL corrected <<<EDIT ...>>> blocks cleanly."
            )
            raw_edits = _call_llm(model, p2_sys, repair_user, seed=seed + attempt + 1, max_tokens=4500, stats=stats, json_mode=False)

    stats["last_error"] = last_error
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Run standalone non-Gemini blind evaluation via LiteLLM.")
    parser.add_argument("--model", default="groq/openai/gpt-oss-20b")
    parser.add_argument("--tag", default="gpt_oss_20b")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--slugs", nargs="*", default=None)
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    repo_dir = root / ".cache" / "repos" / "click"
    base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
    evals_dir = root / "reports" / "agent_evals"
    evals_dir.mkdir(parents=True, exist_ok=True)

    task_dirs = sorted(
        d for d in (root / "tasks").iterdir() if d.is_dir() and (d / "task.toml").is_file()
    )
    if args.slugs:
        allowed = set(args.slugs)
        task_dirs = [d for d in task_dirs if d.name in allowed]

    runs: list[dict[str, Any]] = []
    for task_dir in task_dirs:
        slug = task_dir.name
        print(f"\n=== Non-Gemini Blind Eval ({args.model}): {slug} ===", flush=True)
        wt = Path(tempfile.mkdtemp(prefix=f"blind-{args.tag}-"))
        shutil.rmtree(wt)
        subprocess.run(
            ["git", "-C", str(repo_dir), "worktree", "add", "--detach", str(wt), base_commit],
            check=True,
            capture_output=True,
        )
        t0 = time.perf_counter()
        api_err: str | None = None
        telemetry: dict[str, Any] = {"api_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "repair_turns": 0}
        try:
            instruction_md = (task_dir / "instruction.md").read_text(encoding="utf-8")
            try:
                telemetry = _solve_task_blind(args.model, instruction_md, wt, args.seed)
                api_err = telemetry.get("last_error")
            except Exception as exc:
                api_err = f"{type(exc).__name__}: {str(exc)[:240]}"
                print(f"  [solver error: {api_err}]", flush=True)

            diff_proc = subprocess.run(
                ["git", "-C", str(wt), "diff", "--no-color", "--", "src/"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            patch_text = diff_proc.stdout.replace("\r\n", "\n")
            patch_path = evals_dir / f"{args.tag}_{slug}_try1.patch"
            patch_path.write_text(patch_text, encoding="utf-8", newline="\n")

            log_dir = wt / "_grade_logs"
            env = dict(os.environ)
            env["HARBOR_TESTS_DIR"] = str((task_dir / "tests").resolve())
            env["HARBOR_REPO_DIR"] = str(wt.resolve())
            env["HARBOR_LOG_DIR"] = str(log_dir.resolve())
            env["HARBOR_PYTHON_EXE"] = sys.executable
            env["PYTHONPATH"] = str((wt / "src").resolve())
            subprocess.run(
                [sys.executable, str((task_dir / "tests" / "grade.py").resolve())],
                cwd=str(wt),
                env=env,
                capture_output=True,
                text=True,
            )
            rep = json.loads((log_dir / "report.json").read_text(encoding="utf-8"))
            duration = round(time.perf_counter() - t0, 2)
            f2p = rep["fail_to_pass"]
            p2p = rep["pass_to_pass"]
            reward = float(rep["reward"])
            reg_fail = int(rep["regression_failed"])
            passed = abs(reward - 1.0) < 1e-6 and reg_fail == 0
            failed_f2p = [k.split("::")[-1] for k, v in f2p.get("details", {}).items() if v != "passed"]
            failed_reg = list(p2p.get("suite_failed_tests", []))[:5]

            rec = {
                "agent_tier": f"cross_vendor_{args.tag}",
                "exact_model_id": args.model,
                "harness": "standalone_litellm_search_replace (non-Antigravity)",
                "slug": slug,
                "attempt": 1,
                "patch_file": patch_path.relative_to(root).as_posix(),
                "patch_bytes": len(patch_text.encode("utf-8")),
                "api_calls": int(telemetry.get("api_calls", 0)),
                "repair_turns": int(telemetry.get("repair_turns", 0)),
                "prompt_tokens": int(telemetry.get("prompt_tokens", 0)),
                "completion_tokens": int(telemetry.get("completion_tokens", 0)),
                "total_tokens": int(telemetry.get("total_tokens", 0)),
                "duration_sec": duration,
                "reward": reward,
                "passed": passed,
                "f2p_passed": int(f2p["passed"]),
                "f2p_total": int(f2p["total"]),
                "p2p_passed": int(p2p["passed"]),
                "p2p_total": int(p2p["total"]),
                "regression_failed": reg_fail,
                "failed_f2p_tests": failed_f2p,
                "failed_regression_tests": failed_reg,
                "api_error": api_err,
            }
            runs.append(rec)
            print(
                f"  -> {slug}: reward={reward:.4f} passed={passed} "
                f"f2p={rec['f2p_passed']}/{rec['f2p_total']} reg_fail={reg_fail} "
                f"patch={rec['patch_bytes']}B calls={rec['api_calls']} repairs={rec['repair_turns']} "
                f"tokens={rec['total_tokens']}",
                flush=True,
            )
        finally:
            subprocess.run(
                ["git", "-C", str(repo_dir), "worktree", "remove", "--force", str(wt)],
                capture_output=True,
            )
            shutil.rmtree(wt, ignore_errors=True)
        time.sleep(8.0)

    subprocess.run(["git", "-C", str(repo_dir), "worktree", "prune"], capture_output=True)

    solved = sum(1 for r in runs if r["passed"])
    non_empty = [r for r in runs if r["patch_bytes"] > 0]
    non_empty_solved = sum(1 for r in non_empty if r["passed"])
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "exact_model_id": args.model,
        "vendor_family": "OpenAI open-weights (hosted on Groq; non-Gemini)",
        "harness": "standalone_litellm_search_replace (independent of Antigravity IDE)",
        "seed": args.seed,
        "total_tasks": len(runs),
        "solved_tasks": solved,
        "pass_at_1_pct": round(100.0 * solved / len(runs), 1) if runs else 0.0,
        "non_empty_attempts": len(non_empty),
        "non_empty_solved": non_empty_solved,
        "non_empty_pass_rate_pct": round(100.0 * non_empty_solved / len(non_empty), 1) if non_empty else 0.0,
        "total_tokens": sum(r["total_tokens"] for r in runs),
        "runs": runs,
    }
    out_path = root / "reports" / "non_gemini_blind_eval.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        f"\nSUMMARY ({args.model}): {solved}/{len(runs)} ({out['pass_at_1_pct']}%) | "
        f"non-empty={non_empty_solved}/{len(non_empty)} | total_tokens={out['total_tokens']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
