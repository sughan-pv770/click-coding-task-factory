# Technical Report — Click Coding Task Factory (Track 1)

**Event:** Innodata AI Hackathon (Track 1: Coding Task Factory)  
**Team:** Team Pirates | **Team Leader:** Sughan PV (Solo Submission)  
**Target Repository:** `pallets/click` @ stable release tag `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)  
**License of Base Repo:** BSD-3-Clause  
**Task Framework:** Harbor `v0.25.0` (`schema_version = "1.4"`)

---

## 1. System Architecture & Design Decisions

`click-task-factory` is an automated, multi-stage software engineering pipeline that converts a pinned open-source repository commit into validated, tamper-proof **Harbor v0.25.x** feature-development evaluation tasks.

```text
  pallets/click @ 8.5.1 (cf19179e...)
                 │
                 ▼
  ┌─────────────────────────────────────────┐
  │ Stage 1: Repo Analyzer & Baseline Gate  │
  │ - Clean checkout + 40-char SHA verify   │
  │ - Full pytest run (2,350 passed, 0 fail)│
  │ - AST module/class/method map           │
  │ - OS-independent 160-test P2P manifest  │
  └────────────────────┬────────────────────┘
                       ▼
  ┌─────────────────────────────────────────┐
  │ Stage 2: 6-Axis Variation & Synthesis   │
  │ - 6 orthogonal Click behavioral axes    │
  │ - Live LLM (`litellm --seed` / `claude`)│
  │   OR Deterministic CI Replay (`blueprint`)│
  │ - Core-Click AST novelty verification   │
  │ - Isolated git worktree patching        │
  │ - Closed-loop pytest self-repair loop   │
  └────────────────────┬────────────────────┘
                       ▼
  ┌─────────────────────────────────────────┐
  │ Stage 3: Harbor v0.25.x Packager        │
  │ - schema_version = "1.4" task.toml      │
  │ - Separate verifier + /app/src artifact │
  │ - Non-root agent user, no-network mode  │
  │ - SHA-256 pinned multi-arch base image  │
  │ - LF (\n) enforcement on all scripts    │
  └────────────────────┬────────────────────┘
                       ▼
  ┌─────────────────────────────────────────┐
  │ Stage 4: Multi-Gate Validator & Mutator │
  │ - harbor lint --select ALL (17 rules)   │
  │ - Anti-leakage & patch-apply checks     │
  │ - Baseline (nop -> 0.0) & Oracle (1.0)  │
  │ - 6-Operator AST Mutation Engine (~66   │
  │   mutants + surviving-mutant audit)     │
  └────────────────────┬────────────────────┘
                       ▼
  ┌─────────────────────────────────────────┐
  │ Stage 5: Evidence & 36-Run pass@k Eval  │
  │ - VALIDATION_EVIDENCE.md + JSON traces  │
  │ - 36 blind runs (6 tasks x k=3 x 2 tiers)│
  │ - Verbatim pip_freeze.txt + Docker hook │
  └─────────────────────────────────────────┘
```

### Key Architectural Decisions

1. **Why `pallets/click` @ `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)?**
   - Pure Python codebase (`src/click/*.py`) with zero external runtime dependencies on Linux, fast build/editable install (`flit-core==3.12.0`), and a **2,350-test** upstream `pytest` suite completing in ~12–17 seconds.
   - Modular subsystem architecture (`core.py`, `types.py`, `formatting.py`, `shell_completion.py`, `termui.py`, `exceptions.py`, `testing.py`) supports substantively distinct feature tasks with deep cross-subsystem interactions.

2. **Live LLM Generation vs. Deterministic CI Replay (Transparent Mode Separation):**
   - **Live Open-Ended Synthesis (`--provider litellm --seed <N>` or `--provider claude-cli`):** Prompts a live LLM with the AST symbol inventory, target variation axis, and integer seed, applies proposed edits inside an isolated `git worktree`, runs `nop` and `oracle` pre-flight gates, feeds real pytest tracebacks back into `repair_blueprint()` on failure, and packages only tasks passing all gates.
   - **Deterministic CI Replay (`--provider blueprint`):** Replays the 6 audited structured blueprints (`specs/*.json`) through the exact same AST analyzer, core-Click novelty gate, worktree patch extraction, pre-flight gates, Harbor packager, `harbor lint`, and 6-operator AST mutator for zero-API-key reproducibility. We explicitly note that the packaged tasks in `tasks/` were generated via deterministic blueprint replay (no API key was configured on this authoring machine); judges or users with any LLM API key can invoke live generation via `--provider litellm --seed 42`.
   - **Automated Self-Repair Verification:** `tests/test_synthesizer_self_repair.py` verifies `synthesize_task()` on real isolated Click worktrees, proving the loop catches both broken implementations (`preflight-oracle-f2p`) and vacuous baseline-passing tests (`preflight-nop`), supplies real pytest tracebacks to `repair_blueprint()`, and converges cleanly.

