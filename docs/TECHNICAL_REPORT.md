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
  │ Stage 5: Evidence & 42-Run Blind Eval   │
  │ - VALIDATION_EVIDENCE.md + JSON traces  │
  │ - 42 blind runs (36 Gemini + 6 OpenAI)  │
  │ - Verbatim pip_freeze + 12/12 Docker    │
  └─────────────────────────────────────────┘
```

### Key Architectural Decisions

1. **Why `pallets/click` @ `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)?**
   - Pure Python codebase (`src/click/*.py`) with zero external runtime dependencies on Linux, fast build/editable install (`flit-core==3.12.0`), and a **2,350-test** upstream `pytest` suite completing in ~12–17 seconds.
   - Modular subsystem architecture (`core.py`, `types.py`, `formatting.py`, `shell_completion.py`, `termui.py`, `exceptions.py`, `testing.py`) supports substantively distinct feature tasks with deep cross-subsystem interactions.

2. **Live LLM Generation (Executed on `--seed 42`) vs. Deterministic CI Replay:**
   - **Executed Live Open-Ended Synthesis (`--provider litellm --model groq/openai/gpt-oss-120b --seed 42`):** With all 6 blueprint slugs excluded, `scripts/run_live_generation_proof.py` called `groq/openai/gpt-oss-120b` live and autonomously invented **`click-numeric-spec-param-type`** (`NumericSpec`, `NumericSpecParamType`, `NUMSPEC`; `+150/-0` LOC across `src/click/types.py` & `src/click/__init__.py`; `14` F2P tests; core-Click AST novelty verified). On Attempt 1, pre-flight regression testing caught a real upstream failure (`tests/test_imports.py::test_light_imports`); `repair_blueprint()` automatically fixed it on Attempt 2 (`2` API calls, **`17,244` measured tokens**, `$0` on Groq free tier) → `0/17` Harbor lint findings, `nop = 0.0`, `oracle = 1.0` (`2,350` upstream tests pass). The 6-operator AST mutator then scored the raw live test suite at **`8/11 (72.7%)`** and automatically flagged `overall_passed = false` (below our `>= 80%` threshold), proving the quality gate enforces test rigor rather than rubber-stamping LLM output. Full artifacts are archived in `reports/live_llm_proof/`.
   - **Deterministic CI Replay (`--provider blueprint`):** The 6 packaged submission tasks in `tasks/` replay audited specs (`specs/*.json`) through the exact same AST analyzer, novelty check, worktree patcher, packager, linter, and mutator for zero-API-key reproducibility.
   - **Automated Self-Repair Verification:** `tests/test_synthesizer_self_repair.py` additionally unit-tests `synthesize_task()` on real isolated Click worktrees for both broken implementations and vacuous `nop` tests.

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

## 3. Blind 3-Model Evaluation (42 Trajectories Across 2 Model Families)

To prove hidden-test fairness and statistical separation across both model tiers and vendors, we executed **42 total blind runs**: **3 independent strict blind trajectories per task (`k=3`)** across all 6 tasks for two Gemini tiers (**36 runs**) inside isolated local `git worktree` sandboxes containing **only** `pallets/click@8.5.1` and `TASK_INSTRUCTION.md`, plus **6 independent cross-vendor runs** on **`groq/openai/gpt-oss-20b`** in a standalone pure-Python SEARCH/REPLACE harness (`scripts/run_litellm_blind_eval.py`, zero Antigravity tooling). In every run, only `git diff -- src/` was extracted and graded by `tests/grade.py`.

- **1-Command Reproduction:** All 42 `src/` diffs are archived in `reports/agent_evals/*.patch` with full metadata in `reports/blind_agent_eval.json` and `reports/non_gemini_blind_eval.json`:
  ```bash
  python scripts/reproduce_blind_agent_eval.py            # Re-grade all 42 trajectories
  python scripts/reproduce_blind_agent_eval.py --tries 1  # Fast 18-run Try-1 smoke check
  ```
- **Unbiased Chen et al. `pass@k` Results (`N = 36`, Honest Failure Breakdown):**
  - `nop` baseline: **`0.0%`** (0/6)
  - `gemini-3.5-flash-lite` (`n = 18` blind runs, avg 38.5 steps): **`pass@1 = 38.9%` (7/18)**, **`pass@3 = 66.7%` (4/6)**
    - **Empty-Patch vs. Substantive Code Failure Breakdown:** Of `11` failures across `18` runs, **`9` (50% of all runs) were 0-byte empty patches** (hallucinated completion without calling `edit_file` — a weak-model/harness failure rather than proof of task difficulty). Excluding empty patches, **`gemini-3.5-flash-lite` solved `7/9 (77.8%)` of its non-empty attempts**, with **`2` substantive code/regression failures** (both on Task 3 `Aliases`: Try 1 passed `14/14` F2P but broke `tests/test_shell_completion.py::test_chained`; Try 2 crashed `Group.__init__` with `AttributeError: 'Group' object has no attribute 'chain'`).
    - On Task 6 (`Context Middleware & Completion`), `gemini-3.5-flash-lite` produced 3 empty 0-byte patches (0 non-empty attempts), while Frontier passed `3/3` — so upper-end hardness of Task 6 is **not** yet empirically demonstrated.
  - `gemini-4-hydrogen-tiered-xhigh` (Antigravity Frontier `pro` tier, `n = 18` blind runs, avg 41.0 steps): **`pass@1 = 100.0%` (18/18)**, **`pass@3 = 100.0%` (6/6)** across all 101 hidden F2P tests with 0 regressions (100% ceiling acknowledged).
  - `oracle` reference: **`100.0%`** (6/6)
