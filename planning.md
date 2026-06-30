# Planning: Provenance Guard

## Architecture

The system is a Flask backend that accepts content submissions, runs a multi‑signal detection pipeline, produces a confidence score and a plain‑language transparency label, and logs everything. An appeals workflow allows creators to contest decisions. Rate limiting protects the endpoint, and an audit log maintains a structured history.

**Submission Flow:**  
`POST /submit` → validate → generate content_id → run signal A (Groq), signal B (stylometric), signal C (perplexity) → combine scores → generate label → log to SQLite → return JSON.

**Appeal Flow:**  
`POST /appeal` with content_id + reasoning → update log entry status to "under_review" and store reasoning → return confirmation.

## Detection Signals

1. **Groq LLM (semantic/stylistic)** – asks the model to judge if the text reads human or AI. Captures overall coherence and phrasing patterns. Misses: very short texts where context is minimal; the model may over‑rely on surface features.

2. **Stylometric Heuristics (structural)** – measures sentence length variance, type‑token ratio, and punctuation density. Captures statistical regularities: AI text tends to be more uniform. Misses: highly formal human writing (e.g., academic papers) can mimic AI patterns, and poetry with repetitive structures may be misclassified.

3. **Perplexity Estimate (repetition/entropy)** – computes repetition rate and word‑length variance. Captures monotonicity; AI often repeats words and has uniform word lengths. Misses: texts with intentional repetition (e.g., rhetorical devices) may be penalised.

## Uncertainty Representation & Confidence Scoring

- Confidence is a weighted average of the three signals (weights: 0.4, 0.4, 0.2). The result is clamped to [0,1].
- Thresholds:
  - `>= 0.7` → **high‑confidence AI**
  - `<= 0.3` → **high‑confidence human**
  - `0.3 < x < 0.7` → **uncertain**
- This design ensures that borderline cases receive a label that acknowledges uncertainty, rather than forcing a binary decision.

## Transparency Labels (exact text)

| Confidence Range | Attribution | Label Text |
|------------------|-------------|------------|
| ≥ 0.7            | likely_ai   | "This content appears to be AI‑generated. We are highly confident in this assessment." |
| 0.3 – 0.7        | uncertain   | "We could not determine if this content was written by a human or AI. This is a low‑confidence classification." |
| ≤ 0.3            | likely_human| "This content appears to be human‑written. We are highly confident in this assessment." |

For **verified human** creators (after passing a verification step), the label becomes:  
"Verified Human – This content was written by a human creator who has completed our verification process."

## Appeals Workflow

- Any creator (identified by `creator_id`) can appeal a classification by sending `POST /appeal` with `content_id` and `creator_reasoning`.
- The system updates the corresponding audit‑log entry: `status` becomes `"under_review"` and `appeal_reasoning` stores the reasoning.
- No automatic re‑classification; a human reviewer would later investigate. The appeal is visible in the audit log.

## Anticipated Edge Cases

1. **Very short texts** – e.g., "Hello world!" – lack sufficient statistical signal; stylometric and perplexity scores become unreliable. The system will default to 0.5 for signal B/C, leading to an "uncertain" label unless the LLM gives a strong signal. This is acceptable because short texts are ambiguous.

2. **Poetry with heavy repetition** – e.g., a poem with repeated phrases. Stylometric and perplexity scores may flag it as AI‑like due to low variance, while the LLM might correctly detect human intent. The ensemble weighting (0.4/0.4/0.2) gives more weight to the LLM, reducing false positives.

## AI Tool Plan

- **Milestone 3 (submission + first signal):** Provide detection signals section + diagram; ask AI to generate Flask skeleton and Groq signal function. Verify with sample inputs.
- **Milestone 4 (second signal + confidence):** Provide detection signals + uncertainty representation + diagram; ask for stylometric function and scoring logic. Test with 4 deliberately chosen inputs.
- **Milestone 5 (production layer):** Provide label variants + appeals workflow + diagram; ask for label generation and `/appeal` endpoint. Verify all three labels are reachable and appeal updates status.