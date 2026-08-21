"""
Philippines Life Insurance Voice Bot
Language: English, Filipino/Tagalog, Taglish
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
from config.philippines_prompts import (
    PHILIPPINES_SYSTEM_PROMPT,
    PHILIPPINES_QUALIFICATION_RULES,
    PHILIPPINES_OBJECTIONS
)

logger = logging.getLogger(__name__)
app_ph = Flask(__name__)
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Track Philippines bot conversations
philippines_calls = {}

def get_philippines_state(call_sid):
    if call_sid not in philippines_calls:
        philippines_calls[call_sid] = {
            "call_sid": call_sid,
            "transcript": [],
            "state": "greeting",
            "customer_info": {},
            "start_time": datetime.now().isoformat()
        }
    return philippines_calls[call_sid]

@app_ph.route("/philippines/voice", methods=["POST"])
def philippines_voice_entry():
    """Initial greeting for Philippines bot"""
    call_sid = request.values.get("CallSid")
    logger.info(f"[PH] New call: {call_sid}")
    
    state = get_philippines_state(call_sid)
    state["state"] = "greeting"
    
    response = VoiceResponse()
    greeting = ("Magandang araw! Welcome sa Star Health Insurance. "
                "Ito ay isang automated service. Pwede po ba kayong makinig ng ilang minuto? "
                "Kumusta, interested ka ba sa health insurance?")
    
    response.say(greeting, voice="Polly.Joanna", language="fil-PH")
    
    gather = Gather(
        input="speech",
        action=f"/philippines/respond?call_sid={call_sid}",
        method="POST",
        language="fil-PH",
        speech_timeout="auto"
    )
    gather.say(greeting, voice="Polly.Joanna", language="fil-PH")
    response.append(gather)
    
    return Response(str(response), mimetype="text/xml")

@app_ph.route("/philippines/respond", methods=["POST"])
def philippines_respond():
    """Handle Philippines bot responses - each turn"""
    call_sid = request.values.get("call_sid")
    speech_result = request.values.get("SpeechResult", "").strip()
    
    state = get_philippines_state(call_sid)
    logger.info(f"[PH] {call_sid}: Customer said '{speech_result}'")
    
    if not speech_result:
        response = VoiceResponse()
        response.say("Sorry, hindi ko naintindihan. Pwede mo ulit?", 
                     voice="Polly.Joanna", language="fil-PH")
        gather = Gather(
            input="speech",
            action=f"/philippines/respond?call_sid={call_sid}",
            method="POST",
            language="fil-PH"
        )
        gather.say("Pwede mo ulit?", voice="Polly.Joanna", language="fil-PH")
        response.append(gather)
        return Response(str(response), mimetype="text/xml")
    
    # Store conversation
    state["transcript"].append({"role": "customer", "content": speech_result})
    
    # Get agent response
    agent_response = _ph_get_agent_response(call_sid, speech_result)
    state["transcript"].append({"role": "agent", "content": agent_response})
    
    logger.info(f"[PH] Agent: {agent_response}")
    
    # Build response
    response = VoiceResponse()
    response.say(agent_response, voice="Polly.Joanna", language="fil-PH")
    
    # Check if conversation should end
    if "hangup" in speech_result.lower() or "bye" in speech_result.lower():
        response.hangup()
        state["state"] = "ended"
        _save_philippines_call(call_sid, state)
    else:
        gather = Gather(
            input="speech",
            action=f"/philippines/respond?call_sid={call_sid}",
            method="POST",
            language="fil-PH"
        )
        gather.say("", voice="Polly.Joanna", language="fil-PH")
        response.append(gather)
    
    return Response(str(response), mimetype="text/xml")

def _ph_get_agent_response(call_sid, customer_input):
    """Get response from OpenAI"""
    state = philippines_calls[call_sid]
    conversation = state["transcript"]
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": PHILIPPINES_SYSTEM_PROMPT},
                *[{"role": msg["role"], "content": msg["content"]} 
                  for msg in conversation[-6:]]  # Last 3 exchanges
            ],
            temperature=0.7,
            max_tokens=150
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.error(f"[PH] OpenAI error: {e}")
        return "Sorry, may technical issue. Let me connect you to an agent."

def _save_philippines_call(call_sid, state):
    """Save call transcript"""
    os.makedirs("data/q3_philippines", exist_ok=True)
    filepath = f"data/q3_philippines/{call_sid}_transcript.json"
    with open(filepath, "w") as f:
        json.dump(state, f, indent=2)
    logger.info(f"[PH] Saved: {filepath}")

if __name__ == "__main__":
    app_ph.run(debug=True, port=5001)