#!/usr/bin/env python3
"""Run a real live-LLM task generation proof (fresh seed) and archive all verified artifacts.

Supports:
  - Claude Code CLI (`--provider claude-cli`, after `claude /login`)
  - LiteLLM (`--provider litellm --model <model_id>`, with ANTHROPIC_API_KEY / OPENAI_API_KEY / GEMINI_API_KEY)

Archives the live-invented Harbor task, raw synthesis trace, lint output, nop/oracle scores,
6-operator AST mutation kill rate, and measured runtime into `reports/live_llm_proof/`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from click_task_factory.config import RepoConfig
from click_task_factory.llm_providers import resolve_provider
from click_task_factory.mutator import run_mutation_suite_for_task
from click_task_factory.packager import package_harbor_task
from click_task_factory.repo_analyzer import verify_baseline
from click_task_factory.synthesizer import synthesize_task
from click_task_factory.validator import validate_task
from click_task_factory.variation import CLICK_VARIATION_AXES

load_dotenv()


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute and archive a real live-LLM task generation run.")
    parser.add_argument("--provider", choices=("claude-cli", "litellm"), default="claude-cli")
    parser.add_argument("--model", default=None, help="Explicit model ID (e.g. anthropic/claude-sonnet-4-6).")
    parser.add_argument("--seed", type=int, default=42, help="Novelty seed for live generation.")
    parser.add_argument("--axis-index", type=int, default=1, help="Index into CLICK_VARIATION_AXES (0..5).")
    parser.add_argument("--mode", choices=("auto", "docker", "local"), default="auto")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    proof_dir = root / "reports" / "live_llm_proof"
    tasks_out = proof_dir / "tasks"
    runs_out = proof_dir / "runs"
    proof_dir.mkdir(parents=True, exist_ok=True)

    cfg = RepoConfig()
    repo_dir = root / ".cache" / "repos" / "click"
    baseline = verify_baseline(repo_dir, cfg)
    prov = resolve_provider(mode=args.provider, model=args.model, seed=args.seed)
    axis = CLICK_VARIATION_AXES[args.axis_index]

    print(f"=== Live LLM Generation Proof: provider={prov.provider_name}, model={prov.model_name}, seed={args.seed} ===", flush=True)
    print(f"Target axis: {axis.axis_id} ({axis.label})", flush=True)

    existing_slugs = sorted(
        d.name for d in (root / "tasks").iterdir() if d.is_dir() and (d / "task.toml").is_file()
    ) if (root / "tasks").is_dir() else []

    t0 = time.perf_counter()
    res = synthesize_task(
        axis=axis,
        repo_dir=repo_dir,
        cfg=cfg,
        baseline=baseline,
        provider=prov,
        existing_slugs=existing_slugs,
        max_repair_attempts=5,
    )
    synth_sec = round(time.perf_counter() - t0, 2)
    task_dir = package_harbor_task(res, tasks_out, cfg)
    val = validate_task(task_dir, repo_dir, cfg, runs_out, mode=args.mode)
    mutants, kill_rate = run_mutation_suite_for_task(task_dir, repo_dir, runs_out)

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "provider": prov.provider_name,
        "model": prov.model_name,
        "seed": args.seed,
        "axis_id": axis.axis_id,
        "slug": res.slug,
        "title": res.title,
        "task_dir": str(task_dir.relative_to(root)),
        "synthesis_duration_sec": synth_sec,
        "api_calls": getattr(prov, "api_calls", None),
        "prompt_tokens": getattr(prov, "prompt_tokens", None),
        "completion_tokens": getattr(prov, "completion_tokens", None),
        "total_tokens": getattr(prov, "total_tokens", None),
        "attempts": [a.model_dump() for a in res.attempts],
        "novelty_verified": res.novelty_verified,
        "novelty_details": res.novelty_details,
        "changed_files": res.changed_files,
        "patch_lines_added": res.patch_lines_added,
        "patch_lines_removed": res.patch_lines_removed,
        "harbor_lint_passed": val.harbor_lint_passed,
        "harbor_lint_findings": len(val.harbor_lint_findings),
        "nop_reward": val.nop_result.actual_reward if val.nop_result else None,
        "oracle_reward": val.oracle_result.actual_reward if val.oracle_result else None,
        "execution_mode": val.oracle_result.execution_mode if val.oracle_result else None,
        "f2p_total": val.oracle_result.f2p_total if val.oracle_result else 0,
        "mutant_kill_rate_pct": kill_rate,
        "mutants_killed": sum(1 for m in mutants if m.killed),
        "mutants_total": len(mutants),
        "overall_passed": bool(val.overall_passed and kill_rate >= 80.0),
    }
    out_json = proof_dir / "live_generation_summary.json"
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=2))
    return 0 if summary["overall_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
