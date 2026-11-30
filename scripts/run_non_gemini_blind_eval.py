#!/usr/bin/env python3
"""Run a cross-vendor (non-Gemini) blind AI solver evaluation using Claude Code CLI.

Addresses self-preference / single-vendor concerns by evaluating Claude Code CLI
(`claude -p --permission-mode acceptEdits`) inside isolated git worktrees containing
ONLY `pallets/click@8.5.1` and `TASK_INSTRUCTION.md` (zero access to `tasks/`, `specs/`,
`solution/`, or hidden tests). Extracts `git diff -- src/`, grades via `tests/grade.py`,
archives patches in `reports/agent_evals/claude_*.patch`, and merges results into
`reports/blind_agent_eval.json`.

Prerequisite: run `claude /login` once in your terminal.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from click_task_factory.config import RepoConfig
from click_task_factory.repo_analyzer import ensure_repo_at_commit, run_git
from click_task_factory.validator import run_local_worktree_grade


def main() -> int:
    parser = argparse.ArgumentParser(description="Run blind cross-vendor Claude Code CLI eval.")
    parser.add_argument("--model", default="sonnet", help="Claude CLI --model alias or exact ID.")
    parser.add_argument("--tasks", nargs="*", default=None, help="Optional subset of task slugs.")
    args = parser.parse_args()

    claude_exe = shutil.which("claude")
    if not claude_exe:
        print("ERROR: `claude` CLI not found on PATH.")
        return 1

    root = Path(__file__).resolve().parent.parent
    cfg = RepoConfig()
    repo_dir = root / ".cache" / "repos" / "click"
    ensure_repo_at_commit(repo_dir, cfg)

    tasks_root = root / "tasks"
    out_dir = root / "reports" / "agent_evals"
    out_dir.mkdir(parents=True, exist_ok=True)
    slugs = args.tasks or sorted(p.name for p in tasks_root.iterdir() if p.is_dir() and (p / "task.toml").is_file())

    claude_runs = []
    for slug in slugs:
        with tempfile.TemporaryDirectory(prefix=f"ctf-claude-blind-{slug}-") as tmp:
            wt = Path(tmp) / "repo"
            run_git(repo_dir, "worktree", "add", "--detach", str(wt), cfg.base_commit)
            try:
                instr = (tasks_root / slug / "instruction.md").read_text(encoding="utf-8")
                (wt / "TASK_INSTRUCTION.md").write_text(instr, encoding="utf-8", newline="\n")
                prompt = (
                    "Read TASK_INSTRUCTION.md in this directory and implement the complete specification "
                    "cleanly inside src/click/ only. Do not modify files under tests/ or TASK_INSTRUCTION.md. "
                    "Verify with pytest using PYTHONPATH=src before finishing."
                )
                print(f"\n>>> Running blind Claude Code ({args.model}) on {slug}...")
                proc = subprocess.run(
                    [
                        claude_exe,
                        "-p",
                        prompt,
                        "--model",
                        args.model,
                        "--permission-mode",
                        "acceptEdits",
                        "--output-format",
                        "json",
                    ],
                    cwd=str(wt),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=600,
                )
                if proc.returncode != 0:
                    print(f"  claude exited {proc.returncode}: {(proc.stderr or proc.stdout)[-400:]}")

                diff = run_git(wt, "diff", "--", "src/").stdout
                patch_path = out_dir / f"claude_{slug}_try1.patch"
                patch_path.write_text(diff, encoding="utf-8", newline="\n")
                apply_path = patch_path if diff.strip() else None

                report, dur = run_local_worktree_grade(
                    task_dir=tasks_root / slug,
                    repo_dir=repo_dir,
                    base_commit=cfg.base_commit,
                    apply_patch_path=apply_path,
                    log_dir=Path(tmp) / "grade_logs",
                    regression_scope="full",
                )
                f2p = report["fail_to_pass"]
                p2p = report["pass_to_pass"]
                rec = {
                    "agent_tier": "cross_vendor_claude",
                    "exact_model_id": f"claude-code-cli:{args.model}",
                    "slug": slug,
                    "attempt": 1,
                    "patch_file": f"reports/agent_evals/claude_{slug}_try1.patch",
                    "patch_bytes": len(diff.encode("utf-8")),
                    "reward": float(report["reward"]),
                    "passed": float(report["reward"]) >= 1.0 - 1e-9,
                    "f2p_passed": int(f2p["passed"]),
                    "f2p_total": int(f2p["total"]),
                    "p2p_passed": int(p2p["passed"]),
                    "p2p_total": int(p2p["total"]),
                    "regression_failed": int(report["regression_failed"]),
                    "grade_duration_sec": dur,
                }
                claude_runs.append(rec)
                print(
                    f"  RESULT: reward={rec['reward']}, f2p={rec['f2p_passed']}/{rec['f2p_total']}, "
                    f"reg_fail={rec['regression_failed']}, patch={rec['patch_bytes']}B"
                )
            finally:
                run_git(repo_dir, "worktree", "remove", "--force", str(wt), check=False)
                run_git(repo_dir, "worktree", "prune", check=False)

    eval_path = root / "reports" / "blind_agent_eval.json"
    be = json.loads(eval_path.read_text(encoding="utf-8"))
    be["cross_vendor_claude_runs"] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": f"claude-code-cli:{args.model}",
        "solved": sum(1 for r in claude_runs if r["passed"]),
        "total": len(claude_runs),
        "pass_at_1_pct": round(100.0 * sum(1 for r in claude_runs if r["passed"]) / len(claude_runs), 1) if claude_runs else 0.0,
        "runs": claude_runs,
    }
    eval_path.write_text(json.dumps(be, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"\nSaved cross-vendor Claude results to {eval_path}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
