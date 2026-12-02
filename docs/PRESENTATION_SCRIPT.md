# Slide-by-Slide Presentation Script & Judge Q&A Guide

**Team:** Team Pirates | **Team Leader:** Sughan PV  
**Deck:** `docs/Team_Pirates_Innodata_IDEA_SUBMISSION.pptx` (8 Slides, Swiss Editorial Theme)  
**Target Live Pitch Duration:** **3.5 – 4.0 minutes** (~30 sec per content slide)

---

## Slide-by-Slide Spoken Script

### Slide 1 — Cover (`Click Coding Task Factory`) · `[20 sec]`
> "Good morning/afternoon judges. I'm Sughan PV, Team Leader of **Team Pirates**, presenting **Click Coding Task Factory** for Track 1. We built a repeatable, Harbor `v0.25.0`-native benchmark factory targeting `pallets/click` at verified tag `8.5.1`. On the right are our headline verified numbers: **12 out of 12** real Docker `harbor run` trials passing with zero lint findings, cross-vendor non-empty blind separation from **0/6 to 7/9 to 18/18**, and **65 of 66 (98.5%)** AST mutants killed with zero feature test gaps."

### Slide 2 — Six Orthogonal Core-Click Feature Axes · `[30 sec]`
> "A real coding benchmark factory cannot emit cosmetic variations of the same prompt. Our variation engine targets six distinct Click subsystems — from cross-parameter validation and a custom `Duration` `ParamType` grammar to command aliases, grouped help sections, interactive prompt retries, and a **hard** multi-file task spanning Context middleware, `Group(chain=True)`, `CommandCollection`, and `ShellComplete`. Max pairwise instruction 3-gram Jaccard is **`0.039`** — well below the `0.25` threshold — with **101** hidden fail-to-pass tests. And to be completely transparent on novelty scope: patterns like aliases exist in third-party plugins, so our AST checker verifies strict absence from core `pallets/click 8.5.1`."

### Slide 3 — Five-Stage Isolated Pipeline & Closed-Loop Self-Repair · `[35 sec]`
> "Every task flows through five automated stages inside isolated git worktrees: **Inspect** pins the 40-char commit and baseline suite, **Synthesize** generates a novel feature via live LLM or CI replay, **Self-Repair** validates `nop = 0` and `oracle = 1` before packaging, **Package** emits strict Harbor v1.4 files, and **Audit** runs lint, mutation testing, and blind eval.
>
> Look at the bottom left: our exact grading formula has **zero regression tolerance** — a single failure in either the 160 OS-portable `pass_to_pass` assertions OR Click's entire 2,434-test Linux suite forces `reward = 0.0`. We also added an inline `pytest_runtest_logreport` plugin because `pytest-json-ctrf` collapses parametrized test counts (`533` vs `2,434`). On the right, closed-loop self-repair is verified both in unit tests and live on `--seed 42`, where Attempt 1 broke `test_light_imports` and Attempt 2 repaired it automatically from the real pytest traceback."

### Slide 4 — Tamper-Proof Harbor v0.25.0 Container Architecture · `[30 sec]`
> "Benchmark integrity depends on physical isolation. Every packaged task sets `verifier.environment_mode = separate`. Container A — the untrusted agent sandbox — runs non-root `USER agent` with `no-network` and contains only Click `8.5.1` plus `instruction.md`; hidden tests are physically absent. After the agent finishes, Harbor copies **only `/app/src`** across the security boundary into Container B, which runs pristine `/app/tests` plus hidden F2P tests.
>
> At the bottom is real Docker execution proof: all 12 `harbor run` trials (`6 nop`, `6 oracle`) passed with zero exceptions, running 2,434 Linux tests in 6.2 seconds. Running real Docker even caught a genuine platform bug — 24 Linux-only pager tests failed because `python:3.12-slim` omits `less`, which we fixed across every Dockerfile."

### Slide 5 — 42-Run Cross-Vendor Blind Evaluation · `[40 sec]`
> "Rather than cherry-picking a single model run, we ran **42 strict blind trajectories** across three models, two vendor families, and two independent harnesses — feeding agents only `instruction.md` and grading only `git diff -- src/`.
>
> On the left chart, we split failures honestly instead of hiding harness issues. OpenAI `gpt-oss-20b` in a standalone pure-Python SEARCH/REPLACE harness produced **6 of 6 real non-empty patches** (`0.4KB` to `6.4KB`) and scored **0/6** due to genuine export, logic, and syntax errors. `gemini-3.5-flash-lite` had 9 empty 0-byte harness patches out of 18 runs — we report that openly — and solved **7 of 9 (77.8%)** of its non-empty attempts, with two real code/regression failures on Task 3. Frontier Gemini solved **18/18 (100%)**. We explicitly acknowledge that 100% ceiling — including Task 6 — meaning upper-end hardness for frontier models is not yet demonstrated."

### Slide 6 — Validation Matrix & 65/66 AST Mutation Audit · `[30 sec]`
> "To verify our hidden tests actually catch subtle bugs rather than weak assertions, our 6-operator AST mutator synthesizes 11 mutants per task restricted to patch-added lines plus a regression-injection mutant in untouched `click.utils.format_filename`. After our initial audit flagged two real test gaps (`aliases=['', ' ']` and `add_middleware()` return value), we closed both and raised the kill rate to **65 of 66 — 98.5%**, with 100% on Tasks 1–5 and 90.9% on Task 6. The sole survivor (`T6 M9`) is a refactored upstream `err=True` deprecation line, leaving **zero feature test gaps**. And look at the bottom bar: when we ran the exact same mutator on our live `--seed 42` LLM task, it scored **8/11 (72.7%)** and automatically rejected it below our 80% threshold — proving the gate actually works."

