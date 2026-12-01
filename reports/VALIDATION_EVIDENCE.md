# Validation Evidence — Track 1: Coding Task Factory (`pallets/click`)

- **Team:** Team Pirates (Team Leader: Sughan PV)
- **Target Repository:** `pallets/click` @ tag `8.5.1`
- **Pinned Base Commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Harbor CLI Version:** `0.25.0` (see verbatim `reports/pip_freeze.txt`)
- **Synthesis Mode of This Run:** `blueprint` (live LLM mode via `--provider litellm --seed <N>` or `--provider claude-cli`)
- **Regression Gate Scope:** Full Click upstream suite (**`2350`** passing tests) **AND** **`160`** declared cross-platform `pass_to_pass.json` assertions per task — any single failure in either forces `reward = 0.0`
- **Validation Execution Mode:** `harbor-docker` (`docker_available=True`)
- **Generated At (UTC):** `2026-11-30T12:35:32.460016+00:00`

## Executive Summary

| Quality Gate | Result | Details |
|---|---|---|
| Harbor Static Linter (`harbor lint --select ALL`) | **6/6 PASS** | Zero findings across all 17 Harbor v0.25 rules (`separate` verifier, non-root `agent`, SHA-256 pinned image, pinned deps) |
| Baseline (`nop`) Check (Expected Reward = `0.0`) | **6/6 PASS** | 0/101 `fail_to_pass` tests pass on baseline; 0 failures across `2350` upstream tests (`harbor-docker`) |
| Oracle (`oracle`) Check (Expected Reward = `1.0`) | **6/6 PASS** | 101/101 `fail_to_pass` tests pass + 0 failures across `2350` upstream tests (`harbor-docker`) |
| 6-Operator AST Mutation Testing (`>= 80%` gate) | **65/66 KILLED (98.5%)** | 1 surviving mutant(s) reported transparently below; 6/6 regression mutants forced `reward = 0.0` |
| 6-Axis Variation Diversity Audit | **PASS** | 6/6 distinct axes, max pairwise 3-gram Jaccard = `0.0389` |
| Closed-Loop Self-Repair Verification | **2/2 PASS** | `tests/test_synthesizer_self_repair.py` proves `synthesize_task()` catches both broken implementations and vacuous `nop` tests in isolated worktrees and repairs from real pytest tracebacks |
| Blind 2-Model `pass@k` Eval (36 runs, `k=3`) | **`gemini-3.5-flash-lite`: pass@1 38.9% / pass@3 66.7% vs. `gemini-4-hydrogen-tiered-xhigh`: pass@1 100.0% / pass@3 100.0%** | Local worktree `src/` diffs graded by `tests/grade.py`; reproducible via `python scripts/reproduce_blind_agent_eval.py` |

> **Note on Regression Counts (`2,350` vs. `160`):** Click `8.5.1` has **`2,350`** passing upstream tests (plus 108 OS-conditional skips). Because 108 tests are platform-specific, `tests/pass_to_pass.json` declares **`160`** AST-verified cross-platform tests per task so the manifest passes identically on Linux Docker and Windows hosts. At verification time, `tests/grade.py` executes **both** the `160` declared assertions **and** Click's entire `2,350`-test upstream suite (`HARBOR_REGRESSION_SCOPE=full`); a single failure in either immediately forces `reward = 0.0`.

## Per-Task Validation Matrix

| # | Task Slug | Variation Axis | `harbor lint` (ALL) | `nop` Reward | `oracle` Reward | F2P Tests | Regression Guard (Declared P2P / Full Suite) | 6-Op Mutant Kill Rate |
|---|---|---|---|---|---|---|---|---|
| 1 | `click-option-mutually-exclusive-groups` | `cross-parameter-validation` | PASS (0 findings) | `0.0` (0/15 F2P, 0 reg fail) | `1.0` (15/15 F2P, 0 reg fail) | 15 | `160` P2P / `2350` full | **100.0%** (11/11) |
| 2 | `click-duration-param-type` | `custom-param-type-grammar` | PASS (0 findings) | `0.0` (0/33 F2P, 0 reg fail) | `1.0` (33/33 F2P, 0 reg fail) | 33 | `160` P2P / `2350` full | **100.0%** (11/11) |
| 3 | `click-group-command-aliases` | `command-routing-and-completion` | PASS (0 findings) | `0.0` (0/14 F2P, 0 reg fail) | `1.0` (14/14 F2P, 0 reg fail) | 14 | `160` P2P / `2350` full | **100.0%** (11/11) |
| 4 | `click-grouped-help-sections` | `help-layout-and-formatting` | PASS (0 findings) | `0.0` (0/12 F2P, 0 reg fail) | `1.0` (12/12 F2P, 0 reg fail) | 12 | `160` P2P / `2350` full | **100.0%** (11/11) |
| 5 | `click-prompt-retry-and-validator` | `interactive-termui-lifecycle` | PASS (0 findings) | `0.0` (0/12 F2P, 0 reg fail) | `1.0` (12/12 F2P, 0 reg fail) | 12 | `160` P2P / `2350` full | **100.0%** (11/11) |
| 6 | `click-context-middleware-and-completion` | `context-lifecycle-and-shell-completion` | PASS (0 findings) | `0.0` (0/15 F2P, 0 reg fail) | `1.0` (15/15 F2P, 0 reg fail) | 15 | `160` P2P / `2350` full | **90.9%** (10/11) |

