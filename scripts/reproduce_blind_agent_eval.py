#!/usr/bin/env python3
"""Reproduce the 36-run blind 2-model pass@1 / pass@3 benchmark from archived patches.

Usage:
    python scripts/reproduce_blind_agent_eval.py            # Full 36-run reproduction
    python scripts/reproduce_blind_agent_eval.py --tries 1  # Fast 12-run smoke check (Try 1 only)
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from click_task_factory.config import RepoConfig
from click_task_factory.repo_analyzer import ensure_repo_at_commit
from click_task_factory.validator import run_local_worktree_grade


def main() -> int:
    parser = argparse.ArgumentParser(description="Reproduce blind pass@k AI agent evaluation.")
    parser.add_argument(
        "--tries",
        type=int,
        default=3,
        choices=(1, 2, 3),
        help="Max attempt number to re-grade (default: 3 = all 36 runs).",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    eval_path = root / "reports" / "blind_agent_eval.json"
    data = json.loads(eval_path.read_text(encoding="utf-8"))
    repo_cfg = RepoConfig()
    repo_dir = root / ".cache" / "repos" / "click"
    ensure_repo_at_commit(repo_dir, repo_cfg)

    runs = [r for r in data["runs"] if int(r.get("attempt", 1)) <= args.tries]
    non_gem_path = root / "reports" / "non_gemini_blind_eval.json"
    if non_gem_path.is_file():
        ng_data = json.loads(non_gem_path.read_text(encoding="utf-8"))
        runs.extend(r for r in ng_data.get("runs", []) if int(r.get("attempt", 1)) <= args.tries)
    mismatches = 0
    print(f"{'Model ID':32s} | {'Task Slug':40s} | {'Try':3s} | {'Rew':4s} | {'F2P':5s} | {'Reg':3s}")
    print("-" * 102)
    with tempfile.TemporaryDirectory(prefix="ctf-repro-passk-") as tmp:
        for run in runs:
            slug = run["slug"]
            patch_path = root / run["patch_file"]
            apply_path = patch_path if patch_path.read_text(encoding="utf-8").strip() else None
            report, _dur = run_local_worktree_grade(
                task_dir=root / "tasks" / slug,
                repo_dir=repo_dir,
                base_commit=repo_cfg.base_commit,
                apply_patch_path=apply_path,
                log_dir=Path(tmp) / f"{run['agent_tier']}_{slug}_t{run['attempt']}",
                regression_scope="full",
            )
            f2p = report["fail_to_pass"]
            reg_fail = int(report["regression_failed"])
            reward = float(report["reward"])
            print(
                f"{run['exact_model_id']:32s} | {slug:40s} | {run['attempt']:3d} | "
                f"{reward:4.2f} | {f2p['passed']:2d}/{f2p['total']:<2d} | {reg_fail:3d}"
            )
            if (
                abs(reward - float(run["reward"])) > 1e-6
                or f2p["passed"] != run["f2p_passed"]
                or reg_fail != run["regression_failed"]
            ):
                mismatches += 1
                print(
                    f"  MISMATCH: expected reward={run['reward']} f2p={run['f2p_passed']} reg={run['regression_failed']}"
                )

    if mismatches:
        print(f"\nFAILED: {mismatches} reproduction mismatch(es).")
        return 1
    print(f"\nSUCCESS: All {len(runs)} blind-agent trajectories reproduced identically.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
