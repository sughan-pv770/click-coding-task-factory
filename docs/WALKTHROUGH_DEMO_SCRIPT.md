# End-to-End Walkthrough Demo Script (3.5–4.5 Minutes)

**Team:** Team Pirates | **Presenter:** Sughan PV (Solo) | **Track 1:** Coding Task Factory (`pallets/click`)

> **Before Recording:** Push this repo to GitHub and open it in a **free GitHub Codespace** (our `.devcontainer/devcontainer.json` pre-installs Docker-in-Docker + Python 3.12 + `harbor==0.25.0`). Recording inside Codespaces lets you show **real live `harbor run` Docker container execution** on camera! Then upload the recording (unlisted YouTube / Google Drive) and paste both URLs on Slides 1 & 8.

---

## Scene-by-Scene Script

### Scene 1 — Introduction & 6-Axis Factory (0:00 – 0:40)
**Screen:** Show Slide 1–2 of `docs/Team_Pirates_Innodata_IDEA_SUBMISSION.pptx`.  
**Narration:**
> "Hi, I'm Sughan PV from Team Pirates presenting **Click Coding Task Factory** for Track 1. Targeting `pallets/click` at verified tag `8.5.1` (`cf19179e...`), our CLI pipeline builds 6 behaviorally distinct Harbor v0.25.x tasks across 6 orthogonal axes — including a hard multi-subsystem task spanning Context middleware, `chain=True`, `CommandCollection`, and `ShellComplete`."

### Scene 2 — Baseline, Factory Self-Repair Tests & Harbor Lint (0:40 – 1:30)
**Commands to run live:**
```bash
click-task-factory inspect
pytest tests/ -v
harbor lint --select ALL tasks/*
```
**Narration:**
> "Stage 1 verifies all 2,350 upstream Click tests pass and selects 160 OS-portable `pass_to_pass.json` assertions (while `grade.py` runs all 2,350 tests on every grade). `pytest tests/ -v` passes all 15 tests including real isolated-worktree self-repair verification, and `harbor lint --select ALL` reports **0 findings across all 17 Harbor rules** for all 6 tasks."

### Scene 3 — Live Harbor Docker `nop` & `oracle` Validation (1:30 – 2:30)
**Command to run live (inside Codespace / Docker host):**
```bash
bash scripts/run_harbor_docker_validation.sh
```
**Narration:**
> "Here is Harbor running inside isolated Linux containers with `verifier.environment_mode = "separate"`, `artifacts = ["/app/src"]`, non-root `USER agent`, and `no-network`: `nop` produces `reward = 0.0` (`0/101` F2P, 0 regressions) and `oracle` produces `reward = 1.0` (`101/101` F2P, 0 regressions), archiving all container logs in `reports/harbor_docker_logs/`."

### Scene 4 — 36-Run Blind `pass@1` / `pass@3` Evaluation (2:30 – 3:25)
**Command to run live:**
```bash
python scripts/reproduce_blind_agent_eval.py --tries 1
```
**Narration:**
> "To prove hidden-test fairness and real model separation beyond single runs, we executed 36 strict blind trajectories — 6 tasks × 3 attempts × 2 model tiers reading only `instruction.md`. `gemini-3.5-flash-lite` scored `38.9% pass@1` (`66.7% pass@3`) and went **0/3** on both Task 3 (hitting an upstream `test_chained` regression and an `AttributeError` crash) and hard Task 6, while our frontier tier solved **18/18 (100%)** with zero regressions — and every patch is reproducible in one command."

### Scene 5 — 6-Operator AST Mutation Audit & Wrap-Up (3:25 – 4:00)
**Screen:** Show `reports/VALIDATION_EVIDENCE.md` and `reports/pip_freeze.txt`.  
**Narration:**
> "Finally, our 6-operator AST mutation engine tests ~66 mutants across all 6 tasks, reporting surviving mutants transparently alongside verbatim `reports/pip_freeze.txt` package disclosures. Thank you!"
