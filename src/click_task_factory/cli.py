"""Command-line interface for the Automated Coding Task Factory (`click-task-factory`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import harbor
import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from click_task_factory.config import (
    FactoryRunReport,
    RepoConfig,
    SynthesisResult,
)
from click_task_factory.llm_providers import resolve_provider
from click_task_factory.mutator import run_mutation_suite_for_task
from click_task_factory.packager import package_harbor_task
from click_task_factory.repo_analyzer import ensure_repo_at_commit, verify_baseline
from click_task_factory.reporter import write_validation_reports
from click_task_factory.synthesizer import synthesize_task
from click_task_factory.validator import is_docker_running, validate_task
from click_task_factory.variation import CLICK_VARIATION_AXES, audit_variation

load_dotenv()

app = typer.Typer(
    name="click-task-factory",
    help="Automated Harbor v0.25.x Coding Task Factory for pallets/click (Team Pirates).",
    no_args_is_help=True,
)
console = Console()


@app.command()
def inspect(
    repo_dir: Path = typer.Option(
        Path(".cache/repos/click"), help="Local clone directory for pallets/click."
    ),
    base_commit: str = typer.Option(
        RepoConfig().base_commit, help="Pinned 40-char git commit SHA."
    ),
) -> None:
    """Clone/verify pallets/click at base_commit, run baseline pytest, and display AST map."""
    cfg = RepoConfig(base_commit=base_commit)
    console.print(f"[bold cyan]Verifying baseline for {cfg.repo_slug} @ {cfg.base_commit[:12]}...[/]")
    baseline = verify_baseline(repo_dir, cfg)

    table = Table(title=f"Baseline Verified: {baseline.repo_slug} ({baseline.base_tag})")
    table.add_column("Metric", style="bold")
    table.add_column("Value")
    table.add_row("Commit SHA", baseline.base_commit)
    table.add_row("Passed Tests", str(baseline.pytest_passed))
    table.add_row("Skipped Tests", str(baseline.pytest_skipped))
    table.add_row("Failed Tests", str(baseline.pytest_failed))
    table.add_row("Pytest Duration", f"{baseline.pytest_duration_sec}s")
    table.add_row("Portable pass_to_pass Pool", str(len(baseline.portable_pass_to_pass)))
    table.add_row("Indexed Python Modules", str(len(baseline.module_inventory)))
    console.print(table)


@app.command()
def generate(
    repo_dir: Path = typer.Option(Path(".cache/repos/click"), help="Local click repo clone."),
    output_dir: Path = typer.Option(Path("tasks"), help="Output directory for Harbor task packages."),
    specs_dir: Path = typer.Option(Path("specs"), help="Spec blueprints dir (for deterministic replay mode)."),
    provider: str = typer.Option(
        "auto", help="Provider: litellm | claude-cli (live LLM) | blueprint (deterministic CI replay) | auto."
    ),
    model: str | None = typer.Option(None, help="Optional LLM model override."),
    seed: int | None = typer.Option(None, help="Optional integer seed for live LLM generation runs."),
    count: int = typer.Option(
        len(CLICK_VARIATION_AXES),
        min=1,
        max=len(CLICK_VARIATION_AXES),
        help="Number of distinct tasks to generate (1..6).",
    ),
    max_repairs: int = typer.Option(3, min=1, max=5, help="Max closed-loop self-repair retries."),
) -> None:
    """Run automated task synthesis across orthogonal variation axes and emit Harbor packages."""
    cfg = RepoConfig()
    baseline = verify_baseline(repo_dir, cfg)
    prov = resolve_provider(mode=provider, model=model, specs_dir=specs_dir, seed=seed)
    console.print(
        f"[bold green]Provider:[/] {prov.provider_name} ({prov.model_name}) | "
        f"[bold green]Baseline:[/] {baseline.pytest_passed} passed (0 failed)"
    )

    axes = CLICK_VARIATION_AXES[:count]
    existing_slugs: list[str] = []
    results: list[SynthesisResult] = []
    for axis in axes:
        console.print(f"\n[bold cyan]>>> Synthesizing axis:[/] {axis.axis_id} ({axis.label})")
        res = synthesize_task(
            axis=axis,
            repo_dir=repo_dir,
            cfg=cfg,
            baseline=baseline,
            provider=prov,
            existing_slugs=existing_slugs,
            max_repair_attempts=max_repairs,
        )
        task_path = package_harbor_task(res, output_dir, cfg)
        existing_slugs.append(res.slug)
        results.append(res)
        console.print(
            f"[green]Packaged[/] `{res.slug}` -> {task_path} "
            f"(+{res.patch_lines_added}/-{res.patch_lines_removed}, "
            f"{len(res.fail_to_pass)} F2P, {len(res.pass_to_pass)} P2P)"
        )


@app.command()
def validate(
    tasks_dir: Path = typer.Option(Path("tasks"), help="Directory containing Harbor task folders."),
    repo_dir: Path = typer.Option(Path(".cache/repos/click"), help="Local click repo clone."),
    out_dir: Path = typer.Option(Path(".harbor_runs"), help="Directory for trial/verifier logs."),
    mode: Literal["auto", "docker", "local"] = typer.Option(
        "auto", help="Execution mode: auto (Docker if running else worktree), docker, or local."
    ),
) -> None:
    """Validate all packaged Harbor tasks (harbor lint ALL + nop=0.0 + oracle=1.0)."""
    cfg = RepoConfig()
    ensure_repo_at_commit(repo_dir, cfg)
    task_dirs = sorted(p for p in tasks_dir.iterdir() if p.is_dir() and (p / "task.toml").is_file())
    if not task_dirs:
        raise typer.BadParameter(f"No Harbor tasks found under {tasks_dir}")

    table = Table(title="Harbor v0.25.x Validation Matrix")
    table.add_column("Task")
    table.add_column("Lint (ALL)")
    table.add_column("nop")
    table.add_column("oracle")
    table.add_column("Mode")
    table.add_column("Status")

    all_ok = True
    for td in task_dirs:
        rep = validate_task(td, repo_dir, cfg, out_dir, mode=mode)
        all_ok = all_ok and rep.overall_passed
        table.add_row(
            rep.slug,
            "[green]PASS[/]" if rep.harbor_lint_passed else f"[red]FAIL ({len(rep.harbor_lint_findings)})[/]",
            f"{rep.nop_result.actual_reward}" if rep.nop_result else "N/A",
            f"{rep.oracle_result.actual_reward}" if rep.oracle_result else "N/A",
            rep.oracle_result.execution_mode if rep.oracle_result else "N/A",
            "[bold green]PASS[/]" if rep.overall_passed else "[bold red]FAIL[/]",
        )
    console.print(table)
    if not all_ok:
        raise typer.Exit(code=1)


@app.command()
def mutate(
    tasks_dir: Path = typer.Option(Path("tasks"), help="Directory containing Harbor task folders."),
    repo_dir: Path = typer.Option(Path(".cache/repos/click"), help="Local click repo clone."),
    out_dir: Path = typer.Option(Path(".harbor_runs"), help="Directory for mutant verifier logs."),
) -> None:
    """Run automated AST mutation testing across all packaged Harbor tasks."""
    cfg = RepoConfig()
    ensure_repo_at_commit(repo_dir, cfg)
    task_dirs = sorted(p for p in tasks_dir.iterdir() if p.is_dir() and (p / "task.toml").is_file())

    table = Table(title="Automated AST Mutation Testing Results")
    table.add_column("Task")
    table.add_column("Mutants")
    table.add_column("Killed")
    table.add_column("Kill Rate")

    for td in task_dirs:
        mutants, kill_rate = run_mutation_suite_for_task(td, repo_dir, out_dir)
        killed = sum(1 for m in mutants if m.killed)
        table.add_row(td.name, str(len(mutants)), str(killed), f"{kill_rate:.1f}%")
    console.print(table)


@app.command()
def pipeline(
    repo_dir: Path = typer.Option(Path(".cache/repos/click"), help="Local click repo clone."),
    output_dir: Path = typer.Option(Path("tasks"), help="Output directory for Harbor task packages."),
    specs_dir: Path = typer.Option(Path("specs"), help="Spec blueprints directory (for replay mode)."),
    reports_dir: Path = typer.Option(Path("reports"), help="Output directory for validation evidence."),
    runs_dir: Path = typer.Option(Path(".harbor_runs"), help="Output directory for raw run logs."),
    provider: str = typer.Option("auto", help="Provider: litellm | claude-cli (live) | blueprint (replay) | auto."),
    model: str | None = typer.Option(None, help="Optional LLM model override."),
    seed: int | None = typer.Option(None, help="Optional integer seed for live LLM generation."),
    mode: Literal["auto", "docker", "local"] = typer.Option("auto", help="Validation mode."),
    count: int = typer.Option(
        len(CLICK_VARIATION_AXES),
        min=1,
        max=len(CLICK_VARIATION_AXES),
        help="Number of tasks to generate (1..6).",
    ),
    skip_mutation: bool = typer.Option(False, help="Skip mutation testing stage."),
) -> None:
    """Run the complete end-to-end Coding Task Factory pipeline (inspect -> generate -> validate -> mutate -> report)."""
    cfg = RepoConfig()
    console.print(f"[bold magenta]=== Team Pirates Coding Task Factory ({cfg.repo_slug} @ {cfg.base_tag}) ===[/]")

    # 1. Baseline inspection
    baseline = verify_baseline(repo_dir, cfg)
    console.print(
        f"[green][1/5] Baseline verified:[/] {baseline.pytest_passed} passed, "
        f"{baseline.pytest_failed} failed in {baseline.pytest_duration_sec}s"
    )

    # 2. Automated synthesis & packaging
    prov = resolve_provider(mode=provider, model=model, specs_dir=specs_dir, seed=seed)
    console.print(f"[green][2/5] Synthesizing {count} tasks via {prov.provider_name} ({prov.model_name})...[/]")

    axes = CLICK_VARIATION_AXES[:count]
    existing_slugs: list[str] = []
    synth_results: list[SynthesisResult] = []

    for axis in axes:
        res = synthesize_task(
            axis=axis,
            repo_dir=repo_dir,
            cfg=cfg,
            baseline=baseline,
            provider=prov,
            existing_slugs=existing_slugs,
        )
        package_harbor_task(res, output_dir, cfg)
        existing_slugs.append(res.slug)
        synth_results.append(res)
        console.print(
            f"  [cyan]✓[/] {res.slug} ({res.variation_axis}): "
            f"{len(res.fail_to_pass)} F2P, {len(res.pass_to_pass)} P2P, "
            f"+{res.patch_lines_added}/-{res.patch_lines_removed} LOC"
        )

    var_audit = audit_variation(synth_results)
    console.print(
        f"[green]    Variation audit:[/] {var_audit['unique_axes']}/{count} distinct axes, "
        f"max 3-gram Jaccard={var_audit['max_instruction_3gram_jaccard']} "
        f"({'PASS' if var_audit['variation_passed'] else 'FAIL'})"
    )

    # 3. Harbor validation matrix (lint + nop + oracle)
    console.print(f"[green][3/5] Running Harbor v0.25.x validation matrix (mode={mode})...[/]")
    val_reports = []
    for res in synth_results:
        assert res.task_dir is not None
        rep = validate_task(res.task_dir, repo_dir, cfg, runs_dir, mode=mode)
        console.print(
            f"  [cyan]✓[/] {rep.slug}: lint={'PASS' if rep.harbor_lint_passed else 'FAIL'}, "
            f"nop={rep.nop_result.actual_reward if rep.nop_result else None}, "
            f"oracle={rep.oracle_result.actual_reward if rep.oracle_result else None}"
        )
        val_reports.append(rep)

    # 4. Mutation testing
    if not skip_mutation:
        console.print("[green][4/5] Running automated AST mutation testing...[/]")
        for rep in val_reports:
            mutants, kill_rate = run_mutation_suite_for_task(
                Path(rep.task_dir), repo_dir, runs_dir
            )
            rep.mutants = mutants
            rep.mutant_kill_rate = kill_rate
            killed = sum(1 for m in mutants if m.killed)
            console.print(
                f"  [cyan]✓[/] {rep.slug}: killed {killed}/{len(mutants)} mutants ({kill_rate:.1f}%)"
            )
    else:
        console.print("[yellow][4/5] Mutation testing skipped.[/]")

    # 5. Evidence report generation
    run_report = FactoryRunReport(
        team_name=cfg.team_name,
        author_name=cfg.author_name,
        repo_slug=cfg.repo_slug,
        base_tag=cfg.base_tag,
        base_commit=cfg.base_commit,
        harbor_version=getattr(harbor, "__version__", "0.25.0"),
        docker_available=is_docker_running(),
        provider=prov.provider_name,
        model=prov.model_name,
        baseline_passed_tests=baseline.pytest_passed,
        variation_audit=var_audit,
        tasks=val_reports,
    )
    summary_p, mut_p, md_p = write_validation_reports(
        run_report, synth_results, reports_dir
    )
    console.print(f"[bold green][5/5] Evidence reports written:[/]\n  - {md_p}\n  - {summary_p}\n  - {mut_p}")

    all_passed = all(t.overall_passed for t in val_reports) and bool(
        var_audit["variation_passed"]
    )
    if not skip_mutation:
        all_passed = all_passed and all(
            (t.mutant_kill_rate or 0.0) >= 80.0 for t in val_reports
        )
    if not all_passed:
        console.print("[bold red]One or more quality gates failed — inspect reports/VALIDATION_EVIDENCE.md[/]")
        raise typer.Exit(code=1)
    console.print("[bold green]ALL PIPELINE QUALITY GATES PASSED 100%![/]")


if __name__ == "__main__":
    app()
