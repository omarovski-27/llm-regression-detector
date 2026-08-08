# LLM Regression Detector

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![OpenAI](https://img.shields.io/badge/OpenAI-API-412991.svg)](https://platform.openai.com/)
[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF.svg)](.github/workflows/eval.yml)

**Catch quality regressions in LLM features before they ship.**

A lightweight, CI-friendly toolkit that re-runs your LLM feature against a golden dataset whenever prompts or models change — scoring outputs, comparing to a baseline, and failing the build when quality drops.

---

## The problem

Traditional unit tests don't work well for LLMs. A prompt tweak or model upgrade can silently:

- mis-route support tickets  
- degrade summary quality  
- flip edge cases that used to pass  

Teams need something closer to **regression testing for AI**: fixed inputs, expected labels, scored outputs, and a baseline to compare against.

## Key features

| Feature | Description |
| --- | --- |
| **Golden dataset eval** | Run a versioned set of labeled cases end-to-end |
| **Category accuracy** | Exact-match scoring for structured labels |
| **Summary quality (1–5)** | Optional LLM-as-judge scoring vs reference summaries |
| **Baseline comparison** | Detect accuracy drops, score drops, and newly failing cases |
| **JSON reports** | Timestamped artifacts under `reports/` |
| **CI ready** | GitHub Actions workflow with accuracy gates |

**Latest local run (prompt v1 / gpt-4o-mini):** 100% category accuracy · avg summary score **4.47 / 5**

## Architecture

```
┌──────────────┐     ┌─────────────────┐     ┌──────────────────┐
│ Prompt vN    │────▶│ Feature under   │────▶│ Eval runner      │
│ + model      │     │ test (classify) │     │ category + judge │
└──────────────┘     └─────────────────┘     └────────┬─────────┘
                                                      │
                     ┌─────────────────┐              │
                     │ Golden dataset  │──────────────┤
                     │ data/golden/    │              │
                     └─────────────────┘              ▼
                                           ┌──────────────────┐
                                           │ Report + baseline│
                                           │ regression check │
                                           └──────────────────┘
```

## Quick start

**Requirements:** Python 3.11+, OpenAI API key

```bash
git clone https://github.com/omarovski-27/llm-regression-detector.git
cd llm-regression-detector

python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -e .
cp .env.example .env   # then set OPENAI_API_KEY
```

### Run evaluation

```bash
# Full eval (category + summary judge) — ~2 API calls per case
python -m llm_regression_detector.eval.runner

# Or after install:
llm-eval
```

### Save a baseline

```bash
python -m llm_regression_detector.eval.runner --save-baseline
# → baselines/v1_baseline.json
```

### CI-style run (cheaper)

```bash
python -m llm_regression_detector.eval.runner \
  --no-summary-score \
  --min-category-accuracy 90
```

## How regression detection works

1. **Evaluate** each golden case with the current prompt/model.  
2. **Score** category (exact match) and optionally summary quality (LLM judge, 1–5).  
3. **Save** a full JSON report under `reports/eval_<timestamp>.json`.  
4. **Compare** to `baselines/<prompt_version>_baseline.json` when present:
   - category accuracy drop  
   - average summary score drop  
   - cases that were correct before and are wrong now  
5. **Exit non-zero** if accuracy is below the threshold or regressions are found.

## Limitations

- The golden dataset has **15** cases. The smallest change in category accuracy you can measure is **100/15 ≈ 6.7 percentage points** (one case). A jump from 100% to 93.3% is one flip; there is nothing between those values.
- Thresholds finer than that resolution are not meaningful at this size. Setting a gate at 97%, for example, does not distinguish any outcome the suite can actually produce.
- **Default CLI threshold (93) and CI threshold (90) are behaviourally equivalent at N=15.** Possible category accuracies jump in steps of one case (…, 86.7%, 93.3%, 100%). Nothing lands between 86.7% and 93.3%, so both gates **pass at 0–1 wrong** and **fail at 2+ wrong**. The two numbers only diverge once the golden set grows (for example at N=35, one/two/three misses are 97.1% / 94.3% / 91.4%). Prefer thinking in “how many cases may fail” until N is larger.
- LLM outputs are non-deterministic even at temperature 0. One case flipping between runs can be noise rather than a real regression. Treat single-case swings cautiously; repeated or multi-case drops are stronger signals.

## Project structure

```
llm-regression-detector/
├── src/llm_regression_detector/
│   ├── feature/classifier.py    # LLM feature under test
│   ├── prompts/
│   │   ├── v1.yaml              # Versioned system prompt + few-shots
│   │   └── v1_degraded.yaml     # Sandbox copy for regression demos
│   ├── models/schemas.py        # Pydantic models
│   └── eval/
│       ├── runner.py            # CLI orchestration
│       ├── scoring.py           # LLM-as-judge summaries
│       ├── reporting.py         # JSON report / baseline I/O
│       └── regression.py        # Baseline comparison
├── data/golden/v1.json          # 15 hand-labeled cases
├── baselines/v1_baseline.json   # Committed quality baseline
├── scripts/demo_regression.py   # Prove-it demo vs baseline
├── DECISIONS.md                 # Decision log template
├── reports/                     # Local run artifacts (gitignored)
├── .github/workflows/eval.yml   # CI evaluation gate
└── pyproject.toml
```

