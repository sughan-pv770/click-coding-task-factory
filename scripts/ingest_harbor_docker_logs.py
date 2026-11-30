#!/usr/bin/env python3
"""Ingest verified Harbor Docker `nop`/`oracle` logs into reports/ and rebuild the deck.

Automatically invoked by `scripts/run_harbor_docker_validation.sh` after real
`harbor run -a nop` and `harbor run -a oracle` trials complete inside Docker.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def _find_json(root: Path, filename: str) -> dict:
    for p in sorted(root.rglob(filename)):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
    return {}


def _find_reward(root: Path) -> float | None:
    for p in sorted(root.rglob("reward.txt")):
        try:
            return float(p.read_text(encoding="utf-8").strip())
        except ValueError:
            continue
    res = _find_json(root, "result.json")
    rewards = (res.get("verifier_result") or {}).get("rewards") or {}
    if "reward" in rewards:
        return float(rewards["reward"])
    return None


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    logs_root = repo_root / "reports" / "harbor_docker_logs"
    summary_path = repo_root / "reports" / "validation_summary.json"
    if not logs_root.is_dir() or not summary_path.is_file():
        print("Missing reports/harbor_docker_logs or reports/validation_summary.json")
        return 1

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    updated = 0
    for task in summary.get("tasks", []):
        slug = task["slug"]
        for mode in ("nop", "oracle"):
            trial_dir = logs_root / slug / mode
            if not trial_dir.is_dir():
                continue
            reward = _find_reward(trial_dir)
            rep = _find_json(trial_dir, "report.json")
            expected = 0.0 if mode == "nop" else 1.0
            key = f"{mode}_result"
            if reward is not None and key in task and task[key] is not None:
                f2p = rep.get("fail_to_pass", {})
                p2p = rep.get("pass_to_pass", {})
                reg_fail = int(rep.get("regression_failed", 0))
                task[key]["execution_mode"] = "harbor-docker"
                task[key]["actual_reward"] = reward
                task[key]["passed_expectation"] = (
                    abs(reward - expected) < 1e-6 and reg_fail == 0
                )
                if f2p:
                    task[key]["f2p_passed"] = int(f2p.get("passed", task[key]["f2p_passed"]))
                    task[key]["f2p_total"] = int(f2p.get("total", task[key]["f2p_total"]))
                if p2p:
                    task[key]["p2p_passed"] = int(p2p.get("passed", task[key]["p2p_passed"]))
                    task[key]["p2p_total"] = int(p2p.get("total", task[key]["p2p_total"]))
                task[key]["regression_failed"] = reg_fail
                task[key]["command"] = (
                    f"harbor run -p tasks/{slug} -a {mode} -k 1 "
                    f"-o reports/harbor_docker_logs/{slug}/{mode} --no-delete -y"
                )
                updated += 1

    if updated > 0:
        summary["docker_available"] = True
        summary["generated_at"] = datetime.now(timezone.utc).isoformat()
        summary_path.write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        print(f"Updated {updated} Harbor Docker trial records in {summary_path}.")
    else:
        print("No Docker trial rewards found to ingest.")
        return 1

    # Regenerate VALIDATION_EVIDENCE.md and pitch deck if builder exists
    from click_task_factory.config import FactoryRunReport, SynthesisResult
    from click_task_factory.reporter import write_validation_reports

    run_report = FactoryRunReport.model_validate(summary)
    trace_path = repo_root / "reports" / "generation_trace.json"
    synth_results: list[SynthesisResult] = []
    if trace_path.is_file():
        raw_trace = json.loads(trace_path.read_text(encoding="utf-8"))
        for item in raw_trace:
            synth_results.append(
                SynthesisResult(
                    slug=item["slug"],
                    title=item.get("title", item["slug"]),
                    variation_axis=item["variation_axis"],
                    subsystem=item["subsystem"],
                    difficulty=item.get("difficulty", "medium"),
                    provider=item["provider"],
                    model=item["model"],
                    novelty_verified=item["novelty_verified"],
                    novelty_details=item["novelty_details"],
                    patch_text="",
                    changed_files=item["changed_files"],
                    patch_lines_added=item["patch_lines_added"],
                    patch_lines_removed=item["patch_lines_removed"],
                    test_file_name="",
                    test_code="",
                    instruction_md="",
                    tags=[],
                    fail_to_pass=[f"t{i}" for i in range(item["fail_to_pass_count"])],
                    pass_to_pass=[f"p{i}" for i in range(item["pass_to_pass_count"])],
                    attempts=item["attempts"],
                )
            )
    write_validation_reports(run_report, synth_results, repo_root / "reports")
    print("Regenerated reports/VALIDATION_EVIDENCE.md with verified harbor-docker results.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
