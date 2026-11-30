"""5-Axis Task Variation Strategy & Diversity Auditor for pallets/click.

Guarantees that generated tasks are substantively distinct across subsystems,
behavioral rules, and feature interactions rather than superficial rewordings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from click_task_factory.config import FeatureBlueprint, SynthesisResult


@dataclass(frozen=True)
class VariationAxisSpec:
    axis_id: str
    label: str
    target_modules: tuple[str, ...]
    behavioral_domain: str
    interaction_requirements: tuple[str, ...]
    anti_patterns: tuple[str, ...]


# Five orthogonal architectural axes covering Click's core surface area.
CLICK_VARIATION_AXES: tuple[VariationAxisSpec, ...] = (
    VariationAxisSpec(
        axis_id="cross-parameter-validation",
        label="Cross-Parameter Constraints & ParameterSource Semantics",
        target_modules=("src/click/core.py",),
        behavioral_domain=(
            "Cross-option validation rules that inspect ParameterSource "
            "(COMMANDLINE vs ENVIRONMENT vs PROMPT vs DEFAULT/DEFAULT_MAP), "
            "raise UsageError with informative hints, and annotate help/info_dict."
        ),
        interaction_requirements=(
            "ParameterSource distinction (default vs explicit)",
            "Environment variables & auto_envvar_prefix",
            "Boolean flags, count, and multiple options",
            "Help extra annotation & backward-compatible to_info_dict",
        ),
        anti_patterns=(
            "Single-option simple string transform",
            "Bug fix to existing parser behavior",
        ),
    ),
    VariationAxisSpec(
        axis_id="custom-param-type-grammar",
        label="Composable ParamType Parsing & Range Validation",
        target_modules=("src/click/types.py", "src/click/__init__.py"),
        behavioral_domain=(
            "New reusable ParamType subclass exported from click with structured "
            "grammar parsing, numeric bounds/clamping, native Python return object, "
            "and full ParamType protocol (convert, get_metavar, to_info_dict)."
        ),
        interaction_requirements=(
            "Compound syntax parsing with error reporting via self.fail()",
            "Bounds enforcement & optional clamping",
            "Passthrough validation of pre-typed defaults",
            "Public export from click & click.types",
        ),
        anti_patterns=(
            "Trivial wrapper around str or int",
            "Re-implementing existing Choice/DateTime/IntRange",
        ),
    ),
    VariationAxisSpec(
        axis_id="command-routing-and-completion",
        label="Command Group Dispatch, Alias Resolution & Shell Completion",
        target_modules=("src/click/core.py", "src/click/shell_completion.py"),
        behavioral_domain=(
            "Enhancements to Group subcommand registration, lookup, dispatch, "
            "collision safety, chained groups, help listing, and shell completion."
        ),
        interaction_requirements=(
            "Registration-time collision detection",
            "Canonical command name preservation in Context.invoked_subcommand",
            "token_normalize_func & chain=True compatibility",
            "Help formatting and shell_complete integration",
        ),
        anti_patterns=(
            "Changing built-in command names",
            "Breaking CommandCollection or Group.list_commands ordering",
        ),
    ),
    VariationAxisSpec(
        axis_id="help-layout-and-formatting",
        label="Structured Help Formatting & Section Ordering",
        target_modules=("src/click/core.py", "src/click/formatting.py"),
        behavioral_domain=(
            "Customizable help-page organization grouping options and commands into "
            "named sections with deterministic ordering and hidden-item suppression."
        ),
        interaction_requirements=(
            "100% unchanged default layout when unconfigured",
            "Explicit section ordering + fallback declaration order",
            "Suppression of empty/all-hidden sections",
            "Works for both Command options and Group subcommands",
        ),
        anti_patterns=(
            "Breaking default 'Options:' or 'Commands:' formatting",
            "Cosmetic color-only tweak",
        ),
    ),
    VariationAxisSpec(
        axis_id="interactive-termui-lifecycle",
        label="Interactive Terminal Prompt Validation & Bounded Retries",
        target_modules=("src/click/termui.py", "src/click/exceptions.py", "src/click/__init__.py"),
        behavioral_domain=(
            "Interactive prompt and confirmation flow controls introducing bounded "
            "retry limits, pluggable post-conversion validators, and structured exceptions."
        ),
        interaction_requirements=(
            "Custom ClickException subclass with attempt metadata",
            "Hidden input masking on validator errors",
            "Interaction with confirmation_prompt and default values",
            "CliRunner deterministic testing compatibility",
        ),
        anti_patterns=(
            "Blocking on real TTY stdin without CliRunner support",
            "Infinite retry loops on exhausted input",
        ),
    ),
    VariationAxisSpec(
        axis_id="context-lifecycle-and-shell-completion",
        label="Context-Scoped Middleware, Execution Interceptors & Completion Filtering",
        target_modules=("src/click/core.py", "src/click/shell_completion.py"),
        behavioral_domain=(
            "Onion-model command middleware and completion filtering spanning Command, "
            "nested Groups, Group(chain=True), CommandCollection sources, Context.invoke/forward, "
            "call_on_close cleanup, and resilient_parsing shell completion."
        ),
        interaction_requirements=(
            "Outermost-to-innermost lineage walk with inherit_middleware=False boundary",
            "No double execution across Group.invoke, chain=True, and ctx.invoke/forward",
            "CommandCollection source-group middleware & completion_filter attribution",
            "resilient_parsing safety plus LIFO call_on_close and backward-compatible to_info_dict",
        ),
        anti_patterns=(
            "Single standalone callback decorator ignoring Groups and CommandCollection",
            "Running side-effectful middleware during shell completion",
        ),
    ),
)


def _token_shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-z0-9_]+", text.lower())
    if len(words) < n:
        return {tuple(words)} if words else set()
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def jaccard_similarity(a: str, b: str) -> float:
    sa = _token_shingles(a, n=3)
    sb = _token_shingles(b, n=3)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def audit_variation(blueprints: list[FeatureBlueprint | SynthesisResult]) -> dict[str, Any]:
    """Audit a batch of generated tasks for substantive variation across all 5 axes."""
    axes = [b.variation_axis for b in blueprints]
    unique_axes = len(set(axes))
    subsystems = [b.subsystem for b in blueprints]
    unique_subsystems = len(set(subsystems))

    pairwise_similarity: dict[str, float] = {}
    max_sim = 0.0
    for i in range(len(blueprints)):
        for j in range(i + 1, len(blueprints)):
            sim = round(
                jaccard_similarity(
                    blueprints[i].instruction_md, blueprints[j].instruction_md
                ),
                4,
            )
            key = f"{blueprints[i].slug} <-> {blueprints[j].slug}"
            pairwise_similarity[key] = sim
            max_sim = max(max_sim, sim)

    # Substantive variation passes when every task occupies a distinct axis,
    # distinct subsystem, and pairwise 3-gram instruction similarity stays low (< 0.25).
    passed = (
        len(blueprints) >= 5
        and unique_axes == len(blueprints)
        and unique_subsystems == len(blueprints)
        and max_sim < 0.25
    )

    return {
        "task_count": len(blueprints),
        "unique_axes": unique_axes,
        "unique_subsystems": unique_subsystems,
        "axes_covered": axes,
        "subsystems_covered": subsystems,
        "max_instruction_3gram_jaccard": max_sim,
        "pairwise_similarity": pairwise_similarity,
        "variation_passed": passed,
    }