## Example output

```
============================================================
LLM Regression Detector — Evaluation Report
============================================================
Prompt version : v1
Model          : gpt-4o-mini
------------------------------------------------------------
Total cases           : 15
Correct categories    : 15
Category accuracy     : 100.0%
Average summary score : 4.467 / 5  (15 scored)
------------------------------------------------------------
Category failures: none
------------------------------------------------------------
Baseline comparison : OK — no regressions detected
  Accuracy : 100.0% → 100.0% (Δ +0.0 pp)
  Summary  : 4.467 → 4.467 (Δ +0.0)
============================================================
Result: PASS (accuracy 100.0% >= 100.0%, no regressions)
```

## Proving it works

This section is the **evidence slot** for a real regression demo.  
**Status: waiting for a live demo run** — paste real terminal output below after you run the commands. Do not invent numbers.

### What is already degraded

`src/llm_regression_detector/prompts/v1_degraded.yaml` is **not** the same as `v1.yaml`. It deliberately:

- Sets `version: "v1_degraded"`
- **Narrows** billing / technical / account to “clearly only / confirmed only” cases
- Adds a strong wrong default: **“When in doubt, classify as general”** (and prefer general on multi-topic or uncertain mail)
- Replaces few-shots with a single **general**-leaning mixed example

That is the kind of “reduce mis-routing / when unsure use general” edit someone might make without thinking. The good prompt remains `prompts/v1.yaml`. The committed baseline is still from **v1** at `baselines/v1_baseline.json`.

### How to run the demo

1. Baseline on disk: `baselines/v1_baseline.json` (known-good **v1** run, 15/15).
2. Degraded prompt on disk: `prompts/v1_degraded.yaml` (as above).
3. Run (category-only, **always** compares to the v1 baseline):

```bash
python scripts/demo_regression.py
```

Equivalent:

```bash
python -m llm_regression_detector.eval.runner \
  --prompt-version v1_degraded \
  --baseline baselines/v1_baseline.json \
  --no-summary-score \
  --min-category-accuracy 90
```

4. On a real degradation you should see a **non-zero exit**, lower accuracy, and/or `*** REGRESSIONS DETECTED ***`. Then paste the evidence below.

### Evidence (paste real results only)

**What changed in the degraded prompt:**

```
version → v1_degraded; categories narrowed to "clearly only X"; rules force
"when in doubt → general" and multi-topic → general; few-shot is one mixed
general example (no billing/technical/account demos).
```

**Accuracy delta (paste after run):**

```
<!-- WAITING FOR DEMO RUN: e.g. 100% → X% (Δ −Y pp, Z cases flipped) -->
```

**BEFORE (baseline run output):**

```
<!-- WAITING FOR DEMO RUN: paste known-good / baseline snapshot or prior v1 report -->
```

**AFTER (degraded run output):**

```
<!-- WAITING FOR DEMO RUN: paste full output of python scripts/demo_regression.py -->
```

**Red CI screenshot:**

```
<!-- WAITING FOR DEMO RUN: paste or link red GitHub Actions check if you push degradation on a branch that runs CI against a broken prompt -->
```

## GitHub Actions

Workflow: [`.github/workflows/eval.yml`](.github/workflows/eval.yml)

- Triggers on **push** and **pull_request** to `main`  
- Python **3.11**, installs the package, runs category-only eval  
- Fails if category accuracy **&lt; 90%** or **regressions** vs committed baseline  

**Required secret:** `OPENAI_API_KEY`  
Repo → Settings → Secrets and variables → Actions → New repository secret

## CLI reference

| Flag | Purpose |
| --- | --- |
| `--prompt-version VERSION` | Load `prompts/<VERSION>.yaml` (e.g. `v1_degraded`) |
| `--save-baseline` | Write `baselines/<version>_baseline.json` |
| `--no-summary-score` | Category scoring only (fewer API calls) |
| `--min-category-accuracy PCT` | Pass threshold (default `93`, CI uses `90`) |
| `--baseline PATH` | Override baseline file |
| `--judge-model NAME` | Model for summary judging |

## Roadmap

- [x] Classifier + versioned prompts  
- [x] Golden dataset + category eval  
- [x] Summary LLM-as-judge  
- [x] Baselines + regression detection  
- [x] JSON reports + GitHub Actions  
- [ ] HTML report dashboard  
- [ ] Multi-feature / multi-prompt suites  
- [ ] Cost and latency tracking  
- [ ] Pluggable judges (local embeddings, custom metrics)  

## License

MIT — see [LICENSE](LICENSE).