## Blind 2-Model `pass@1` & `pass@3` Evaluation (36 Trajectories, `k=3`)

To verify both hidden-test fairness and statistical capability separation (beyond single-run anecdotes), we ran **3 independent strict blind trajectories per task (`k=3`)** across all 6 tasks for two distinct model tiers (`gemini-3.5-flash-lite` vs. `gemini-4-hydrogen-tiered-xhigh`, `36` total runs). Each run executed in an isolated local `git worktree` at `pallets/click@8.5.1` containing **only** `TASK_INSTRUCTION.md` (zero access to `tasks/`, `specs/`, `solution/`, or hidden tests). Only `git diff -- src/` was extracted and graded by `tasks/<slug>/tests/grade.py` (mirroring the `artifacts = ["/app/src"]` contract configured in `task.toml`). All 36 `src/` patches are archived in `reports/agent_evals/` and reproducible via `python scripts/reproduce_blind_agent_eval.py`.

| # | Task Slug | Diff | `nop` | `gemini-3.5-flash-lite` (`c/3`, `pass@1` / `pass@3`) | `gemini-4-hydrogen-tiered-xhigh` (`c/3`, `pass@1` / `pass@3`) |
|---|---|---|---|---|---|
| 1 | `click-option-mutually-exclusive-groups` | medium | `0.0` | **1/3** (`33.3%` / `100.0%`, avg 53.0 steps) | **3/3** (`100.0%` / `100.0%`, avg 37.7 steps) |
| 2 | `click-duration-param-type` | medium | `0.0` | **2/3** (`66.7%` / `100.0%`, avg 52.0 steps) | **3/3** (`100.0%` / `100.0%`, avg 36.7 steps) |
| 3 | `click-group-command-aliases` | medium | `0.0` | **0/3** (`0.0%` / `0.0%`, avg 34.3 steps) | **3/3** (`100.0%` / `100.0%`, avg 56.7 steps) |
| 4 | `click-grouped-help-sections` | medium | `0.0` | **1/3** (`33.3%` / `100.0%`, avg 43.7 steps) | **3/3** (`100.0%` / `100.0%`, avg 38.0 steps) |
| 5 | `click-prompt-retry-and-validator` | medium | `0.0` | **3/3** (`100.0%` / `100.0%`, avg 29.3 steps) | **3/3** (`100.0%` / `100.0%`, avg 37.3 steps) |
| 6 | `click-context-middleware-and-completion` | hard | `0.0` | **0/3** (`0.0%` / `0.0%`, avg 18.7 steps) | **3/3** (`100.0%` / `100.0%`, avg 39.7 steps) |

- **Overall Unbiased `pass@k` Separation (Gemini Tiers):** `nop` **0.0%** → `gemini-3.5-flash-lite` **`pass@1 = 38.9%` (7/18), `pass@3 = 66.7%`** → `gemini-4-hydrogen-tiered-xhigh` **`pass@1 = 100.0%` (18/18), `pass@3 = 100.0%`**.
- **Empty-Patch vs. Substantive Code Failure Breakdown (`gemini-3.5-flash-lite`):** Of 11 failures, **9 were 0-byte empty patches** (50% of its 18 runs — harness/tool-use dropout rather than proof of task difficulty) and **2 were substantive code/regression failures** (both on `click-group-command-aliases`: Try 1 broke `tests/test_shell_completion.py::test_chained`; Try 2 crashed `Group.__init__` with `AttributeError`). Solve rate on **non-empty attempted patches only** was **7/9 (77.8%)**.
- **Frontier Ceiling Note:** All 6 tasks are scoped as self-contained single-PR features (63–197 LOC) with unambiguous instruction.md contracts. Frontier (gemini-4-hydrogen-tiered-xhigh) passes 18/18 (100% ceiling across all 6 tasks, including Task 6, so upper-end hardness is not yet demonstrated). Lightweight (gemini-3.5-flash-lite) submitted 9/18 (50%) 0-byte empty patches (harness/tool-use failure) and solved 7/9 (77.8%) of its non-empty attempts, with 2 substantive code/regression failures on click-group-command-aliases.

