"""
Indonesia Consumer Finance Voice Bot
Language: Bahasa Indonesia (formal & colloquial) + Regional Accents
Platform: Flask + Twilio
"""
import os
import json
import logging
from datetime import datetime
from flask import Flask, request, Response
from twilio.twiml.voice_response import VoiceResponse, Gather
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

from config.indonesia_prompts import (
    INDONESIA_SYSTEM_PROMPT,
    INDONESIA_QUALIFICATION_RULES,
    INDONESIA_OBJECTIONS
)

logger = logging.getLogger(__name__)
app_id = Flask(__name__)
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Track Indonesia bot conversations
indonesia_calls = {}

def get_indonesia_state(call_sid):
    if call_sid not in indonesia_calls:
        indonesia_calls[call_sid] = {
            "call_sid": call_sid,
            "transcript": [],
            "state": "greeting",
            "customer_info": {},
            "start_time": datetime.now().isoformat()
        }
    return indonesia_calls[call_sid]

@app_id.route("/indonesia/voice", methods=["POST"])
def indonesia_voice_entry():
    """Initial greeting for Indonesia bot"""
    call_sid = request.values.get("CallSid")
    logger.info(f"[ID] New call: {call_sid}")
    
    state = get_indonesia_state(call_sid)
    state["state"] = "greeting"
    
    response = VoiceResponse()
    greeting = ("Selamat sore! Ini adalah layanan multifinance kami. "
                "Kami punya solusi cicilan yang fleksibel untuk Anda. "
                "Apakah Anda punya waktu beberapa menit untuk kita diskusikan?")
    
    response.say(greeting, voice="Polly.Joanna", language="id-ID")
    
    gather = Gather(
        input="speech",
        action=f"/indonesia/respond?call_sid={call_sid}",
        method="POST",
        language="id-ID",
        speech_timeout="auto"
    )
    gather.say(greeting, voice="Polly.Joanna", language="id-ID")
    response.append(gather)
    
    return Response(str(response), mimetype="text/xml")

@app_id.route("/indonesia/respond", methods=["POST"])
def indonesia_respond():
    """Handle Indonesia bot responses - each turn"""
    call_sid = request.values.get("call_sid")
    speech_result = request.values.get("SpeechResult", "").strip()
    
    state = get_indonesia_state(call_sid)
    logger.info(f"[ID] {call_sid}: Customer said '{speech_result}'")
    
    if not speech_result:
        response = VoiceResponse()
        response.say("Maaf, saya kurang jelas. Bisa diulang?", 
                     voice="Polly.Joanna", language="id-ID")
        gather = Gather(
            input="speech",
            action=f"/indonesia/respond?call_sid={call_sid}",
            method="POST",
            language="id-ID"
        )
        gather.say("Bisa diulang?", voice="Polly.Joanna", language="id-ID")
        response.append(gather)
        return Response(str(response), mimetype="text/xml")
    
    # Store conversation
    state["transcript"].append({"role": "customer", "content": speech_result})
    
    # Get agent response
    agent_response = _id_get_agent_response(call_sid, speech_result)
    state["transcript"].append({"role": "agent", "content": agent_response})
    
    logger.info(f"[ID] Agent: {agent_response}")
    
    # Build response
    response = VoiceResponse()
    response.say(agent_response, voice="Polly.Joanna", language="id-ID")
    
    # Check if conversation should end
    if "terima kasih" in speech_result.lower() or "dulu" in speech_result.lower():
        response.hangup()
        state["state"] = "ended"
        _save_indonesia_call(call_sid, state)
    else:
        gather = Gather(
            input="speech",
            action=f"/indonesia/respond?call_sid={call_sid}",
            method="POST",
            language="id-ID"
        )
        gather.say("", voice="Polly.Joanna", language="id-ID")
        response.append(gather)
    
    return Response(str(response), mimetype="text/xml")

def _id_get_agent_response(call_sid, customer_input):
    """Get response from OpenAI"""
    state = indonesia_calls[call_sid]
    conversation = state["transcript"]
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": INDONESIA_SYSTEM_PROMPT},
                *[{"role": msg["role"], "content": msg["content"]} 
                  for msg in conversation[-6:]]  # Last 3 exchanges
            ],
            temperature=0.7,
            max_tokens=150
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.error(f"[ID] OpenAI error: {e}")
        return "Maaf, ada masalah teknis. Saya sambungkan Anda ke agen lain."

def _save_indonesia_call(call_sid, state):
    """Save call transcript"""
    os.makedirs("data/q3_indonesia", exist_ok=True)
    filepath = f"data/q3_indonesia/{call_sid}_transcript.json"
    with open(filepath, "w") as f:
        json.dump(state, f, indent=2)
    logger.info(f"[ID] Saved: {filepath}")

if __name__ == "__main__":
    app_id.run(debug=True, port=5002)