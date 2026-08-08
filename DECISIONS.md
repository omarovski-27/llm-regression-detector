# Decision log

Template for recording design choices. Fill in **Options**, **Decision**, **Reasoning**, and **How I'd revisit** yourself. **Context** describes what the code does today — not why it is right.

Each entry uses:

- **Context** — factual description of current behaviour
- **Options considered** — *(fill in)*
- **Decision** — *(fill in)*
- **Reasoning** — *(fill in)*
- **How I'd revisit it** — *(fill in)*

---

## 1. Why exact-match scoring for category

**Context:**  
Category scoring compares `predicted_category` to `expected_category` with Python equality (`==`). A case is correct only on an exact string match among the four labels (`billing`, `technical`, `account`, `general`). There is no partial credit, no synonym map, and no secondary label. Summary text is not used in the category metric.

**Options considered:**  
*(empty)*

**Decision:**  
*(empty)*

**Reasoning:**  
*(empty)*

**How I'd revisit it:**  
*(empty)*

---

## 2. Why LLM-as-judge for summaries, and what makes the judge trustworthy

**Context:**  
When summary scoring is enabled, `eval/scoring.py` calls an OpenAI chat model (default `gpt-4o-mini`) with a fixed system prompt and structured output (`SummaryJudgment`: integer score 1–5 plus rationale). The judge sees only the expected and predicted summary strings. Temperature is 0.0. Summary scoring is optional (`--no-summary-score` skips it). Average summary score is the mean of non-null case scores. The judge model is separate from (but currently the same default name as) the feature model setting in the prompt YAML.

**Options considered:**  
*(empty)*

**Decision:**  
*(empty)*

**Reasoning:**  
*(empty)*

**How I'd revisit it:**  
*(empty)*

---

## 3. Why this accuracy threshold

**Context:**  
The CLI flag `--min-category-accuracy` defaults to **93**. A run fails if `category_accuracy_pct` is strictly below that value. The GitHub Actions workflow does not use the default; it passes `--min-category-accuracy 90` explicitly. A run can also fail if baseline comparison reports `has_regression`, independent of the accuracy threshold. The golden set size used for accuracy is the number of cases in the loaded JSON (currently 15).

**Options considered:**  
*(empty)*

**Decision:**  
*(empty)*

**Reasoning:**  
*(empty)*

**How I'd revisit it:**  
*(empty)*

---

## 4. Why this golden dataset size, and what it costs me

**Context:**  
`data/golden/v1.json` holds **15** labeled cases. A full local run with summary judging issues about two API calls per case (classify + judge), on the order of **30** calls. A CI-style run with `--no-summary-score` issues about **15** classify calls. Category accuracy moves in steps of **100/15 ≈ 6.67** percentage points per case. The committed baseline `baselines/v1_baseline.json` was produced from this same 15-case set.

**Options considered:**  
*(empty)*

**Decision:**  
*(empty)*

**Reasoning:**  
*(empty)*

**How I'd revisit it:**  
*(empty)*

---

## 5. Why gpt-4o-mini as the feature model

**Context:**  
`prompts/v1.yaml` sets `model_name: "gpt-4o-mini"` and `temperature: 0.0`. The classifier passes that model name into the OpenAI structured-output parse API. The default judge model in code is also `gpt-4o-mini` (`DEFAULT_JUDGE_MODEL` in `scoring.py`), overridable via `--judge-model`. There is no multi-model matrix or model pin outside the prompt YAML / CLI flags.

**Options considered:**  
*(empty)*

**Decision:**  
*(empty)*

**Reasoning:**  
*(empty)*

**How I'd revisit it:**  
*(empty)*

---

## 6. What counts as a regression versus noise

**Context:**  
`eval/regression.py` sets `has_regression` if any of the following hold versus the loaded baseline: (1) category accuracy decreases, (2) average summary score decreases when both runs have a non-null average, (3) at least one case was `category_correct` in the baseline and is not in the current run (or is missing). There is no statistical test, no multi-run vote, and no minimum delta beyond “any drop” (thresholds for drop magnitude default to 0). Single-case flips therefore can flag a regression. The README Limitations section notes non-determinism and resolution limits separately from this code path.

**Options considered:**  
*(empty)*

**Decision:**  
*(empty)*

**Reasoning:**  
*(empty)*

**How I'd revisit it:**  
*(empty)*

---

## 7. When the golden dataset goes stale, and how I'd know

**Context:**  
The golden file is static JSON under `data/golden/`. Nothing in the runner measures staleness (no age check, no production traffic sampling, no drift detector). Evaluation always scores against whatever cases are in the file at run time. Prompt and product behaviour can change independently of that file. CI and local runs will keep passing or failing against current labels without signalling that the labels no longer match real support traffic.

**Options considered:**  
*(empty)*

**Decision:**  
*(empty)*

**Reasoning:**  
*(empty)*

**How I'd revisit it:**  
*(empty)*
