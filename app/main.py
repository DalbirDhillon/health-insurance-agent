"""
Flask + Twilio Voice app. This is the callable interface:
  POST /voice          - initial call handler (Twilio webhook, on incoming call)
  POST /voice/respond   - handles each turn (Twilio <Gather> speech result webhook)
  GET  /health          - liveness check
  GET  /admin/calls      - simple JSON view of active/completed call transcripts (debug/demo only)

Run:  python -m app.main   (then expose via ngrok and point Twilio number's
      Voice webhook at {PUBLIC_BASE_URL}/voice)
"""
import os
import logging
from flask import Flask, request, Response, jsonify
from twilio.twiml.voice_response import VoiceResponse, Gather
from dotenv import load_dotenv

from app.state import get_state, all_states, clear_state
from app.flow import handle_turn

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("main")

app = Flask(__name__)

SPEECH_TIMEOUT = "auto"
GATHER_HINTS = (
    "health insurance, premium, coverage, waiting period, pre-existing condition, "
    "sum insured, family floater, senior citizen, diabetes, hypertension, human agent, "
    "speak to someone, not interested, yes, no"
)


def build_gather_response(prompt_text: str, action_url: str = "/voice/respond") -> VoiceResponse:
    vr = VoiceResponse()
    gather = Gather(
        input="speech",
        action=action_url,
        method="POST",
        speech_timeout=SPEECH_TIMEOUT,
        hints=GATHER_HINTS,
        language="en-IN",
    )
    gather.say(prompt_text, voice="Polly.Aditi")
    vr.append(gather)
    # if no speech detected, re-prompt once rather than silently hanging up
    vr.redirect(f"{action_url}?retry=1")
    return vr


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/voice", methods=["POST"])
def voice_entry():
    """Initial webhook Twilio calls when someone dials the number."""
    call_sid = request.values.get("CallSid", "unknown")
    state = get_state(call_sid)
    reply = handle_turn(state, "")  # empty utterance triggers the greeting stage
    vr = build_gather_response(reply)
    return Response(str(vr), mimetype="text/xml")


@app.route("/voice/respond", methods=["POST"])
def voice_respond():
    """Called on every turn after Twilio's speech-to-text produces a result."""
    call_sid = request.values.get("CallSid", "unknown")
    speech_result = request.values.get("SpeechResult", "").strip()
    retry = request.args.get("retry")

    state = get_state(call_sid)

    if not speech_result:
        if retry:
            vr = VoiceResponse()
            vr.say("Sorry, I didn't catch that. Let's continue — you can call back anytime. Goodbye.", voice="Polly.Aditi")
            vr.hangup()
            state.stage = "ended"
            return Response(str(vr), mimetype="text/xml")
        reply = "Sorry, I didn't quite catch that — could you say that again?"
        vr = build_gather_response(reply)
        return Response(str(vr), mimetype="text/xml")

    reply = handle_turn(state, speech_result)

    vr_out = VoiceResponse()
    if state.stage == "ended":
        vr_out.say(reply, voice="Polly.Aditi")
        vr_out.hangup()
    else:
        vr_out = build_gather_response(reply)

    return Response(str(vr_out), mimetype="text/xml")


@app.route("/admin/calls", methods=["GET"])
def admin_calls():
    """Debug/demo endpoint: view in-memory transcripts. Not for production use."""
    states = all_states()
    out = {}
    for sid, s in states.items():
        out[sid] = {
            "stage": s.stage,
            "lead": s.lead,
            "qualification_tier": s.qualification_tier,
            "escalation_requested": s.escalation_requested,
            "escalation_reason": s.escalation_reason,
            "fallback_count": s.fallback_count,
            "transcript": s.transcript,
        }
    return jsonify(out)


if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