### Cross-Vendor Non-Gemini Blind Evaluation (`groq/openai/gpt-oss-20b`, Standalone Harness)

To eliminate single-vendor and single-harness bias, we evaluated **`groq/openai/gpt-oss-20b`** (OpenAI open-weights (hosted on Groq; non-Gemini)) in an **independent pure-Python LiteLLM SEARCH/REPLACE harness** (`scripts/run_litellm_blind_eval.py`, zero Antigravity IDE tooling) across all 6 tasks (`seed=42`, `78,937` total tokens). Every `src/` patch is archived in `reports/agent_evals/` and reproduced by `python scripts/reproduce_blind_agent_eval.py`.

| Task Slug | Patch Size | Reward | F2P | Reg Fail | Calls / Repairs | Observed Outcome |
|---|---|---|---|---|---|---|
| `click-context-middleware-and-completion` | `5,477B` | `0.0` | `0/15` | `160` | `4` / `2` | SyntaxError |
| `click-duration-param-type` | `6,595B` | `0.0` | `0/33` | `0` | `2` / `0` | Incomplete/export/logic fail |
| `click-group-command-aliases` | `1,639B` | `0.0` | `0/14` | `0` | `4` / `2` | Incomplete/export/logic fail |
| `click-grouped-help-sections` | `2,149B` | `0.0` | `0/12` | `160` | `4` / `2` | SyntaxError |
| `click-option-mutually-exclusive-groups` | `3,980B` | `0.0` | `0/15` | `0` | `3` / `1` | Incomplete/export/logic fail |
| `click-prompt-retry-and-validator` | `421B` | `0.0` | `0/12` | `0` | `3` / `1` | Incomplete/export/logic fail |

- **Result:** **`0/6 (0.0%)`** solved despite **`6/6` real non-empty Python patches** (`421B–6,595B`) — confirming the tasks are non-trivial for smaller non-Gemini open-weights models even when they emit compiling patches.

## Executed Live LLM Task Generation Proof (`--provider litellm --seed 42`)

To prove the factory generates genuinely novel tasks live (not only blueprint replay), we ran `python scripts/run_live_generation_proof.py --provider litellm --model groq/openai/gpt-oss-120b --seed 42 --axis-index 1` with all 6 packaged task slugs excluded:

- **Invented Brand-New Task:** `click-numeric-spec-param-type` — *Composable Numeric Specification ParamType with Grammar Parsing and Bounds Utilities* (`+150/-0` LOC across `src/click/__init__.py, src/click/types.py`, `14` F2P tests, core-Click AST novelty verified: `{'NumericSpec': True, 'NumericSpecParamType': True, 'NUMSPEC': True}`).
- **Measured Telemetry:** `2` live API calls, `7,856` prompt + `9,388` completion = **`17,244` total tokens**, `196.77s` synthesis (`$0` on Groq free tier).
- **Live Closed-Loop Self-Repair Triggered:** Attempt 1 broke `tests/test_imports.py::test_light_imports` (heavy top-level import); `repair_blueprint()` automatically fixed it on Attempt 2 → `14/14` F2P pass + `2,350` upstream Click tests pass (`0` failures).
- **Packaging & Quality Gate Enforcement:** `harbor lint --select ALL` = **`0/17` findings (PASS)**, `nop = 0.0`, `oracle = 1.0`. The 6-operator AST mutator scored **`8/11 (72.7%)`** and automatically flagged `overall_passed = False` (below the `>= 80%` quality threshold), proving the mutation gate rejects weak auto-generated test suites rather than rubber-stamping them. Full artifacts archived in `reports/live_llm_proof/`.

## Automated 6-Operator AST Mutation Testing Matrix