- **Cross-Vendor Non-Gemini Blind Evaluation (`groq/openai/gpt-oss-20b`, Standalone LiteLLM Harness, `n = 6`):**
  - To eliminate single-vendor and single-harness bias, we evaluated **`groq/openai/gpt-oss-20b`** (OpenAI open-weights hosted on Groq, `78,937` total tokens, `seed=42`) in an independent pure-Python SEARCH/REPLACE harness (`scripts/run_litellm_blind_eval.py`, zero Antigravity tooling) across all 6 tasks (`reports/non_gemini_blind_eval.json`, patches in `reports/agent_evals/gpt_oss_20b_*.patch`).
  - **Result:** **`0/6 (0.0%)`** solved despite emitting **`6/6` real non-empty Python patches (`421B–6,595B`)** — failing on genuine engineering mistakes (e.g., `Duration` wrote 172 LOC in `types.py` but omitted `__init__.py` exports and compound-token parsing; `Exclusive Groups` shadowed `Option.__init__` inside its docstring; `Help` and `Middleware` introduced `SyntaxError`s). All 42 archived blind patches (36 Gemini + 6 OpenAI GPT-OSS-20B) reproduce via `python scripts/reproduce_blind_agent_eval.py`.

---

## 4. Expanded 6-Operator AST Mutation Testing & Forensic Survivor Analysis

`mutator.py` parses each task's `solution.patch` hunks and synthesizes **11 mutants per task (66 total)** across **6 AST operators** (`compare-op-flip`, `validation-removal`, `condition-flip`, `boolean-const-flip`, `return-perturbation`, and `regression-injection` in untouched `click.utils.format_filename()`).

After an initial `63/66 (95.5%)` audit identified 2 real minor test gaps (`Group.add_command(..., aliases=["   "])` validation in Task 3 and `Command.add_middleware()` return value in Task 6), we closed both gaps and re-ran the mutator. Updated overall kill rate: **`65/66 (98.5%)`** (**11/11 = 100%** on Tasks 1–5; **10/11 = 90.9%** on Task 6; `6/6` regression mutants forced `reward = 0.0`).

- **Sole Remaining Survivor (`click-context-middleware-and-completion::M9-boolean-const-flip`, `src/click/core.py:1203`) — Refactored upstream code (not new feature logic):** `echo(style(message, fg="red"), err=True)` was moved verbatim from upstream `Command.invoke` into `Command._invoke_callback`; Click's default `CliRunner` merges stderr into `output`. Zero real feature test gaps remain (`reports/mutation_report.json`).

---

## 5. Cost Model (Estimated Public-API Token Math Only — Zero Assumed Credits)

> **Transparency Note:** Measured live runs on Groq's free tier cost **`$0`** (`17,244` tokens for live `--seed 42` synthesis on `groq/openai/gpt-oss-120b`; `78,937` tokens for 6-task non-Gemini blind eval on `groq/openai/gpt-oss-20b`). Commercial API dollar rows below are token-math estimates from public list pricing.

| Cost Category | Components | Measured / Estimated Cost | Notes |
|---|---|---|---|
| Core Stack & Offline Replay | Python, Harbor `0.25.0`, `pytest`, Git, AST | `$0` (OSS) | Zero external APIs needed for offline replay |
| Executed Live Synthesis (`--seed 42`) | `litellm` → `groq/openai/gpt-oss-120b` (free tier) | **`$0` measured** | `17,244` actual tokens (2 calls incl. live self-repair) |
| Commercial Live Synthesis (1 Task, Est.) | LiteLLM (`claude-sonnet-4-6` / `gpt-5.2` / configurable) | `Est. ~$0.15 – $0.45 / task` | ~25k–50k input + ~6k–12k output tokens (incl. 1–2 repair turns) |
| Commercial Live Batch (6 Tasks, Est.) | LiteLLM 6-axis batch | `Est. ~$0.90 – $2.70 / batch` | Linear in task count |
| Container Verification (Est.) | Docker (`python:3.12-slim`, 2 vCPU / 2 GB) | `Est. < $0.05 / 6-task run` | 12/12 real trials ran ~40s/trial (6.2s Linux pytest) |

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
| Blind Eval & Authoring Harness (Executed) | Google Antigravity IDE Agent (`gemini-3.5-flash-lite` & `gemini-4-hydrogen-tiered-xhigh`) + Standalone LiteLLM Harness (`groq/openai/gpt-oss-20b`) | Executed 42 total blind runs (36 Gemini `pass@k` + 6 cross-vendor OpenAI runs) |
| Live Synthesis Provider (Executed) | LiteLLM → `groq/openai/gpt-oss-120b` (`--provider litellm --seed 42`) | Live end-to-end synthesis + self-repair proof (`reports/live_llm_proof/`) |
| Additional Configured Providers | LiteLLM (any OpenAI/Anthropic/Groq/Gemini model), Claude Code CLI, & offline `blueprint` | Pluggable live generation (`--seed <N>`) & deterministic CI replay |

See `reports/VALIDATION_EVIDENCE.md`, `reports/blind_agent_eval.json`, `reports/non_gemini_blind_eval.json`, `reports/live_llm_proof/`, and `reports/pip_freeze.txt` for complete verifiable artifacts.
