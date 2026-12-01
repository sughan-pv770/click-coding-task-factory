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
import time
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
            lines = full.read_text(encoding="utf-8", errors="replace").splitlines()
            if len(lines) <= 180:
                snippets.append(f"### {rel_path} (full file, {len(lines)} lines)\n```python\n" + "\n".join(lines) + "\n```")
            else:
                head = "\n".join(lines[:60])
                tail = "\n".join(lines[-100:])
                snippets.append(
                    f"### {rel_path} (lines 1-60 & last 100 lines of {len(lines)})\n```python\n"
                    f"{head}\n\n# ... ({len(lines) - 160} lines omitted) ...\n\n{tail}\n```"
                )

    inventory_summary = json.dumps(baseline.module_inventory, indent=2)[:2000]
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
        f"- Already generated slugs (you MUST invent a completely different feature & slug): {existing_slugs}\n\n"
        "## Strict Requirements\n"
        "1. Must be a NEW feature or behavior extension absent from core `pallets/click` — NEVER a bug fix.\n"
        "2. Must NOT already exist upstream at the base commit (`novelty_symbols` must list the exact new class/function/constant names).\n"
        "3. Must preserve 100% of existing upstream Click tests (including `test_info_dict.py` and `test_imports.py` — do NOT add heavy top-level stdlib imports at module import time in `src/click/types.py` if not already imported, or keep imports lightweight like `re`/`math`!).\n"
        "4. `edits`: Each edit has `{\"path\", \"action\", \"target\", \"replacement\"}`. `action` MUST be `\"replace\"`, `\"append\"`, or `\"create\"`. For `\"replace\"`, `target` MUST match an EXACT verbatim substring appearing ONCE in the shown snippet. For adding a new class/constant at the end of a module (like `src/click/types.py`), `\"action\": \"append\"` (with `\"target\": null`) is clean and reliable.\n"
        "5. `instruction_md` must be crystal-clear, black-box, self-contained, pin down every exact class/parameter/exception name and edge case tested, and MUST NOT leak solution code or test code.\n"
        "6. `test_file_name` MUST match `test_feature_<snake_case>.py`.\n"
        "7. `test_code` must be a comprehensive pytest module (10–16 tests) where EVERY test FAILS on unmodified base_commit and PASSES with the edits. Do NOT import newly added top-level symbols at module import time in `test_code`; access them inside test functions (e.g. `click.MyNewType`) so every test is individually collected and fails cleanly on nop.\n\n"
        f"## Repository AST Inventory (excerpt)\n```json\n{inventory_summary}\n```\n\n"
        + "\n\n".join(snippets)
        + "\n\nReturn ONLY a single valid JSON object matching the FeatureBlueprint schema with keys:\n"
        '{"slug", "title", "variation_axis", "subsystem", "difficulty" ("easy"|"medium"|"hard"), "summary", "tags", '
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
        f"## Diagnostics (read EVERY line of this error carefully)\n```\n{diagnostics[-5000:]}\n```\n\n"
        f"## Current Blueprint JSON\n```json\n{blueprint.model_dump_json(indent=2)}\n```\n\n"
        "Fix the root cause in `edits`, `test_code`, or `instruction_md` so that:\n"
        "- Zero ImportError / SyntaxError / AttributeError in any Click module (in `src/click/__init__.py`, ONLY export your new symbols from `.types` / `.core` / `.exceptions` — do NOT import internal helpers like `convert_type` from `.core`).\n"
        "- All `fail_to_pass` tests FAIL on unmodified base_commit (`nop`).\n"
        "- All `fail_to_pass` tests PASS when `edits` are applied (`oracle`).\n"
        "- ZERO upstream Click regression tests fail.\n"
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
        self.api_calls: int = 0
        self.prompt_tokens: int = 0
        self.completion_tokens: int = 0
        self.total_tokens: int = 0

    def _complete_json(self, prompt: str) -> dict[str, Any]:
        import litellm

        litellm.suppress_debug_info = True
        kwargs: dict[str, Any] = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an automated benchmark task factory. Output ONLY valid JSON "
                        "matching the requested schema with no surrounding commentary."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2 if self.seed is None else 0.4,
            "max_tokens": 16384,
        }
        if self.seed is not None:
            kwargs["seed"] = self.seed

        last_err: Exception | None = None
        resp = None
        for retry in range(4):
            try:
                resp = litellm.completion(**kwargs)
                break
            except Exception as exc:
                last_err = exc
                if "RateLimit" in type(exc).__name__ or "429" in str(exc):
                    time.sleep(15 * (retry + 1))
                    continue
                raise
        if resp is None:
            assert last_err is not None
            raise last_err

        self.api_calls += 1
        usage = getattr(resp, "usage", None)
        if usage is not None:
            self.prompt_tokens += int(getattr(usage, "prompt_tokens", 0) or 0)
            self.completion_tokens += int(getattr(usage, "completion_tokens", 0) or 0)
            self.total_tokens += int(getattr(usage, "total_tokens", 0) or 0)

        content = resp.choices[0].message.content or ""
        return _extract_json_block(content)

    def _normalize_blueprint_dict(self, data: dict[str, Any], axis_id: str | None = None) -> dict[str, Any]:
        if axis_id:
            data.setdefault("variation_axis", axis_id)
        diff_map = {"intermediate": "medium", "moderate": "medium", "simple": "easy", "complex": "hard", "advanced": "hard"}
        raw_diff = str(data.get("difficulty", "medium")).strip().lower()
        data["difficulty"] = diff_map.get(raw_diff, raw_diff if raw_diff in ("easy", "medium", "hard") else "medium")
        return data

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
        data = self._normalize_blueprint_dict(self._complete_json(prompt), axis.axis_id)
        return FeatureBlueprint.model_validate(data)

    def repair_blueprint(
        self,
        blueprint: FeatureBlueprint,
        failure_phase: str,
        diagnostics: str,
    ) -> FeatureBlueprint:
        prompt = _build_repair_prompt(blueprint, failure_phase, diagnostics)
        data = self._normalize_blueprint_dict(self._complete_json(prompt), blueprint.variation_axis)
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
            "GITHUB_API_KEY",
            "GROQ_API_KEY",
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