Each task was evaluated against up to 10 automatically synthesized AST mutants across 5 feature operators (`compare-op-flip`, `validation-removal`, `condition-flip`, `boolean-const-flip`, `return-perturbation`) restricted to patch-added lines, plus 1 baseline `regression-injection` mutant in untouched `click.utils.format_filename()`. Overall kill rate: **65/66 (98.5%)**.

| Task | Mutant ID | Operator | Location | Description | Reward | Killed? |
|---|---|---|---|---|---|---|
| `click-option-mutually-exclusive-groups` | `M1-compare-op-flip` | `compare-op-flip` | `src/click/core.py:1426` | Flipped comparison `param.exclusive_group is None` (Is->IsNot) at src/click/core.py:1426 | `0.0` | YES |
| `click-option-mutually-exclusive-groups` | `M2-validation-removal` | `validation-removal` | `src/click/core.py:1084` | Removed `raise` validation guard at src/click/core.py:1084 | `0.933333` | YES |
| `click-option-mutually-exclusive-groups` | `M3-condition-flip` | `condition-flip` | `src/click/core.py:1083` | Inverted branch condition `if not isinstance(group_name, str) or not group` at src/click/core.py:1083 | `0.666667` | YES |
| `click-option-mutually-exclusive-groups` | `M4-return-perturbation` | `return-perturbation` | `src/click/core.py:1102` | Replaced `return info` with `return None` at src/click/core.py:1102 | `0.0` | YES |
| `click-option-mutually-exclusive-groups` | `M5-compare-op-flip` | `compare-op-flip` | `src/click/core.py:1430` | Flipped comparison `param.name is None` (Is->IsNot) at src/click/core.py:1430 | `0.4` | YES |
| `click-option-mutually-exclusive-groups` | `M6-validation-removal` | `validation-removal` | `src/click/core.py:1439` | Removed `raise` validation guard at src/click/core.py:1439 | `0.533333` | YES |
| `click-option-mutually-exclusive-groups` | `M7-condition-flip` | `condition-flip` | `src/click/core.py:1100` | Inverted branch condition `if self.require_exclusive_groups` at src/click/core.py:1100 | `0.0` | YES |
| `click-option-mutually-exclusive-groups` | `M8-compare-op-flip` | `compare-op-flip` | `src/click/core.py:1433` | Flipped comparison `source in explicit_sources` (In->NotIn) at src/click/core.py:1433 | `0.6` | YES |
| `click-option-mutually-exclusive-groups` | `M9-validation-removal` | `validation-removal` | `src/click/core.py:1460` | Removed `raise` validation guard at src/click/core.py:1460 | `0.866667` | YES |
| `click-option-mutually-exclusive-groups` | `M10-condition-flip` | `condition-flip` | `src/click/core.py:1400` | Inverted branch condition `if not ctx.resilient_parsing` at src/click/core.py:1400 | `0.466667` | YES |
| `click-option-mutually-exclusive-groups` | `M11-regression-injection` | `regression-injection` | `src/click/utils.py:430` | Injected baseline regression into untouched click.utils.format_filename() | `0.0` | YES |
| `click-duration-param-type` | `M1-compare-op-flip` | `compare-op-flip` | `src/click/types.py:1470` | Flipped comparison `default_unit is not None` (IsNot->Is) at src/click/types.py:1470 | `0.0` | YES |
| `click-duration-param-type` | `M2-validation-removal` | `validation-removal` | `src/click/types.py:1473` | Removed `raise` validation guard at src/click/types.py:1473 | `0.969697` | YES |
| `click-duration-param-type` | `M3-condition-flip` | `condition-flip` | `src/click/types.py:1470` | Inverted branch condition `if default_unit is not None` at src/click/types.py:1470 | `0.0` | YES |
| `click-duration-param-type` | `M4-boolean-const-flip` | `boolean-const-flip` | `src/click/types.py:1466` | Flipped boolean literal `False` -> `True` at src/click/types.py:1466 | `0.909091` | YES |
| `click-duration-param-type` | `M5-return-perturbation` | `return-perturbation` | `src/click/types.py:1496` | Replaced `return bound` with `return None` at src/click/types.py:1496 | `0.969697` | YES |
| `click-duration-param-type` | `M6-compare-op-flip` | `compare-op-flip` | `src/click/types.py:1472` | Flipped comparison `norm_unit not in _DURATION_UNIT_SECONDS` (NotIn->In) at src/click/types.py:1472 | `0.909091` | YES |
| `click-duration-param-type` | `M7-validation-removal` | `validation-removal` | `src/click/types.py:1486` | Removed `raise` validation guard at src/click/types.py:1486 | `0.969697` | YES |
| `click-duration-param-type` | `M8-condition-flip` | `condition-flip` | `src/click/types.py:1472` | Inverted branch condition `if norm_unit not in _DURATION_UNIT_SECONDS` at src/click/types.py:1472 | `0.909091` | YES |
| `click-duration-param-type` | `M9-boolean-const-flip` | `boolean-const-flip` | `src/click/types.py:1467` | Flipped boolean literal `False` -> `True` at src/click/types.py:1467 | `0.939394` | YES |
| `click-duration-param-type` | `M10-return-perturbation` | `return-perturbation` | `src/click/types.py:1501` | Replaced `return parsed` with `return None` at src/click/types.py:1501 | `0.818182` | YES |
| `click-duration-param-type` | `M11-regression-injection` | `regression-injection` | `src/click/utils.py:430` | Injected baseline regression into untouched click.utils.format_filename() | `0.0` | YES |
| `click-group-command-aliases` | `M1-compare-op-flip` | `compare-op-flip` | `src/click/core.py:85` | Flipped comparison `alias not in yielded` (NotIn->In) at src/click/core.py:85 | `0.928571` | YES |
| `click-group-command-aliases` | `M2-validation-removal` | `validation-removal` | `src/click/core.py:1094` | Removed `raise` validation guard at src/click/core.py:1094 | `0.928571` | YES |
| `click-group-command-aliases` | `M3-condition-flip` | `condition-flip` | `src/click/core.py:83` | Inverted branch condition `if incomplete and hasattr(multi, '_alias_map')` at src/click/core.py:83 | `0.928571` | YES |
| `click-group-command-aliases` | `M4-return-perturbation` | `return-perturbation` | `src/click/core.py:1111` | Replaced `return info` with `return None` at src/click/core.py:1111 | `0.0` | YES |
| `click-group-command-aliases` | `M5-compare-op-flip` | `compare-op-flip` | `src/click/core.py:87` | Flipped comparison `command is not None` (IsNot->Is) at src/click/core.py:87 | `0.928571` | YES |
| `click-group-command-aliases` | `M6-validation-removal` | `validation-removal` | `src/click/core.py:1842` | Removed `raise` validation guard at src/click/core.py:1842 | `0.928571` | YES |
| `click-group-command-aliases` | `M7-condition-flip` | `condition-flip` | `src/click/core.py:85` | Inverted branch condition `if alias not in yielded and alias.startswith(in` at src/click/core.py:85 | `0.928571` | YES |
| `click-group-command-aliases` | `M8-return-perturbation` | `return-perturbation` | `src/click/core.py:2045` | Replaced `return cmd` with `return None` at src/click/core.py:2045 | `0.0` | YES |
| `click-group-command-aliases` | `M9-compare-op-flip` | `compare-op-flip` | `src/click/core.py:1095` | Flipped comparison `alias not in deduped_aliases` (NotIn->In) at src/click/core.py:1095 | `0.071429` | YES |
| `click-group-command-aliases` | `M10-validation-removal` | `validation-removal` | `src/click/core.py:1848` | Removed `raise` validation guard at src/click/core.py:1848 | `0.928571` | YES |
| `click-group-command-aliases` | `M11-regression-injection` | `regression-injection` | `src/click/utils.py:430` | Injected baseline regression into untouched click.utils.format_filename() | `0.0` | YES |
| `click-grouped-help-sections` | `M1-compare-op-flip` | `compare-op-flip` | `src/click/core.py:1083` | Flipped comparison `help_section is not None` (IsNot->Is) at src/click/core.py:1083 | `0.0` | YES |
| `click-grouped-help-sections` | `M2-validation-removal` | `validation-removal` | `src/click/core.py:1085` | Removed `raise` validation guard at src/click/core.py:1085 | `0.916667` | YES |
| `click-grouped-help-sections` | `M3-condition-flip` | `condition-flip` | `src/click/core.py:1083` | Inverted branch condition `if help_section is not None` at src/click/core.py:1083 | `0.0` | YES |
| `click-grouped-help-sections` | `M4-return-perturbation` | `return-perturbation` | `src/click/core.py:1111` | Replaced `return ordered` with `return None` at src/click/core.py:1111 | `0.0` | YES |
| `click-grouped-help-sections` | `M5-compare-op-flip` | `compare-op-flip` | `src/click/core.py:1087` | Flipped comparison `section_order is not None` (IsNot->Is) at src/click/core.py:1087 | `0.0` | YES |
| `click-grouped-help-sections` | `M6-validation-removal` | `validation-removal` | `src/click/core.py:1091` | Removed `raise` validation guard at src/click/core.py:1091 | `0.916667` | YES |
| `click-grouped-help-sections` | `M7-condition-flip` | `condition-flip` | `src/click/core.py:1084` | Inverted branch condition `if not isinstance(help_section, str) or not hel` at src/click/core.py:1084 | `0.5` | YES |
| `click-grouped-help-sections` | `M8-return-perturbation` | `return-perturbation` | `src/click/core.py:1127` | Replaced `return info` with `return None` at src/click/core.py:1127 | `0.0` | YES |
| `click-grouped-help-sections` | `M9-compare-op-flip` | `compare-op-flip` | `src/click/core.py:1092` | Flipped comparison `sec not in cleaned_order` (NotIn->In) at src/click/core.py:1092 | `0.666667` | YES |
| `click-grouped-help-sections` | `M10-validation-removal` | `validation-removal` | `src/click/core.py:2440` | Removed `raise` validation guard at src/click/core.py:2440 | `0.916667` | YES |
| `click-grouped-help-sections` | `M11-regression-injection` | `regression-injection` | `src/click/utils.py:430` | Injected baseline regression into untouched click.utils.format_filename() | `0.0` | YES |
| `click-prompt-retry-and-validator` | `M1-compare-op-flip` | `compare-op-flip` | `src/click/exceptions.py:375` | Flipped comparison `attempts is None` (Is->IsNot) at src/click/exceptions.py:375 | `0.916667` | YES |
| `click-prompt-retry-and-validator` | `M2-validation-removal` | `validation-removal` | `src/click/termui.py:255` | Removed `raise` validation guard at src/click/termui.py:255 | `0.916667` | YES |
| `click-prompt-retry-and-validator` | `M3-condition-flip` | `condition-flip` | `src/click/exceptions.py:376` | Inverted branch condition `if message is None` at src/click/exceptions.py:376 | `0.916667` | YES |
| `click-prompt-retry-and-validator` | `M4-compare-op-flip` | `compare-op-flip` | `src/click/exceptions.py:376` | Flipped comparison `message is None` (Is->IsNot) at src/click/exceptions.py:376 | `0.916667` | YES |
| `click-prompt-retry-and-validator` | `M5-validation-removal` | `validation-removal` | `src/click/termui.py:276` | Removed `raise` validation guard at src/click/termui.py:276 | `0.666667` | YES |
| `click-prompt-retry-and-validator` | `M6-condition-flip` | `condition-flip` | `src/click/termui.py:254` | Inverted branch condition `if max_attempts is not None and max_attempts < ` at src/click/termui.py:254 | `0.0` | YES |
| `click-prompt-retry-and-validator` | `M7-compare-op-flip` | `compare-op-flip` | `src/click/termui.py:254` | Flipped comparison `max_attempts is not None` (IsNot->Is) at src/click/termui.py:254 | `0.0` | YES |
| `click-prompt-retry-and-validator` | `M8-validation-removal` | `validation-removal` | `src/click/termui.py:370` | Removed `raise` validation guard at src/click/termui.py:370 | `0.916667` | YES |
| `click-prompt-retry-and-validator` | `M9-condition-flip` | `condition-flip` | `src/click/termui.py:275` | Inverted branch condition `if max_attempts is not None and attempts >= max` at src/click/termui.py:275 | `0.0` | YES |
| `click-prompt-retry-and-validator` | `M10-compare-op-flip` | `compare-op-flip` | `src/click/termui.py:275` | Flipped comparison `max_attempts is not None` (IsNot->Is) at src/click/termui.py:275 | `0.0` | YES |
| `click-prompt-retry-and-validator` | `M11-regression-injection` | `regression-injection` | `src/click/utils.py:430` | Injected baseline regression into untouched click.utils.format_filename() | `0.0` | YES |
| `click-context-middleware-and-completion` | `M1-compare-op-flip` | `compare-op-flip` | `src/click/core.py:1104` | Flipped comparison `completion_filter is not None` (IsNot->Is) at src/click/core.py:1104 | `0.0` | YES |
| `click-context-middleware-and-completion` | `M2-validation-removal` | `validation-removal` | `src/click/core.py:1101` | Removed `raise` validation guard at src/click/core.py:1101 | `0.933333` | YES |
| `click-context-middleware-and-completion` | `M3-condition-flip` | `condition-flip` | `src/click/core.py:913` | Inverted branch condition `if isinstance(other_cmd_ref, Command) and other` at src/click/core.py:913 | `0.0` | YES |
| `click-context-middleware-and-completion` | `M4-boolean-const-flip` | `boolean-const-flip` | `src/click/core.py:1061` | Flipped boolean literal `True` -> `False` at src/click/core.py:1061 | `0.0` | YES |
| `click-context-middleware-and-completion` | `M5-return-perturbation` | `return-perturbation` | `src/click/core.py:914` | Replaced `return other_cmd_ref._run_with_middleware(ctx, ` with `return None` at src/click/core.py:914 | `0.933333` | YES |
| `click-context-middleware-and-completion` | `M6-compare-op-flip` | `compare-op-flip` | `src/click/core.py:1132` | Flipped comparison `cur_ctx is not None` (IsNot->Is) at src/click/core.py:1132 | `0.533333` | YES |
| `click-context-middleware-and-completion` | `M7-validation-removal` | `validation-removal` | `src/click/core.py:1105` | Removed `raise` validation guard at src/click/core.py:1105 | `0.933333` | YES |
| `click-context-middleware-and-completion` | `M8-condition-flip` | `condition-flip` | `src/click/core.py:1100` | Inverted branch condition `if not callable(fn)` at src/click/core.py:1100 | `0.133333` | YES |
| `click-context-middleware-and-completion` | `M9-boolean-const-flip` | `boolean-const-flip` | `src/click/core.py:1203` | Flipped boolean literal `True` -> `False` at src/click/core.py:1203 | `1.0` | **NO (SURVIVED)** |
| `click-context-middleware-and-completion` | `M10-return-perturbation` | `return-perturbation` | `src/click/core.py:1123` | Replaced `return fn` with `return None` at src/click/core.py:1123 | `0.933333` | YES |
| `click-context-middleware-and-completion` | `M11-regression-injection` | `regression-injection` | `src/click/utils.py:430` | Injected baseline regression into untouched click.utils.format_filename() | `0.0` | YES |

