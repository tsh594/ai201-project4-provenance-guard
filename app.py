import os
import uuid
from flask import Flask, request, jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from dotenv import load_dotenv
load_dotenv()


from audit_log import init_db, log_entry, get_all_entries, update_appeal
from signals import signal_groq, signal_stylometric, signal_perplexity
from labels import generate_label
from certificate import verify_creator, is_certified


app = Flask(__name__)

# Rate Limiter setup
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

# Initialise database
init_db()

# ---------- Helper: combine signals ----------
def combine_signals(scores, use_ensemble=False):
    # scores: dict with 'groq', 'stylo', 'perp' (if available)
    if use_ensemble:
        # Weighted: groq 0.4, stylo 0.4, perplexity 0.2
        weights = {'groq': 0.4, 'stylo': 0.4, 'perp': 0.2}
        total = 0.0
        for k, w in weights.items():
            if k in scores:
                total += scores[k] * w
        return total
    else:
        # Default: equal weight for groq and stylo
        return (scores.get('groq', 0.5) + scores.get('stylo', 0.5)) / 2.0

# ---------- Endpoint: Submit ----------
@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    data = request.get_json()
    if not data or 'text' not in data:
        return jsonify({"error": "Missing 'text' field"}), 400
    
    text = data['text']
    creator_id = data.get('creator_id', 'anonymous')
    content_type = data.get('content_type', 'text')  # 'text' or 'image_description'

    # Generate content_id
    content_id = str(uuid.uuid4())

    # Compute signals
    groq_score = signal_groq(text)
    stylo_score = signal_stylometric(text)
    # For multi-modal, if it's an image description, we might adjust, but we use same signals.
    # For ensemble, also compute perplexity
    perp_score = signal_perplexity(text)  # even if not used for final, we store

    # Build scores dict
    scores = {'groq': groq_score, 'stylo': stylo_score, 'perp': perp_score}

    # Determine if we use ensemble (always true for this implementation to demonstrate stretch)
    use_ensemble = True  # we have 3 signals
    confidence = combine_signals(scores, use_ensemble=use_ensemble)

    # Generate label
    attribution, label_text = generate_label(confidence)

    # Check if creator is certified and if attribution is human, override label
    if is_certified(creator_id) and attribution == "likely_human":
        label_text = "Verified Human – This content was written by a human creator who has completed our verification process."

    # Log entry
    log_entry(content_id, creator_id, attribution, confidence,
              groq_score, stylo_score, perp_score, status="classified")

    # Return structured response
    response = {
        "content_id": content_id,
        "attribution": attribution,
        "confidence": confidence,
        "label": label_text,
        "signal_scores": {
            "groq": groq_score,
            "stylometric": stylo_score,
            "perplexity": perp_score
        }
    }
    return jsonify(response), 200

# ---------- Endpoint: Appeal ----------
@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.get_json()
    if not data or 'content_id' not in data or 'creator_reasoning' not in data:
        return jsonify({"error": "Missing 'content_id' or 'creator_reasoning'"}), 400
    
    content_id = data['content_id']
    reasoning = data['creator_reasoning']
    
    success = update_appeal(content_id, reasoning)
    if success:
        return jsonify({"status": "appeal recorded", "content_id": content_id}), 200
    else:
        return jsonify({"error": "Content ID not found"}), 404

# ---------- Endpoint: Audit Log ----------
@app.route("/log", methods=["GET"])
def get_log():
    entries = get_all_entries(limit=20)
    # Convert to JSON-friendly
    return jsonify({"entries": entries})

# ---------- Endpoint: Verify Human (Provenance Certificate) ----------
@app.route("/verify_human", methods=["POST"])
def verify_human():
    data = request.get_json()
    if not data or 'creator_id' not in data or 'sample_text' not in data:
        return jsonify({"error": "Missing 'creator_id' or 'sample_text'"}), 400
    
    creator_id = data['creator_id']
    sample = data['sample_text']
    success = verify_creator(creator_id, sample)
    if success:
        return jsonify({"verified": True, "message": "Creator certified as human."}), 200
    else:
        return jsonify({"verified": False, "message": "Verification failed. Please try a different sample."}), 200

# ---------- Endpoint: Analytics Dashboard ----------
@app.route("/stats", methods=["GET"])
def stats():
    entries = get_all_entries(limit=100)
    if not entries:
        return jsonify({"error": "No data"}), 404
    
    total = len(entries)
    ai_count = sum(1 for e in entries if e.get('attribution') == 'likely_ai')
    human_count = sum(1 for e in entries if e.get('attribution') == 'likely_human')
    uncertain_count = total - ai_count - human_count
    
    appeal_count = sum(1 for e in entries if e.get('status') == 'under_review')
    appeal_rate = appeal_count / total if total > 0 else 0
    
    confidences = [e.get('confidence', 0) for e in entries if e.get('confidence') is not None]
    avg_conf = sum(confidences) / len(confidences) if confidences else 0
    
    metrics = {
        "detection_pattern": {
            "ai_ratio": ai_count / total if total > 0 else 0,
            "human_ratio": human_count / total if total > 0 else 0,
            "uncertain_ratio": uncertain_count / total if total > 0 else 0
        },
        "appeal_rate": appeal_rate,
        "average_confidence": avg_conf
    }
    return jsonify(metrics)

# ---------- Run ----------
if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)