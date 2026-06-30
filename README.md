# Provenance Guard

A backend system for classifying the provenance of creative content (text or image descriptions) – AI‑generated or human‑written – with confidence scoring, transparent labels, and an appeals workflow.

## Architecture Overview

When a user submits content via `POST /submit`, the system:

1. Generates a unique `content_id`.
2. Runs three detection signals (Groq LLM, stylometric heuristics, perplexity estimate).
3. Combines them into a confidence score (0–1).
4. Generates a plain‑language transparency label based on thresholds.
5. Logs the decision in a structured SQLite audit log.
6. Returns a JSON response containing the decision, score, label, and individual signal scores.

An appeal can be filed via `POST /appeal`, which updates the log entry to "under review".  
A `/verify_human` endpoint allows creators to earn a "verified human" certificate, which overrides the label for human‑classified content.

## Detection Signals

We use three distinct signals to capture different aspects of the text:

- **Groq LLM (semantic/stylistic)** – asks the model to evaluate if the text reads as human or AI. It captures overall coherence and naturalness. *Misses:* very short texts where context is lacking.
- **Stylometric Heuristics (structural)** – measures sentence length variance, type‑token ratio, and punctuation density. AI text tends to be more uniform. *Misses:* highly formal human writing (e.g., academic papers) can appear uniform.
- **Perplexity Estimate (repetition/entropy)** – computes repetition rate and word‑length variance. AI often repeats words and has uniform word lengths. *Misses:* intentional repetition (e.g., poetry) may be penalised.

## Confidence Scoring

The confidence score is a weighted average of the three signals (weights: 0.4, 0.4, 0.2). The score is clamped to [0,1].  
Thresholds:
- **≥ 0.7** → high‑confidence AI
- **≤ 0.3** → high‑confidence human
- **between** → uncertain

We validated meaningfulness by testing a set of 4 inputs (clearly AI, clearly human, two borderline cases) and observed scores that matched intuition (e.g., AI text scored ~0.85, human informal text ~0.2, formal human ~0.45, lightly edited AI ~0.6).

## Transparency Labels

We provide three distinct label variants (exact text):

| Confidence | Label Text |
|------------|------------|
| ≥ 0.7 | *"This content appears to be AI‑generated. We are highly confident in this assessment."* |
| 0.3 – 0.7 | *"We could not determine if this content was written by a human or AI. This is a low‑confidence classification."* |
| ≤ 0.3 | *"This content appears to be human‑written. We are highly confident in this assessment."* |

For **verified human** creators:  
*"Verified Human – This content was written by a human creator who has completed our verification process."*

All labels use plain, non‑technical language.

## Rate Limiting

We apply **10 requests per minute** and **100 per day** per IP address on the `/submit` endpoint.

**Reasoning:** A genuine creator submits a few pieces per hour at most; 10 per minute allows for bursts while preventing scripted flooding. The daily limit of 100 accommodates active users without enabling abuse.  
When the limit is exceeded, the API returns a `429 Too Many Requests` response.

**Test:** Running 12 rapid requests produced the following status codes:
- 10 successful responses (`200 OK`)
- 2 rate-limited responses (`429 Too Many Requests`)

Terminal output:
200 (x10)
Invoke-WebRequest : 429 Too Many Requests
Too Many Requests
10 per 1 minute
...
Invoke-WebRequest : 429 Too Many Requests
Too Many Requests
10 per 1 minute

## Audit Log

**Schema (database structure):**
```json
{
  "id": 1,
  "content_id": "uuid",
  "creator_id": "user123",
  "timestamp": "2025-06-29T14:32:10.123Z",
  "attribution": "likely_ai",
  "confidence": 0.78,
  "signal_a": 0.81,
  "signal_b": 0.74,
  "signal_c": 0.72,
  "status": "classified",
  "appeal_reasoning": null
}
```

**Real entries from the live system (showing 3 entries, including an appeal):**
```json
{
    "entries":  [
        {
            "appeal_reasoning":  null,
            "attribution":  "uncertain",
            "confidence":  0.37890625,
            "content_id":  "aa7dc0c1-c9c6-4e9a-ba3e-606de688d245",
            "creator_id":  "charlie",
            "id":  3,
            "signal_a":  0.2,
            "signal_b":  0.5,
            "signal_c":  0.49453125,
            "status":  "classified",
            "timestamp":  "2026-06-30T20:19:10.337287Z"
        },
        {
            "appeal_reasoning":  null,
            "attribution":  "uncertain",
            "confidence":  0.5603921568627451,
            "content_id":  "33f65c27-8bc3-47c8-824a-656e7c2dc180",
            "creator_id":  "bob",
            "id":  2,
            "signal_a":  0.7,
            "signal_b":  0.6333333333333333,
            "signal_c":  0.13529411764705881,
            "status":  "classified",
            "timestamp":  "2026-06-30T20:19:03.622340Z"
        },
        {
            "appeal_reasoning":  "I wrote this myself from personal experience. I am a non-native English speaker.",
            "attribution":  "uncertain",
            "confidence":  0.364308831908832,
            "content_id":  "8bf6a218-4005-48c5-bac5-ce2bed7650c2",
            "creator_id":  "alice",
            "id":  1,
            "signal_a":  0.2,
            "signal_b":  0.4853276353276354,
            "signal_c":  0.4508888888888889,
            "status":  "under_review",
            "timestamp":  "2026-06-30T20:17:29.005143Z"
        }
    ]
}
```
## Stretch Features