### Forensic Surviving-Mutant Audit (Equivalent vs. Real Test Gap)

1 of 66 generated mutants survived (`reward == 1.0`). Each survivor is classified individually below:

- **`click-context-middleware-and-completion` / `M9-boolean-const-flip`** [`refactored-upstream-code`] (`boolean-const-flip` at `src/click/core.py:1203`): Flipped boolean literal `True` -> `False` at src/click/core.py:1203 — Not new feature behavior: line was refactored verbatim from upstream Command.invoke into Command._invoke_callback; Click default CliRunner combines stderr into output, so flipping err=True->False does not alter existing deprecation tests.

## Pipeline Execution Telemetry, Docker Reproduction & Failure Cases

### Transparent Engineering & Reproducibility Notes
1. **Live LLM Generation vs. Deterministic CI Replay:** This validation report was generated via `--provider blueprint` (deterministic offline replay through the exact same AST analyzer, core-Click novelty check, isolated `git worktree` patch builder, pre-flight `nop`/`oracle` gates, Harbor packager, `harbor lint`, and 6-operator AST mutator). Live open-ended generation with any LLM API key is invoked via `click-task-factory pipeline --provider litellm --seed 42 --model anthropic/claude-sonnet-4-6` (or `--provider claude-cli`), and closed-loop pytest self-repair is verified automatically by `tests/test_synthesizer_self_repair.py`.
2. **Exact Environment Proof:** Every installed package version is archived verbatim in `reports/pip_freeze.txt`.
3. **Windows vs. Linux Line Endings (`CRLF` vs `LF`):** The packager enforces `newline='\n'` on all generated files and the validator enforces `lf_line_endings == True`.
4. **Docker Container Validation Status:** 
   - **VERIFIED IN DOCKER (`harbor-docker`):** All `nop` and `oracle` passes executed directly via `harbor run` inside isolated Linux containers; verbatim logs and `reward.txt` artifacts are archived under `reports/harbor_docker_logs/`.

