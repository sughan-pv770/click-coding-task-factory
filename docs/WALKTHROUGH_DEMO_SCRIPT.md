# 3-Minute Screen-by-Screen Demo Video Playbook

**Team:** Team Pirates | **Team Leader:** Sughan PV  
**Track 1:** Coding Task Factory (`pallets/click` @ `8.5.1`, Harbor `v0.25.0`)  
**Target Length:** Exactly **3:00 (180 seconds)** · ~430 spoken words (~145 wpm)

---

## 0. Pre-Recording Setup (Do This 60 Seconds Before Hitting Record)

1. **Resolution & Clean Desktop:** Record at **1920×1080 (1080p)** with Windows notifications (`Do Not Disturb`) turned ON and browser bookmarks/personal tabs closed.
2. **Open Exactly 3 Windows (Alt+Tab Order):**
   - **Window 1 — PowerPoint:** Open `docs/Team_Pirates_Innodata_IDEA_SUBMISSION.pptx` starting on **Slide 1**.
   - **Window 2 — Windows Terminal / PowerShell (16pt Consolas/Cascadia font, dark theme):**
     - Open **2 tabs**, both inside `c:\Users\sughan_7002\OneDrive\Desktop\h2s` with `.venv\Scripts\Activate.ps1` already run and `cls` cleared:
       - **Tab 1 (`Live Demo`):** Used for `harbor lint` and `click-task-factory inspect`.
       - **Tab 2 (`Blind Repro`):** Ready to kick off `python scripts/reproduce_blind_agent_eval.py --tries 1 --task click-group-command-aliases`.
   - **Window 3 — VS Code (Zoom `Ctrl++` once so code is crystal-clear):** Pre-open these **4 exact tabs** in order:
     1. `tasks/click-context-middleware-and-completion/task.toml`
     2. `reports/harbor_docker_logs/click-context-middleware-and-completion/oracle/` → open the latest `verifier/report.json` (or `reports/validation_summary.json`)
     3. `reports/live_llm_proof/live_generation_summary.json`
     4. `reports/VALIDATION_EVIDENCE.md` (rendered Markdown preview or clean editor view)

> **Pro Choreography Trick (Zero Dead Air!):**  
> `reproduce_blind_agent_eval.py --tries 1 --task click-group-command-aliases` runs Click's full 2,350-test regression suite 3 times (~65 seconds total). You will launch it in **Terminal Tab 2 at `[0:55]`**, switch to VS Code to show `task.toml`, real Docker logs, and the live `--seed 42` Groq proof during **`[1:00–2:00]`**, and switch back to Terminal Tab 2 at **`[2:00]`** right as all 3 models finish grading LIVE on screen!

---

## Screen-by-Screen 3-Minute Runbook

### SCREEN 1 `[0:00 – 0:20]` — Cover & Core Promise (20 sec)
- **On Screen:** **PowerPoint Slide 1** (`Click Coding Task Factory` cover), then tap `→` at `0:12` to flash **Slide 2** (`Six orthogonal feature axes`).
- **Click/Action:** Keep cursor off the slide; smooth advance from Slide 1 to Slide 2.
- **Read Out Loud (50 words):**
  > "Hi, I'm Sughan PV from Team Pirates presenting **Click Coding Task Factory** for Innodata Track 1. Targeting `pallets/click` at pinned tag `8.5.1`, our automated Harbor `v0.25` pipeline synthesizes, packages, and audits six orthogonal coding tasks — five medium plus one hard multi-file task — with 101 hidden tests."

---

### SCREEN 2 `[0:20 – 0:55]` — Live CLI Baseline & Harbor Static Lint (35 sec)
- **On Screen:** Switch to **Terminal Tab 1 (`Live Demo`)**.
- **Copy-Paste Command 1 (runs in ~3 seconds):**
  ```powershell
  harbor lint tasks\click-context-middleware-and-completion --select ALL
  ```
- **Copy-Paste Command 2 (runs in ~25 seconds — start talking immediately while pytest runs!):**
  ```powershell
  click-task-factory inspect
  ```
- **What Appears Live:**
  - `harbor lint` exits cleanly (`0` findings across all 17 Harbor rules).
  - `click-task-factory inspect` verifies commit `cf19179e8e2f...`, passes all **2,350** upstream Click tests (`0` failures), indexes **17** Python modules, and extracts **160** OS-portable `pass_to_pass` tests.
- **Read Out Loud (85 words):**
  > "Let's run the factory live. First, `harbor lint --select ALL` validates our hard task against all 17 Harbor `v0.25` rules with zero findings — and all six tasks pass identically. Next, `click-task-factory inspect` verifies the exact 40-character base commit of Click `8.5.1`, runs the entire 2,350-test upstream suite with zero failures, and AST-scans for 160 cross-platform `pass_to_pass` assertions. At grading time, `grade.py` runs both those 160 assertions and the entire upstream suite — any single regression forces reward to zero."

---

### SCREEN 3 `[0:55 – 1:30]` — Launch Live 3-Model Blind Grading + Show Tamper-Proof Isolation (35 sec)
- **On Screen:**
  1. At `0:55`, click **Terminal Tab 2 (`Blind Repro`)** and hit Enter on this command (it takes ~65s, so let it run in the background while you talk!):
     ```powershell
     python scripts/reproduce_blind_agent_eval.py --tries 1 --task click-group-command-aliases
     ```
  2. Immediately at `1:00`, switch to **VS Code Tab 1** (`tasks/click-context-middleware-and-completion/task.toml`) and scroll slowly over `[verifier]` and `[environment]`.
  3. At `1:18`, click **VS Code Tab 2** (`reports/validation_summary.json`, highlighting `"docker_available": true` and `harbor-docker` results).
