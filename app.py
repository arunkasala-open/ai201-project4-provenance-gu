"""Provenance Guard — Flask API.

Milestone 3 scope:
  POST /submit  -> validate, run Signal 1 (Groq LLM), score, label, audit-log, respond
  GET  /log     -> read back the structured audit log (>=3 entries for the rubric)
  GET  /health  -> liveness check

Rate limiting (Flask-Limiter) and the SQLite audit log are wired in now.
Signal 2 + fusion arrive in M4; POST /appeal arrives in M5.
"""

import uuid

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

import detection
from audit_log import (
    get_content,
    init_db,
    log_event,
    mark_under_review,
    read_log,
    upsert_content,
)

load_dotenv()

app = Flask(__name__)
init_db()


def _creator_key() -> str:
    """Rate-limit key: per creator_id (falls back to client IP if absent)."""
    data = request.get_json(silent=True) or {}
    return data.get("creator_id") or get_remote_address()


limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)


# --- Endpoints --------------------------------------------------------------

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per hour;30 per day", key_func=_creator_key)   # per-creator
@limiter.limit("100 per hour", key_func=lambda: "global:submit")  # global cost guard
def submit():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    creator_id = data.get("creator_id")

    # --- validation (planning.md §4 error contracts) ---
    if not creator_id or not isinstance(creator_id, str):
        return jsonify({"error": "creator_id is required."}), 400
    if not text:
        return jsonify({"error": "text is required and must be non-empty."}), 400
    # NOTE: the ~150-word minimum (planning.md §8) activates with the stylometric
    # signal in M4; the LLM-only M3 pipeline tolerates short text.

    content_id = "c_" + uuid.uuid4().hex[:8]

    # --- Signal 2: stylometry (always available, pure Python) ---
    style = detection.classify_stylometry(text)

    # --- Signal 1: LLM (degrade gracefully to stylometry-only if unavailable) ---
    try:
        llm = detection.classify_llm(text)
        p_llm = llm["p_ai"]
    except detection.GroqUnavailable:
        llm = None
        p_llm = None

    # --- fusion / confidence scoring (planning.md §5) ---
    fused = detection.fuse(p_llm, style["p_ai"])
    attribution = fused["attribution"]
    confidence = fused["confidence"]
    p_ai_combined = fused["p_ai_combined"]
    label = detection.build_label(attribution)
    status = "classified"

    pipeline = "stylometry-only (LLM unavailable)" if fused["degraded"] else "llm + stylometry"

    # --- record current content state (the appeal workflow reads/updates this) ---
    upsert_content({
        "content_id": content_id,
        "creator_id": creator_id,
        "status": status,
        "attribution": attribution,
        "confidence": confidence,
        "p_ai_combined": p_ai_combined,
    })

    # --- audit log (both individual scores + combined) ---
    log_event({
        "event_type": "classification",
        "content_id": content_id,
        "creator_id": creator_id,
        "attribution": attribution,
        "confidence": confidence,
        "llm_score": p_llm,
        "style_score": style["p_ai"],
        "p_ai_combined": p_ai_combined,
        "label_variant": label["variant"],
        "status": status,
        "signals": {"llm": llm, "stylometric": style},
        "detail": {
            "rationale": llm.get("rationale") if llm else None,
            "signals_disagree": fused["signals_disagree"],
            "degraded": fused["degraded"],
            "low_reliability": style["low_reliability"],
            "pipeline": pipeline,
        },
    })

    # --- response (planning.md §4 contract) ---
    return jsonify({
        "content_id": content_id,
        "attribution": attribution,
        "confidence": confidence,
        "p_ai": p_ai_combined,
        "label": label,
        "signals": {"llm": llm, "stylometric": style},
        "signals_disagree": fused["signals_disagree"],
        "status": status,
        "pipeline": pipeline,
    })


@app.route("/appeal", methods=["POST"])
@limiter.limit("5 per hour", key_func=_creator_key)
def appeal():
    data = request.get_json(silent=True) or {}
    content_id = data.get("content_id")
    reasoning = data.get("creator_reasoning") or data.get("reason")
    creator_id = data.get("creator_id")  # optional; if given, ownership is enforced

    if not content_id:
        return jsonify({"error": "content_id is required."}), 400
    if not reasoning or not str(reasoning).strip():
        return jsonify({"error": "creator_reasoning is required."}), 400

    content = get_content(content_id)
    if not content:
        return jsonify({"error": f"Unknown content_id: {content_id}"}), 404
    if creator_id and content["creator_id"] != creator_id:
        return jsonify({"error": "Only the original creator may appeal this content."}), 403
    if content["status"] == "under_review":
        return jsonify({"error": "An appeal is already under review for this content.",
                        "content_id": content_id, "status": "under_review"}), 409

    # --- update status + log the appeal alongside the original decision ---
    mark_under_review(content_id)
    appeal_id = "a_" + uuid.uuid4().hex[:8]
    log_event({
        "event_type": "appeal",
        "content_id": content_id,
        "creator_id": creator_id or content["creator_id"],
        "attribution": content["attribution"],          # original verdict, for context
        "confidence": content["confidence"],
        "p_ai_combined": content["p_ai_combined"],
        "status": "under_review",
        "detail": {
            "appeal_id": appeal_id,
            "appeal_reasoning": reasoning,
            "links_to_classification": content_id,
            "original_attribution": content["attribution"],
            "original_confidence": content["confidence"],
        },
    })

    return jsonify({
        "content_id": content_id,
        "appeal_id": appeal_id,
        "status": "under_review",
        "appeal_reasoning": reasoning,
        "message": "Your appeal was received and the content is now under review.",
    })


@app.route("/log", methods=["GET"])
@limiter.limit("60 per minute")
def view_log():
    limit = request.args.get("limit", default=20, type=int)
    content_id = request.args.get("content_id", default=None, type=str)
    return jsonify({"entries": read_log(limit=limit, content_id=content_id)})


# --- JSON error handlers ----------------------------------------------------

@app.errorhandler(429)
def ratelimit_handler(e):
    return jsonify({"error": "Rate limit exceeded.", "detail": str(e.description)}), 429


@app.errorhandler(404)
def not_found_handler(e):
    return jsonify({"error": "Not found."}), 404


if __name__ == "__main__":
    app.run(port=5000, debug=True)