### Synthesis & Pre-Flight Attempt Trace

#### `click-option-mutually-exclusive-groups` (`cross-parameter-validation`)
- **Novelty Verified (Core `pallets/click` `8.5.1`):** `True` (`exclusive_group=novel, require_exclusive_groups=novel`)
- **Diff Stats:** `+84 / -1` across `src/click/core.py`, `src/click/types.py`
  - Attempt 1 [`blueprint-generation`] **PASS** (0.0s): Synthesized blueprint 'click-option-mutually-exclusive-groups' via blueprint
  - Attempt 1 [`preflight-nop`] **PASS** (2.98s): All 15 feature tests failed as expected on base_commit.
  - Attempt 1 [`preflight-oracle`] **PASS** (15.67s): All 15 feature tests passed + 2350 regression tests passed (0 failures).

#### `click-duration-param-type` (`custom-param-type-grammar`)
- **Novelty Verified (Core `pallets/click` `8.5.1`):** `True` (`Duration=novel, DURATION=novel`)
- **Diff Stats:** `+197 / -0` across `src/click/__init__.py`, `src/click/types.py`
  - Attempt 1 [`blueprint-generation`] **PASS** (0.0s): Synthesized blueprint 'click-duration-param-type' via blueprint
  - Attempt 1 [`preflight-nop`] **PASS** (1.98s): All 33 feature tests failed as expected on base_commit.
  - Attempt 1 [`preflight-oracle`] **PASS** (15.74s): All 33 feature tests passed + 2350 regression tests passed (0 failures).