- **Read Out Loud (85 words):**
  > "Now I'll kick off live blind-eval reproduction across three models on Task 3 — Gemini Frontier, Gemini Flash-Lite, and OpenAI GPT-OSS-20B — while we inspect how Harbor isolates hidden tests. Inside `task.toml`, every package enforces `verifier.environment_mode = separate`, `artifacts = ["/app/src"]`, non-root `USER agent`, and `no-network`. Hidden tests never exist in the agent container. We executed all twelve real Docker `harbor run` trials — six `nop` scoring `0.0` and six `oracle` scoring `1.0` — passing 2,434 Linux tests in 6.2 seconds per container."

---

### SCREEN 4 `[1:30 – 2:00]` — Real Live LLM `--seed 42` Generation & Self-Repair Proof (30 sec)
- **On Screen:** Click **VS Code Tab 3** (`reports/live_llm_proof/live_generation_summary.json`). Slowly highlight:
  - `"model": "groq/openai/gpt-oss-120b"` & `"seed": 42`
  - `"slug": "click-numeric-spec-param-type"` (`+150 LOC`, `14` F2P, `17,244` tokens)
  - `"attempts"` showing Attempt 1 catching `test_light_imports` → Attempt 2 auto-repaired!
  - `"mutant_kill_rate_pct": 72.7` & `"overall_passed": false`
- **Read Out Loud (75 words):**
  > "To prove this is a real task factory and not just blueprint replay, we ran `--provider litellm --seed 42` live against `gpt-oss-120b` with all six blueprint slugs excluded. It autonomously invented `click-numeric-spec-param-type` in 17,244 tokens. On Attempt 1, pre-flight testing caught a real `test_light_imports` regression, and closed-loop self-repair fixed it automatically on Attempt 2. Then our AST mutator scored the raw LLM tests 8 of 11 — 72.7% — and auto-rejected it below our 80% bar."

---

### SCREEN 5 `[2:00 – 2:35]` — Live 3-Model Blind Results + 65/66 Mutation Audit (35 sec)
- **On Screen:**
  1. At `2:00`, switch back to **Terminal Tab 2 (`Blind Repro`)** — ALL 3 rows are now printed live! Hover over the 3 lines:
     ```text
     gemini-4-hydrogen-tiered-xhigh   | click-group-command-aliases | 1 | 1.00 | 14/14 | 0
     gemini-3.5-flash-lite            | click-group-command-aliases | 1 | 0.00 | 14/14 | 1
     groq/openai/gpt-oss-20b          | click-group-command-aliases | 1 | 0.00 |  0/14 | 0
     SUCCESS: All 3 blind-agent trajectories reproduced identically.
     ```
  2. At `2:20`, switch to **VS Code Tab 4** (`reports/VALIDATION_EVIDENCE.md`) and scroll briefly past the 42-run summary & `65/66 (98.5%)` mutation matrix.
- **Read Out Loud (85 words):**
  > "Switching back to the terminal, all three models just finished live grading on Task 3: Frontier solved 14 of 14 with zero regressions for `1.00`; Flash-Lite passed all 14 feature tests but broke one upstream shell-completion test so our zero-tolerance gate dropped its reward to `0.00`; and OpenAI GPT-OSS-20B wrote a real diff scoring `0/14`. Across all 42 blind runs — 2 model families — non-empty solve rates separate `0/6`, `7/9`, and `18/18`, while our 6-operator mutator kills 65 of 66 mutants with zero feature test gaps."

---

### SCREEN 6 `[2:35 – 3:00]` — Honest Caveats, Reproducibility & Close (25 sec)
- **On Screen:** Switch back to **PowerPoint Slide 7** (`Live LLM proof & Judge commands`) for 12 seconds, then tap `→` to **Slide 8** (`Thank you`).
- **Read Out Loud (50 words):**
  > "We state every caveat openly: Frontier hits a 100% ceiling across all six tasks, so upper-end Task 6 hardness still needs harder benchmarks, and half of Flash-Lite's failures were empty harness patches. Every container log, live LLM artifact, 42 blind patches, and `pip_freeze.txt` are public on GitHub and reproducible in one command. Thank you!"

---

## Quick Post-Recording Checklist (3 Minutes)

1. Record using **Windows Snipping Tool (Video)**, **OBS Studio**, or **Clipchamp** at `1080p / 30fps` (clear mic, quiet room).
2. Upload to **YouTube (Unlisted)** or **Google Drive (`Anyone with the link can view`)**.
3. Open `scripts/build_pitch_deck.py`, replace the two `[Paste 3-Min Demo Walkthrough URL...]` strings (Slide 1 & Slide 8) with your real video link, and run:
   ```powershell
   .\.venv\Scripts\python.exe scripts\build_pitch_deck.py
   ```
   *(Or paste the URL back into chat and let the assistant update both `.pptx` copies & push!)*
4. Upload `Team_Pirates_Innodata_IDEA_SUBMISSION.pptx` (or exported PDF) + GitHub URL + Video URL to Hack2skill before **`06/12/2026 11:55 PM IST`**.
