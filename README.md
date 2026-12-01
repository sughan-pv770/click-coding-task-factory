# Click Coding Task Factory — Innodata AI Hackathon (Track 1)

**Team:** Team Pirates  
**Team Leader:** Sughan PV (Solo Submission)  
**Track:** Track 1 — Coding Task Factory  
**Target Repository:** [`pallets/click`](https://github.com/pallets/click) @ tag `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)  
**Task Interface:** Harbor Framework `v0.25.0` (`schema_version = "1.4"`)

---

## Overview

`click-task-factory` is an automated, repeatable **Coding Task Factory** that ingests a pinned commit of `pallets/click`, analyzes its AST and baseline `pytest` suite, synthesizes **6 substantively distinct feature-development tasks** across orthogonal architectural axes (5 medium + 1 hard multi-subsystem task spanning Context lifecycle & Shell Completion), packages each task into a tamper-proof **Harbor v0.25.x** container specification, and runs multi-gate automated verification: **`harbor lint --select ALL`**, **Baseline (`nop` → `0.0`)**, **Oracle (`oracle` → `1.0`)**, a **6-operator AST Mutation Engine (`65/66 = 98.5%`)**, and a **42-run cross-vendor blind evaluation (3 models across 2 families & 2 harnesses)**.

### Key Engineering Properties
- **6 Orthogonal Click Axes (101 Hidden F2P Tests):** Covers option validation, custom `ParamType` grammar, group command aliases, help sections, interactive prompt retries, and a **Hard** multi-subsystem task (`click-context-middleware-and-completion` touching `core.py` + `shell_completion.py`).
- **Clear Separation of Live LLM Generation vs. Offline CI Replay:**
  - **Live Mode (`--provider litellm --seed <N>` or `--provider claude-cli`):** Prompts a live LLM with AST context + variation axis + seed, tests candidate patches in an isolated `git worktree`, and feeds real pytest tracebacks into `repair_blueprint()`. Closed-loop self-repair is verified by `tests/test_synthesizer_self_repair.py`.
  - **Offline Replay (`--provider blueprint`):** Replays audited specs (`specs/*.json`) through the exact same AST analyzer, core-Click novelty gate, worktree patcher, Harbor packager, linter, and mutator for zero-API-key reproducibility.
- **Core-`pallets/click` Novelty Scope:** Patterns like command aliases and exclusive option groups exist in third-party add-ons (`click-aliases`, `click-option-group`); novelty is verified programmatically against **core `pallets/click` `8.5.1` (`src/click/`)**.
- **Strict Harbor v0.25.x Compliance (0/17 Lint Findings Across All 6 Tasks):** `schema_version = "1.4"`, `verifier.environment_mode = "separate"`, `artifacts = ["/app/src"]`, non-root `USER agent`, `no-network`, multi-arch SHA-256 `python:3.12-slim`, pinned `flit-core==3.12.0`, `pytest==8.4.1`, `pytest-json-ctrf==0.3.5`.
- **Reconciled Regression Gate (`2,434` Linux Docker / `2,350` Windows Full Suite + `160` Declared P2P):** `pass_to_pass.json` lists `160` AST-verified OS-portable tests per task, AND `tests/grade.py` runs Click's entire upstream test suite (`2,434` passing tests inside Linux Docker in `6.2s`; `2,350` on Windows) — any failure in either forces `reward = 0.0`.
- **Verified in Real Harbor Docker (`12/12` Container Trials, `0` Exceptions):** All 6 tasks passed `harbor lint --select ALL` (`0/17`), `harbor run -a nop` (`0.0`), and `harbor run -a oracle` (`1.0`) inside isolated Linux Docker containers (`Docker 28.1.1-1`, `harbor 0.25.0`), with verbatim `result.json`, `reward.txt`, `report.json`, and `/app/src` transfer manifests archived in [`reports/harbor_docker_logs/`](reports/harbor_docker_logs/).
- **Executed Live LLM Generation Proof (`--provider litellm --model groq/openai/gpt-oss-120b --seed 42`):** Autonomously invented **`click-numeric-spec-param-type`** (`+150/-0` LOC, `14` F2P tests, `17,244` measured tokens, `$0` Groq free tier). Real closed-loop self-repair caught & fixed a `tests/test_imports.py::test_light_imports` regression on Attempt 2 (`0/17` lint, `nop=0.0`, `oracle=1.0`), and our 6-op AST mutator scored it `8/11 (72.7%)`, flagging `overall_passed=false` (< 80% bar). Archived in [`reports/live_llm_proof/`](reports/live_llm_proof/).
- **42-Run Cross-Vendor Blind Evaluation (3 Models, 2 Vendor Families, 2 Harnesses):**
  - `nop`: **`0/6 (0.0%)`**
  - `groq/openai/gpt-oss-20b` (OpenAI open-weights, non-Gemini, standalone SEARCH/REPLACE harness, `n = 6`, `78,937` tok): **`0/6 (0.0%)`** across **`6/6` real non-empty Python patches (`421B–6,595B`)** failing on real export/logic/syntax errors (`reports/non_gemini_blind_eval.json`).
  - `gemini-3.5-flash-lite` (`n = 18`, Antigravity): **`7/9 (77.8%)` solved on non-empty runs** (`9/18` were 0-byte empty harness patches; `2` substantive code/regression failures on Task 3; overall `pass@1 = 38.9%`, `pass@3 = 66.7%`).
  - `gemini-4-hydrogen-tiered-xhigh` (`n = 18`, Antigravity): **`18/18 (100.0%)`** (frontier ceiling acknowledged; upper-end hardness of Task 6 not yet demonstrated).
  - Reproduce all 42 archived trajectories via `python scripts/reproduce_blind_agent_eval.py` (or `--tries 1` for fast 18-run check).
- **6-Operator AST Mutation Engine (`65/66 = 98.5%` Killed) & Forensic Survivor Audit:** Closed both initial test gaps (`add_command` empty alias + `add_middleware` return value), leaving **0 real feature test gaps** and only 1 refactored upstream line (`T6 M9`, documented in `reports/mutation_report.json`); `6/6` regression mutants forced `reward = 0.0`.
- **Verbatim Environment Proof:** Exact installed versions archived in `reports/pip_freeze.txt`.

---

## One-Command Judge Verification & Reproduction

### 1. Run Official Harbor Docker Validation (Docker Host or GitHub Codespace)
```bash
bash scripts/run_harbor_docker_validation.sh
```
Runs `harbor lint --select ALL`, `harbor run -a nop`, and `harbor run -a oracle` inside Linux containers for all 6 tasks, archives raw logs in `reports/harbor_docker_logs/`, and updates `reports/validation_summary.json`, `reports/VALIDATION_EVIDENCE.md`, and the submission deck.

### 2. Run Live Open-Ended LLM Task Generation (With Seed & Self-Repair)
```bash
export GROQ_API_KEY="<your-groq-key>"   # or ANTHROPIC_API_KEY / OPENAI_API_KEY / GEMINI_API_KEY
python scripts/run_live_generation_proof.py --provider litellm --model groq/openai/gpt-oss-120b --seed 42
# Or full 6-task batch via CLI:
click-task-factory pipeline --provider litellm --model anthropic/claude-sonnet-4-6 --seed 42
```

### 3. Reproduce All 6 Packaged Tasks + 6-Operator AST Mutator Offline
```bash
click-task-factory pipeline --provider blueprint --mode auto
```

### 4. Reproduce the 42-Run Cross-Vendor Blind Evaluation
```bash
python scripts/reproduce_blind_agent_eval.py            # All 42 archived trajectories (36 Gemini + 6 GPT-OSS-20B)
python scripts/reproduce_blind_agent_eval.py --tries 1  # Fast 18-run Try-1 smoke check
```

### 5. Run the Factory's Own Unit & Self-Repair Tests
```bash
pytest tests/ -v
```

---

## Generated Tasks Summary (`pallets/click` @ `8.5.1`)

| # | Task Package | Diff | Variation Axis | F2P |
|---|---|---|---|---|
| 1 | `tasks/click-option-mutually-exclusive-groups` | Med | `cross-parameter-validation` | 15 |
| 2 | `tasks/click-duration-param-type` | Med | `custom-param-type-grammar` | 33 |
| 3 | `tasks/click-group-command-aliases` | Med | `command-routing-and-completion` | 14 |
| 4 | `tasks/click-grouped-help-sections` | Med | `help-layout-and-formatting` | 12 |
| 5 | `tasks/click-prompt-retry-and-validator` | Med | `interactive-termui-lifecycle` | 12 |
| 6 | `tasks/click-context-middleware-and-completion` | **Hard** | `context-lifecycle-and-shell-completion` | 15 |

See [`reports/VALIDATION_EVIDENCE.md`](reports/VALIDATION_EVIDENCE.md), [`reports/pip_freeze.txt`](reports/pip_freeze.txt), and [`docs/TECHNICAL_REPORT.md`](docs/TECHNICAL_REPORT.md) for complete metrics and disclosures.