#### `click-group-command-aliases` (`command-routing-and-completion`)
- **Novelty Verified (Core `pallets/click` `8.5.1`):** `True` (`_alias_map=novel`)
- **Diff Stats:** `+106 / -10` across `src/click/core.py`
  - Attempt 1 [`blueprint-generation`] **PASS** (0.0s): Synthesized blueprint 'click-group-command-aliases' via blueprint
  - Attempt 1 [`preflight-nop`] **PASS** (2.68s): All 14 feature tests failed as expected on base_commit.
  - Attempt 1 [`preflight-oracle`] **PASS** (15.73s): All 14 feature tests passed + 2350 regression tests passed (0 failures).

#### `click-grouped-help-sections` (`help-layout-and-formatting`)
- **Novelty Verified (Core `pallets/click` `8.5.1`):** `True` (`help_section=novel, section_order=novel`)
- **Diff Stats:** `+63 / -12` across `src/click/core.py`
  - Attempt 1 [`blueprint-generation`] **PASS** (0.0s): Synthesized blueprint 'click-grouped-help-sections' via blueprint
  - Attempt 1 [`preflight-nop`] **PASS** (2.6s): All 12 feature tests failed as expected on base_commit.
  - Attempt 1 [`preflight-oracle`] **PASS** (15.51s): All 12 feature tests passed + 2350 regression tests passed (0 failures).

