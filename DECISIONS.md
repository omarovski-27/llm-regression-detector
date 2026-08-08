# Decision log

Design choices that affect how we interpret evaluation results. Each entry records
what the system does today, what we considered, and why we chose this path.

---

## 1. What counts as a regression vs noise (at N=15)

**Context:**  
The golden set has **15** cases. Category accuracy moves in steps of one case
(**≈6.7 percentage points**). The code flags a regression if category accuracy
drops vs baseline, if average summary score drops (when both runs scored
summaries), or if any case that was correct before is wrong now. There is no
statistical test and no multi-run vote. LLM outputs remain non-deterministic
even at temperature 0.

**Options considered:**  
- Treat **any** accuracy drop or single flipped case as a hard failure (current code default for baseline compare).  
- Treat **one** flipped case as noise and only fail on **two or more** wrong cases (or an accuracy drop of ≥2/15).  
- Require multiple repeated runs and fail only on stable flips.

**Decision:**  
At **N=15**, treat **one flipped case as noise** for interpretation and for the
default pass threshold (see entry 2). Treat **two or more** wrong cases, or a
clear multi-case accuracy drop vs baseline, as a real regression signal.
Document that a single flip needs a re-run before you trust it. The baseline
comparator still *reports* newly failed cases even when only one flips; humans
and CI thresholds decide how hard to fail.

**Reasoning:**  
With only 15 labels, one miss is the smallest measurable change and is also the
size of ordinary model jitter. Calling that a “regression” trains you to ignore
the tool. Two misses (86.7%) is harder to dismiss as a coin flip on the same
prompt. Multi-run voting would be more rigorous but costs more API calls; we
have not implemented it yet. When N grows, revisit this rule — “one case of
noise” is a statement about resolution, not a universal law.

**How I'd revisit it:**  
After the golden set is larger (e.g. 30+), redefine noise as a fraction of N
or a minimum absolute count backed by a second eval run. Consider failing CI
only when `newly_failed_cases >= K` rather than any accuracy delta.

---

## 2. Why the default threshold is 93 instead of 100

**Context:**  
CLI `--min-category-accuracy` defaults to **93**. CI passes **90** explicitly.
At N=15 those two numbers gate the **same** outcomes: pass on 0–1 wrong
(100% or 93.3%), fail on 2+ wrong (≤86.7%). Nothing exists between 86.7% and
93.3%. A default of **100** would fail the run on a single flipped case.

**Options considered:**  
- Default **100** (zero tolerance).  
- Default **93** (allow one miss out of 15).  
- Default **90** (same behaviour as 93 at N=15; used in CI).  
- Gate in **case counts** (“fail if wrong > 1”) instead of percentages.

**Decision:**  
Keep the CLI default at **93** (allow one miss at current N). Keep CI at **90**
for now, knowing it is behaviourally equivalent at N=15. Prefer thinking in
“at most one wrong case” rather than treating 93 and 90 as different policies.
Do **not** use 100 as the local default while the set is this small and models
are non-deterministic.

**Reasoning:**  
False alarms are expensive: they burn time and erode trust in the detector.
Missing a one-case “regression” on a 15-case toy set is cheap compared with
that. Zero tolerance (100) optimizes for fear, not signal. Expressing the gate
as a percentage is slightly misleading at this N; we still use percentages
because the CLI already does, but the README and this log state the real unit
is **cases**. When N changes, recompute the percent that means “allow K
misses” instead of keeping 93 by habit.

**How I'd revisit it:**  
Switch the public gate to `max_wrong_cases` (or document K explicitly) once we
expand the golden set. Align CLI and CI to the same K so they cannot silently
diverge after N grows.

---

## 3. Why the golden set is currently small and what that costs us

**Context:**  
`data/golden/v1.json` has **15** hand-labeled cases, mostly clear “easy”
examples. A category-only run is ~15 API calls; full judge scoring ~30. The
committed baseline was measured on this set at 100% category accuracy.

**Options considered:**  
- Stay at ~15 easy cases until the tooling is proven.  
- Immediately expand to 30–50 mixed-difficulty cases (including hard /
  multi-intent tickets).  
- Use synthetic or model-labeled cases to grow fast.

**Decision:**  
Ship and demo with a **small, human-labeled** set first so the pipeline,
baseline, and CI are real. Treat expansion (harder cases, more coverage) as
the next dataset version — not as a substitute for proving the detector works
on something we trust.

**Reasoning:**  
Label quality matters more than count for a classifier eval. Model-labeled
gold is circular. Fifteen cases were enough to wire scoring, baselines, and
reports, and cheap enough to re-run often. **Costs of staying small:**
accuracy resolution is coarse (~6.7 pp); easy cases can mask regressions on
hard ones; 100% baseline is easy to keep and can make “no regression” look
stronger than it is; we cannot claim production coverage. Those are known
limits, not surprises.

**How I'd revisit it:**  
Add a v1.1 golden file with labeled hard cases, report accuracy by difficulty,
and refresh the baseline only after labels are human-reviewed. Budget API cost
and labeling time before growing past ~50 cases.