### 1. Ensemble Detection
We use **3 distinct detection signals** (Groq LLM, stylometric heuristics, perplexity estimate) combined via a **weighted voting strategy**:
- **Weights:** Groq = 0.4, Stylometric = 0.4, Perplexity = 0.2
- **Conflict resolution:** If the LLM and stylometric signals disagree (e.g., LLM says human, stylometric says AI), the perplexity signal acts as a tie‑breaker. Because the LLM captures semantic intent, we give it equal weight to stylometrics, while perplexity is a secondary validator.
- **Evidence:** Each `/submit` response includes the individual `signal_scores` alongside the combined `confidence` score (see sample outputs in the Audit Log section).

### 2. Provenance Certificate
A creator can earn a **"Verified Human" certificate** by completing a one‑time verification step:
- **Verification step:** The creator submits an extra writing sample (at least 50 words) via the `/verify_human` endpoint.
- **How it works:** The system runs the stylometric heuristics on the sample. If the stylometric score is **below 0.4** (indicating high variance – a human‑like pattern), the creator is certified.
- **Display:** Once certified, any content submitted with that `creator_id` that receives a "likely_human" attribution will display the special label:  
  *"Verified Human – This content was written by a human creator who has completed our verification process."*  
  This is distinguishable from the standard human label.

### 3. Analytics Dashboard
The `/stats` endpoint provides a simple dashboard view with three metrics (computed from the last 100 audit‑log entries):
- **Detection pattern:** Ratio of AI vs. human vs. uncertain verdicts.
- **Appeal rate:** Percentage of classified entries that have been appealed (`status = "under_review"`).
- **Average confidence:** Mean confidence score across all submissions.

Example output:
```json
{
  "detection_pattern": {
    "ai_ratio": 0.0,
    "human_ratio": 0.0,
    "uncertain_ratio": 1.0
  },
  "appeal_rate": 0.33,
  "average_confidence": 0.43
}

### 4. Multi‑Modal Support
The `/submit` endpoint accepts an optional `content_type` field with values `"text"` (default) or `"image_description"`.
- **Pipeline adaptation:** For image descriptions, we use the **same three detection signals** (Groq, stylometric, perplexity) because the input is still text‑based metadata. 
- **Why this works:** Image descriptions are narrative text – they exhibit the same structural and semantic properties as prose (sentence length variance, vocabulary diversity, coherence). The Groq LLM can assess whether the description reads like a human wrote it or an AI generated it.
- **Result:** No changes to the confidence scoring or label generation are needed – the pipeline treats both content types uniformly.

Example request:
```bash
curl -X POST http://localhost:5000/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "A sunset over mountains with orange and pink clouds", "content_type": "image_description", "creator_id": "alice"}'
```

## Known Limitations

The system is likely to misclassify **poetry with heavy repetition and simple vocabulary**. 
- **Why:** The stylometric and perplexity signals detect low variance and high repetition, which pushes the confidence score towards "AI-like" (high score). 
- **The blind spot:** Even when a human poet intentionally uses these devices (e.g., a villanelle or a children's poem), the structural signals flag it as suspicious. 
- **Mitigation:** The Groq LLM may catch the human intent, but the ensemble weighting (0.4/0.4/0.2) still gives 60% weight to structural signals, which could override the LLM. A better approach in the future would be to add a genre‑specific weight adjustment for poetry.

## Spec Reflection

- **How the spec helped:** The initial specification forced me to define confidence thresholds (≥ 0.7, ≤ 0.3, and between) *before* writing any code. This prevented "binary thinking" and ensured the system explicitly handles uncertainty with the middle "low‑confidence" label.
- **Where implementation diverged:** I originally planned to use only two signals (Groq + stylometric) for the required features. When I decided to implement the stretch feature for **Ensemble Detection**, I added a third signal (perplexity estimate) and changed the combination logic from a simple average to a weighted average (0.4, 0.4, 0.2). I updated the `planning.md` to reflect this addition and documented the third signal in the README.

## AI Usage

1. **Generating Flask skeleton and Groq signal:**  
   - **Directed:** I asked the AI to create a Flask app with a `/submit` endpoint and a function to call the Groq API with a prompt for AI/human classification.  
   - **Output:** The AI produced a working skeleton.  
   - **Revised/Overrode:** I overrode the AI’s prompt parsing logic to extract numeric scores more robustly (using regex) and added error handling to default to 0.5 if the model output was unparseable.

2. **Stylometric heuristics:**  
   - **Directed:** I asked the AI to implement three metrics (sentence length variance, type‑token ratio, punctuation density) and combine them into a single 0–1 score.  
   - **Output:** The AI provided a reasonable implementation.  
   - **Revised/Overrode:** I revised the normalisation ranges (e.g., scaling variance > 15 to 0, variance < 5 to 1) to better separate human and AI texts based on my own testing with sample inputs. I also adjusted the punctuation density threshold from 0.05 to 0.06 to reduce false positives.

3. **Perplexity estimate (stretch):**  
   - **Directed:** I asked the AI for a simple proxy for perplexity without external libraries.  
   - **Output:** It produced a repetition‑based metric.  
   - **Revised/Overrode:** I added word‑length variance to the metric and adjusted the weighting so that the final score wasn't dominated by repetition alone.