#### `click-prompt-retry-and-validator` (`interactive-termui-lifecycle`)
- **Novelty Verified (Core `pallets/click` `8.5.1`):** `True` (`PromptAttemptsExceeded=novel, max_attempts=novel, validator=novel`)
- **Diff Stats:** `+72 / -0` across `src/click/__init__.py`, `src/click/exceptions.py`, `src/click/termui.py`
  - Attempt 1 [`blueprint-generation`] **PASS** (0.0s): Synthesized blueprint 'click-prompt-retry-and-validator' via blueprint
  - Attempt 1 [`preflight-nop`] **PASS** (1.72s): All 12 feature tests failed as expected on base_commit.
  - Attempt 1 [`preflight-oracle`] **PASS** (15.54s): All 12 feature tests passed + 2350 regression tests passed (0 failures).

#### `click-context-middleware-and-completion` (`context-lifecycle-and-shell-completion`)
- **Novelty Verified (Core `pallets/click` `8.5.1`):** `True` (`add_middleware=novel, get_effective_middleware=novel, inherit_middleware=novel, completion_filter=novel`)
- **Diff Stats:** `+170 / -16` across `src/click/core.py`, `src/click/shell_completion.py`
  - Attempt 1 [`blueprint-generation`] **PASS** (0.0s): Synthesized blueprint 'click-context-middleware-and-completion' via blueprint
  - Attempt 1 [`preflight-nop`] **PASS** (2.75s): All 15 feature tests failed as expected on base_commit.
  - Attempt 1 [`preflight-oracle`] **PASS** (15.51s): All 15 feature tests passed + 2350 regression tests passed (0 failures).