### Slide 7 — Live LLM Proof, Verbatim Stack & Deliverables · `[25 sec]`
> "On the left is our executed live generation proof using `--provider litellm --model groq/openai/gpt-oss-120b --seed 42`: it invented a brand-new `click-numeric-spec-param-type` task in **17,244 tokens** at `$0` on Groq's free tier, triggered real Attempt 1→2 self-repair, passed `0/17` lint and `nop=0/oracle=1`, and archived every artifact under `reports/live_llm_proof/`. Below it is our verbatim stack backed by `reports/pip_freeze.txt`. On the right are all five verified GitHub deliverables and the three one-line commands judges can run to reproduce Docker validation, all 42 blind patches, and our 15 factory unit tests."

### Slide 8 — Closing (`Thank you`) · `[10 sec]`
> "Every number in this deck maps directly to raw archived JSONs, Docker logs, and patches in our public GitHub repo. Thank you — I'd be happy to take any questions."

---

## Top 7 Tough Judge Questions & Killer 20-Second Answers

1. **Q: "Aren't your 6 packaged tasks just hardcoded blueprints instead of real LLM generation?"**  
   **A:** "We deliberately separated deterministic CI replay (`--provider blueprint`) for zero-key judge reproducibility from live LLM synthesis (`--provider litellm --seed 42`). And we executed live generation end-to-end on `groq/openai/gpt-oss-120b` with all 6 blueprint slugs excluded — it invented `click-numeric-spec-param-type`, triggered live self-repair on `test_light_imports`, passed `0/17` lint and `nop=0/oracle=1`, and its raw artifacts sit in `reports/live_llm_proof/`."

2. **Q: "Why did your live `--seed 42` task fail the mutation gate (`8/11 = 72.7%`)?"**  
   **A:** "That's actually the strongest proof that our quality gate isn't theater. The live LLM produced a compiling feature and 14 passing tests that passed `harbor lint`, `nop=0`, and `oracle=1` — yet our 6-operator AST mutator still caught 3 under-tested branches (`72.7% < 80%`) and automatically flagged `overall_passed = false` so weak LLM test suites don't silently enter a benchmark."

3. **Q: "Your Frontier model solved 18/18 (100%) — aren't your tasks too easy?"**  
   **A:** "We state that 100% ceiling openly on Slide 5 and in the report. All 6 tasks are scoped as clean single-PR features (63–197 LOC) with unambiguous specs, so Frontier solves 6/6 while a non-Gemini open-weights model (`gpt-oss-20b`, 6/6 real patches) scores `0/6` and `gemini-3.5-flash-lite` scores `7/9` on non-empty runs (failing Task 3 twice on real code/regression bugs). Pushing Frontier below 50% requires multi-PR architectural refactors — that's our exact next iteration."

4. **Q: "Half of Flash-Lite's runs were 0-byte empty patches — doesn't that inflate your separation?"**  
   **A:** "Yes — that's why we explicitly removed raw `38.9% vs 100%` from our cover and split out empty patches on Slide 5. Flash-Lite had 9/18 empty harness dropouts and solved `7/9 (77.8%)` of its non-empty runs. That's also why we ran an independent non-Gemini model (`gpt-oss-20b`) in a standalone SEARCH/REPLACE harness with zero empty patches (`6/6` real diffs) — and it still scored `0/6`."

5. **Q: "Did you actually run Harbor in real Docker containers, or only locally?"**  
   **A:** "Both. We ran `bash scripts/run_harbor_docker_validation.sh` on Docker Server `28.1.1-1` with `harbor==0.25.0` across all 6 tasks — 12 real `harbor run` trials (`6 nop = 0.0`, `6 oracle = 1.0`, `0` exceptions, `2,434` Linux tests in `6.2s`/container). Every `result.json`, `reward.txt`, `report.json`, and `/app/src` transfer manifest is committed in `reports/harbor_docker_logs/`. Running Docker even caught a real missing-`less` pager bug in `python:3.12-slim`."

6. **Q: "How do you guarantee an agent can't inspect or tamper with hidden tests?"**  
   **A:** "Every `task.toml` enforces `verifier.environment_mode = separate`, `artifacts = ["/app/src"]`, `network_mode = no-network`, and non-root `USER agent`, passing all 17 `harbor lint --select ALL` checks with 0 findings. Hidden tests never exist in the agent container, and during local blind runs we actually saw `flash-lite` try to write files under `tests/` — which Harbor's `/app/src`-only transfer physically discards."

7. **Q: "Why did 1 mutant out of 66 survive (`click-context-middleware-and-completion::M9`)?"**  
   **A:** "We audited every surviving mutant individually. After closing two real minor test gaps (`aliases=['', ' ']` and `add_middleware()` return value) to reach `65/66 (98.5%)`, the sole remaining survivor flips `err=True` to `err=False` on an upstream deprecation warning (`echo(style(...), err=True)`) moved verbatim from `Command.invoke` into `_invoke_callback`. Click's default `CliRunner` merges stderr into stdout, so it's refactored upstream code rather than an untested feature path."