3. **Tamper-Proof Separate Verifier Design & Verified Harbor Docker Execution:**
   - Every task's `task.toml` configures `verifier.environment_mode = "separate"` with `artifacts = ["/app/src"]`, non-root `USER agent`, `network_mode = "no-network"`, and SHA-256 pinned multi-arch `python:3.12-slim` images — passing **all 17 rules** of `harbor lint --select ALL` with **0 findings**.
   - **Verified in Real Linux Docker Containers (`12/12` `harbor run` Trials, `0` Exceptions):** Executed `bash scripts/run_harbor_docker_validation.sh` on Docker Server `28.1.1-1` (`harbor==0.25.0`) in GitHub Codespaces across all 6 tasks (`6` `harbor run -a nop` → `0.0` and `6` `harbor run -a oracle` → `1.0`, ~40s/trial, `2,434` Linux upstream tests passing in `6.2s` per container). Every trial's `result.json`, `reward.txt`, `report.json`, `manifest.json`, and CTRF outputs are archived verbatim under `reports/harbor_docker_logs/`.
   - **Real Container Engineering Catch:** Running real Docker caught 24 Linux-only `tests/test_utils/test_echo_via_pager.py` (`PAGER=less`) failures that were `@pytest.mark.skipif(WIN)` on Windows because `python:3.12-slim` omits the `less` binary. Adding `less` to both agent and verifier Dockerfile templates resolved all 24 failures immediately.
   - During local blind worktree runs (`git diff -- src/`), `gemini-3.5-flash-lite` created stray files under repo root and `tests/` (`verify_feature.py`, `tests/test_command_aliases.py`, `tests/test_utils/test_prompt_retry_validator.py`) — empirically motivating why every task enforces `artifacts = ["/app/src"]` in Harbor's separate verifier.

4. **Exact Per-NodeID Pytest Recording & Reconciled Regression Gate (`2,434` Linux Docker / `2,350` Windows Full Suite + `160` Declared P2P):**
   - `pytest-json-ctrf==0.3.5` collapses parametrized cases sharing a base function name (533 grouped entries vs. 2,434 Linux / 2,350 Windows individual Click test executions). `tests/grade.py` therefore runs pytest with an inline `pytest_runtest_logreport` plugin to record verbatim `report.nodeid` outcomes alongside CTRF JSON artifacts.
   - **Reconciliation of `2,434` vs. `2,350` vs. `160`:** Click `8.5.1` passes **`2,434`** tests inside Linux Docker containers (`24` skipped, `1` xfailed) and **`2,350`** tests on Windows (`108` OS-conditional skips). Our AST analyzer inspects both function bodies and `@pytest.mark.skipif` decorators to declare **`160`** deterministic cross-platform tests in `tests/pass_to_pass.json` (`0` platform-guarded entries). At grading time, `tests/grade.py` executes **both** the `160` declared assertions **and** Click's entire upstream test suite (`HARBOR_REGRESSION_SCOPE=full`).
   - **Exact Innodata Reward Formula:** Any regression failure in either `pass_to_pass.json` OR the full upstream suite → `reward = 0.0`; else all `fail_to_pass.json` pass → `1.0`; else `round(passed_f2p / total_f2p, 6)`.

---

## 2. Six-Axis Task Variation & Core-Click Novelty Scope

`variation.py` enforces 6 orthogonal architectural axes across distinct Click subsystems (`unique_axes = 6/6`, max pairwise `instruction.md` 3-gram Jaccard `< 0.25`), including **Task 6 (`hard`)** specifically spanning Click's context lifecycle, `Group(chain=True)`, `CommandCollection`, `Context.invoke/forward`, and `ShellComplete`:

