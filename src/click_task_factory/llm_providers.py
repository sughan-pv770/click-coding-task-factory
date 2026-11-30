"""Pluggable LLM & Blueprint Synthesis Providers for the Coding Task Factory.

Supports:
1. LiteLLMProvider  — Anthropic, OpenAI, Gemini, OpenRouter via standard env vars
2. ClaudeCLIProvider — Non-interactive `claude -p` using Claude Code CLI subscription
3. BlueprintProvider — Deterministic offline synthesis from structured spec files
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from click_task_factory.config import BaselineReport, FeatureBlueprint
from click_task_factory.variation import VariationAxisSpec


def _extract_json_block(text: str) -> dict[str, Any]:
    """Extract a JSON object from raw LLM output (handles fenced ```json blocks)."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


def _build_generation_prompt(
    axis: VariationAxisSpec,
    baseline: BaselineReport,
    existing_slugs: list[str],
    repo_dir: Path,
    seed: int | None = None,
) -> str:
    """Build a codebase-grounded prompt for synthesizing a novel feature blueprint."""
    snippets: list[str] = []
    for rel_path in axis.target_modules:
        full = repo_dir / rel_path
        if full.is_file():
            content = full.read_text(encoding="utf-8", errors="replace")
            snippets.append(f"### {rel_path} (first 200 lines)\n```python\n" + "\n".join(content.splitlines()[:200]) + "\n```")

    inventory_summary = json.dumps(baseline.module_inventory, indent=2)[:4000]
    seed_line = (
        f"- Generation seed: `{seed}` (propose a fresh, distinct feature concept for this seed; "
        "do NOT repeat previously generated slugs or third-party cliché rewrites)\n"
        if seed is not None
        else ""
    )
    return (
        "You are an expert Python library architect designing a realistic feature-development "
        f"evaluation task for `{baseline.repo_slug}` at commit `{baseline.base_commit}` (tag `{baseline.base_tag}`).\n\n"
        f"## Variation Axis\n"
        f"- Axis ID: `{axis.axis_id}`\n"
        f"- Focus: {axis.label}\n"
        f"- Target modules: {', '.join(axis.target_modules)}\n"
        f"- Behavioral domain: {axis.behavioral_domain}\n"
        f"- Required interactions: {', '.join(axis.interaction_requirements)}\n"
        f"- Avoid: {', '.join(axis.anti_patterns)}\n"
        f"{seed_line}"
        f"- Already generated slugs (must be completely different): {existing_slugs}\n\n"
        "## Strict Requirements\n"
        "1. Must be a NEW feature or behavior extension absent from core `pallets/click` — NEVER a bug fix.\n"
        "2. Must NOT already exist upstream at the base commit.\n"
        "3. Must preserve 100% of existing upstream Click tests (including test_info_dict.py!).\n"
        "4. `instruction_md` must be crystal-clear, black-box, self-contained, pin down every exact class/parameter/exception name and edge case tested, and MUST NOT leak solution code or test code.\n"
        "5. `test_code` must be a comprehensive pytest module (12–20 tests) where every test FAILS on unmodified base_commit and PASSES with the edits.\n"
        "6. Do NOT import newly added top-level symbols at module import time in `test_code`; access them inside test functions so every test is individually collected and fails on nop.\n\n"
        f"## Repository AST Inventory\n```json\n{inventory_summary}\n```\n\n"
        + "\n\n".join(snippets)
        + "\n\nReturn ONLY a single valid JSON object matching the FeatureBlueprint schema with keys:\n"
        '{"slug", "title", "variation_axis", "subsystem", "difficulty", "summary", "tags", '
        '"target_files", "novelty_symbols", "instruction_md", "edits": [{"path", "action", "target", "replacement"}], '
        '"test_file_name", "test_code", "regression_focus_files"}'
    )


def _build_repair_prompt(
    blueprint: FeatureBlueprint,
    failure_phase: str,
    diagnostics: str,
) -> str:
    return (
        f"The synthesized feature task `{blueprint.slug}` failed automated verification during `{failure_phase}`.\n\n"
        f"## Diagnostics\n```\n{diagnostics[-5000:]}\n```\n\n"
        f"## Current Blueprint JSON\n```json\n{blueprint.model_dump_json(indent=2)}\n```\n\n"
        "Fix the `edits`, `test_code`, or `instruction_md` so that:\n"
        "- All `fail_to_pass` tests FAIL on unmodified base_commit.\n"
        "- All `fail_to_pass` tests PASS when `edits` are applied.\n"
        "- ZERO upstream regression tests fail.\n"
        "Return ONLY the corrected complete FeatureBlueprint JSON object."
    )


class TaskSynthesisProvider(ABC):
    """Interface for feature blueprint generation and closed-loop repair."""

    provider_name: str
    model_name: str
    supports_repair: bool = True

    @abstractmethod
    def synthesize_for_axis(
        self,
        axis: VariationAxisSpec,
        baseline: BaselineReport,
        existing_slugs: list[str],
        repo_dir: Path,
    ) -> FeatureBlueprint:
        """Produce a FeatureBlueprint for the given variation axis."""

    def repair_blueprint(
        self,
        blueprint: FeatureBlueprint,
        failure_phase: str,
        diagnostics: str,
    ) -> FeatureBlueprint:
        """Attempt automated self-repair given pytest or patch diagnostics."""
        raise NotImplementedError("Provider does not support interactive repair.")


class LiteLLMProvider(TaskSynthesisProvider):
    """Live LLM provider backed by LiteLLM (Anthropic, OpenAI, Gemini, OpenRouter)."""

    provider_name = "litellm"
    supports_repair = True

    def __init__(self, model: str | None = None, seed: int | None = None) -> None:
        self.model_name = model or os.environ.get(
            "TASK_FACTORY_MODEL", "anthropic/claude-sonnet-4-6"
        )
        self.seed = seed

    def _complete_json(self, prompt: str) -> dict[str, Any]:
        import litellm

        kwargs: dict[str, Any] = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an automated benchmark task factory. Output ONLY valid JSON "
                        "matching the requested schema."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2 if self.seed is None else 0.4,
            "max_tokens": 8192,
        }
        if self.seed is not None:
            kwargs["seed"] = self.seed
        resp = litellm.completion(**kwargs)
        content = resp.choices[0].message.content or ""
        return _extract_json_block(content)

    def synthesize_for_axis(
        self,
        axis: VariationAxisSpec,
        baseline: BaselineReport,
        existing_slugs: list[str],
        repo_dir: Path,
    ) -> FeatureBlueprint:
        prompt = _build_generation_prompt(
            axis, baseline, existing_slugs, repo_dir, seed=self.seed
        )
        data = self._complete_json(prompt)
        data.setdefault("variation_axis", axis.axis_id)
        return FeatureBlueprint.model_validate(data)

    def repair_blueprint(
        self,
        blueprint: FeatureBlueprint,
        failure_phase: str,
        diagnostics: str,
    ) -> FeatureBlueprint:
        prompt = _build_repair_prompt(blueprint, failure_phase, diagnostics)
        data = self._complete_json(prompt)
        return FeatureBlueprint.model_validate(data)


class ClaudeCLIProvider(TaskSynthesisProvider):
    """Live provider delegating to organizer-provided Claude Code CLI (`claude -p`)."""

    provider_name = "claude-cli"
    supports_repair = True

    def __init__(self, model: str | None = None, seed: int | None = None) -> None:
        self.model_name = model or "claude-code-cli"
        self.seed = seed

    def _run_claude(self, prompt: str) -> dict[str, Any]:
        cmd = ["claude", "-p", prompt, "--output-format", "text"]
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Claude CLI failed (rc={proc.returncode}): {proc.stderr or proc.stdout}"
            )
        return _extract_json_block(proc.stdout)

    def synthesize_for_axis(
        self,
        axis: VariationAxisSpec,
        baseline: BaselineReport,
        existing_slugs: list[str],
        repo_dir: Path,
    ) -> FeatureBlueprint:
        prompt = _build_generation_prompt(
            axis, baseline, existing_slugs, repo_dir, seed=self.seed
        )
        data = self._run_claude(prompt)
        data.setdefault("variation_axis", axis.axis_id)
        return FeatureBlueprint.model_validate(data)

    def repair_blueprint(
        self,
        blueprint: FeatureBlueprint,
        failure_phase: str,
        diagnostics: str,
    ) -> FeatureBlueprint:
        prompt = _build_repair_prompt(blueprint, failure_phase, diagnostics)
        data = self._run_claude(prompt)
        return FeatureBlueprint.model_validate(data)


class BlueprintProvider(TaskSynthesisProvider):
    """Deterministic spec-driven provider for reproducible offline execution & CI."""

    provider_name = "blueprint"
    supports_repair = False

    def __init__(self, specs_dir: Path) -> None:
        self.specs_dir = specs_dir.resolve()
        self.model_name = "spec-blueprint-v1 (agent-authored)"
        self._catalog: dict[str, FeatureBlueprint] = {}
        for spec_file in sorted(self.specs_dir.glob("*.json")):
            bp = FeatureBlueprint.model_validate_json(
                spec_file.read_text(encoding="utf-8")
            )
            self._catalog[bp.variation_axis] = bp

    def synthesize_for_axis(
        self,
        axis: VariationAxisSpec,
        baseline: BaselineReport,
        existing_slugs: list[str],
        repo_dir: Path,
    ) -> FeatureBlueprint:
        if axis.axis_id not in self._catalog:
            raise KeyError(
                f"No blueprint spec found for variation axis '{axis.axis_id}' in {self.specs_dir}"
            )
        return self._catalog[axis.axis_id]


def has_llm_api_key() -> bool:
    return any(
        bool(os.environ.get(k))
        for k in (
            "ANTHROPIC_API_KEY",
            "OPENAI_API_KEY",
            "GEMINI_API_KEY",
            "OPENROUTER_API_KEY",
        )
    )


def resolve_provider(
    mode: str = "auto",
    model: str | None = None,
    specs_dir: Path | None = None,
    seed: int | None = None,
) -> TaskSynthesisProvider:
    """Resolve the active synthesis provider cleanly based on CLI flag and environment."""
    resolved_mode = (mode or os.environ.get("TASK_FACTORY_PROVIDER", "auto")).lower()
    specs_path = specs_dir or Path("specs")

    if resolved_mode == "litellm":
        return LiteLLMProvider(model=model, seed=seed)
    if resolved_mode == "claude-cli":
        if shutil.which("claude") is None:
            raise RuntimeError("`claude` CLI not found on PATH.")
        return ClaudeCLIProvider(model=model, seed=seed)
    if resolved_mode in ("blueprint", "replay"):
        return BlueprintProvider(specs_dir=specs_path)

    # Auto mode: prefer live API key if configured; otherwise deterministic blueprint replay
    if has_llm_api_key():
        return LiteLLMProvider(model=model, seed=seed)
    if specs_path.is_dir() and any(specs_path.glob("*.json")):
        return BlueprintProvider(specs_dir=specs_path)
    raise RuntimeError(
        "No LLM API key found in environment and no specs/*.json directory available. "
        "Set ANTHROPIC_API_KEY / OPENAI_API_KEY / GEMINI_API_KEY, log into `claude`, "
        "or pass `--provider blueprint --specs-dir specs` for deterministic replay."
    )