> **Novelty Scope Clarification:** Patterns like command aliases and mutually exclusive option groups exist in third-party Click add-ons (`click-aliases`, `click-option-group`). Our novelty guarantee is strictly **absence from core `pallets/click` `8.5.1` (`src/click/`)**, verified programmatically via AST symbol scanning at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`.

| # | Axis ID | Generated Task Slug | Diff | Primary Subsystem(s) | F2P |
|---|---|---|---|---|---|
| 1 | `cross-parameter-validation` | `click-option-mutually-exclusive-groups` | Med | `core.Option`, `core.Command`, `ParameterSource` | 15 |
| 2 | `custom-param-type-grammar` | `click-duration-param-type` | Med | `types.Duration`, `click.DURATION`, `__init__.py` | 33 |
| 3 | `command-routing-and-completion` | `click-group-command-aliases` | Med | `core.Command`, `core.Group`, `shell_completion` | 14 |
| 4 | `help-layout-and-formatting` | `click-grouped-help-sections` | Med | `core.Parameter`, `core.Command`, `core.Group` | 12 |
| 5 | `interactive-termui-lifecycle` | `click-prompt-retry-and-validator` | Med | `termui.prompt`, `termui.confirm`, `PromptAttemptsExceeded` | 12 |
| 6 | `context-lifecycle-and-shell-completion` | `click-context-middleware-and-completion` | **Hard** | `core.Command`, `Group`, `CommandCollection`, `Context.invoke`, `shell_completion.ShellComplete` | 15 |

---

## 3. Blind 2-Model `pass@1` & `pass@3` Evaluation (36 Trajectories, `k=3`)

To prove hidden-test fairness and statistical separation beyond `n=5` anecdotes, we executed **3 independent strict blind trajectories per task (`k=3`)** across all 6 tasks for two distinct model tiers (**36 blind runs total**), inside isolated local `git worktree` sandboxes containing **only** `pallets/click@8.5.1` and `TASK_INSTRUCTION.md` (zero access to `specs/`, `tasks/`, `solution/`, or hidden tests). Only `git diff -- src/` was extracted and graded by `tests/grade.py`.

- **1-Command Reproduction:** All 36 `src/` diffs are archived in `reports/agent_evals/*.patch` with full metadata in `reports/blind_agent_eval.json`:
  ```bash
  python scripts/reproduce_blind_agent_eval.py            # Re-grade all 36 trajectories
  python scripts/reproduce_blind_agent_eval.py --tries 1  # Fast 12-run smoke check
  ```
- **Unbiased Chen et al. `pass@k` Separation (`N = 36`):**
  - `nop` baseline: **`0.0%`** (0/6)
  - `gemini-3.5-flash-lite` (`n = 18` blind runs, avg 38.5 steps): **`pass@1 = 38.9%` (7/18)**, **`pass@3 = 66.7%` (4/6)**
    - Scored **`0/3` (0% `pass@1` / 0% `pass@3`)** on **Task 3 (`Aliases`)** — Try 1 passed `14/14` F2P but broke `tests/test_shell_completion.py::test_chained` (zeroed by regression gate), Try 2 crashed `Group.__init__` with `AttributeError: 'Group' object has no attribute 'chain'`, Try 3 hallucinated a 0-byte completion.
    - Scored **`0/3` (0% `pass@1` / 0% `pass@3`)** on **Hard Task 6 (`Context Middleware & Completion`)** — unable to synthesize the multi-file `core.py` + `shell_completion.py` patch across all 3 attempts.
  - `gemini-4-hydrogen-tiered-xhigh` (Antigravity Frontier `pro` tier, `n = 18` blind runs, avg 41.0 steps): **`pass@1 = 100.0%` (18/18)**, **`pass@3 = 100.0%` (6/6)** across all 101 hidden F2P tests with 0 regressions.
  - `oracle` reference: **`100.0%`** (6/6)
- **Why the Frontier Ceiling Effect Is Honest & Acceptable:** Each task is intentionally scoped as a realistic, self-contained single-PR feature (`63–197` LOC) with complete, unambiguous `instruction.md` contracts rather than underspecified traps. Given interactive repository exploration and iterative `pytest` feedback, a top-tier frontier model *should* solve a cleanly specified 170-LOC PR reliably, while lightweight production models (`gemini-3.5-flash-lite`) drop by **61.1 percentage points** on `pass@1` (`38.9%` vs. `100.0%`) and fail `0/3` on multi-subsystem tasks (Tasks 3 and 6).

- **Empty-Patch vs. Substantive Code Failure Breakdown (`gemini-3.5-flash-lite`):**
  - Of `11` total failures across `18` blind runs, **`9` were 0-byte empty patches** (hallucinated completion without calling `edit_file` — reflecting weak small-model/harness tool-use reliability rather than task impossibility) and **`2` were substantive code/regression failures** (both on Task 3: `test_chained` upstream regression + `AttributeError: 'Group' object has no attribute 'chain'`).
  - Reporting both numbers transparently: **overall `pass@1 = 7/18 (38.9%)`**, **non-empty attempted-patch solve rate = `7/9 (77.8%)`**.
- **Single-Vendor Disclosure:** Both tiers above are Gemini-family models evaluated in the Antigravity harness. To eliminate single-vendor / self-preference bias, `scripts/run_non_gemini_blind_eval.py` evaluates **Claude Code CLI** blind across all 6 tasks once `claude /login` is completed.

---

## 4. Expanded 6-Operator AST Mutation Testing & Forensic Survivor Analysis

`mutator.py` parses each task's `solution.patch` hunks and synthesizes up to **11 mutants per task (66 total)** across **6 AST operators** (`compare-op-flip`, `validation-removal`, `condition-flip`, `boolean-const-flip`, `return-perturbation`, and `regression-injection` in untouched `click.utils.format_filename()`). Overall kill rate: **63/66 (95.5%)**, with all **3 surviving mutants** classified individually in `reports/mutation_report.json`:

1. **`click-group-command-aliases::M6-validation-removal` (`src/click/core.py:1842`) — Real minor test gap:** `Command.__init__` already rejects empty aliases (`M2` killed), but `test_feature_group_command_aliases.py` did not pass an empty alias exclusively via `Group.add_command(cmd, aliases=["   "])`.
2. **`click-context-middleware-and-completion::M9-boolean-const-flip` (`src/click/core.py:1203`) — Refactored upstream code (not new feature logic):** `echo(style(message, fg="red"), err=True)` was moved verbatim from upstream `Command.invoke` into `Command._invoke_callback`; Click's default `CliRunner` merges stderr into `output`.
3. **`click-context-middleware-and-completion::M10-return-perturbation` (`src/click/core.py:1123`) — Real minor test gap:** `Command.add_middleware(fn)` returns `fn` for `@cmd.add_middleware`, and the decorator test did not invoke the returned reference or assert `cmd.add_middleware(fn) is fn`.

---

## 5. Cost Model (Estimated Public-API Token Math Only — Zero Assumed Credits)

> **Transparency Note:** Live LLM API costs below are token-math estimates based on public list pricing (no paid live API batch has been billed yet on this authoring machine; see Section 1).

| Cost Category | Components | Estimated Cost | Notes |
|---|---|---|---|
| Core Stack & Offline Replay | Python, Harbor `0.25.0`, `pytest`, Git, AST | `$0` (OSS) | Zero external APIs needed for offline replay |
| Live LLM Synthesis (1 Task, Est.) | LiteLLM (`claude-sonnet-4-6` / `gpt-5.2` / configurable) | `Est. ~$0.15 – $0.45 / task` | ~25k–50k input + ~6k–12k output tokens (incl. 1–2 repair turns) |
| Live LLM Batch (6 Tasks, Est.) | LiteLLM 6-axis batch | `Est. ~$0.90 – $2.70 / batch` | Linear in task count |
| Container Verification (Est.) | Docker (`python:3.12-slim`, 2 vCPU / 2 GB) | `Est. < $0.05 / 6-task run` | ~12–17s per 2,350-test run |

---

## 6. Declared Tools, Verbatim `pip freeze` Versions & Models

Every installed package version below is verified against verbatim `pip freeze` output archived in **`reports/pip_freeze.txt`**:

| Category | Exact Identifier (Verified in `reports/pip_freeze.txt`) | Role |
|---|---|---|
| Task Framework | `harbor==0.25.0` (`schema_version = "1.4"`) | Task schema, `harbor lint --select ALL` (17 rules), `harbor run` CLI |
| Target Codebase | `pallets/click==8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) | Pinned upstream repo & 2,350-test regression suite |
| Python Runtime | Host `Python 3.14.2`; Container `python:3.12-slim@sha256:5b5fe805...` | Pipeline host & isolated multi-arch Linux container |
| Test & Build Tooling | `pytest==8.4.1`, `pytest-json-ctrf==0.3.5`, `flit-core==3.12.0` | Verifier execution, CTRF JSON, Click editable build |
| Pipeline Libraries | `litellm==1.111.1`, `pydantic==2.14.4`, `typer==0.29.3`, `rich==15.0.0`, `python-pptx==1.0.2` | LLM routing, typed schemas, CLI, deck builder |
| Blind Eval & Authoring Harness (Executed) | Google Antigravity IDE Agent — exact logged model IDs: `gemini-3.5-flash-lite` (lightweight) & `gemini-4-hydrogen-tiered-xhigh` (frontier `pro` tier) | Assisted pipeline authoring & executed the 36 blind `pass@k` trajectories |
| Runtime Synthesis Providers (Configured) | LiteLLM (`anthropic/claude-sonnet-4-6`, `openai/gpt-5.2`, or any `--model`), Claude Code CLI (`2.1.268`), & offline `blueprint` | Pluggable live generation (`--seed <N>`) & deterministic CI replay |

See `reports/VALIDATION_EVIDENCE.md`, `reports/blind_agent_eval.json`, and `reports/pip_freeze.txt` for complete verifiable artifacts.
