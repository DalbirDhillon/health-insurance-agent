"""
Agent "brain": decides what to say next given the call state + caller's
latest utterance. Combines:
  - deterministic qualification logic (rule-based, not left to the LLM)
  - KB-grounded answering for FAQs/objections/out-of-scope detection
  - escalation/fallback rules

Keeping qualification + escalation as explicit code (not LLM free text)
is a deliberate reliability choice — see README "Design Decisions".
"""
import os
import re
import logging
from typing import Tuple

from openai import OpenAI
from dotenv import load_dotenv

from app.state import CallState
from kb.vectorstore import get_kb

load_dotenv()
log = logging.getLogger("agent")

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini")

HUMAN_REQUEST_PATTERNS = re.compile(
    r"\b(talk to (a |an )?(real )?(human|agent|person|someone)|speak to (a |an )?(real )?(human|agent|person)|"
    r"real (person|human|agent)|customer care|representative)\b", re.I
)
DISTRESS_OR_DISPUTE_PATTERNS = re.compile(
    r"\b(claim (was )?reject(ed)?|dispute|complaint|angry|frustrated|unacceptable|lawsuit|sue|cheated|fraud)\b", re.I
)
OUT_OF_SCOPE_PATTERNS = re.compile(
    r"\b(term life|motor insurance|car insurance|two.?wheeler|travel insurance|home insurance|loan|mutual fund|investment plan)\b", re.I
)

SYSTEM_PROMPT = """You are Asha, a voice-based lead-qualification assistant for SecureLife Health Insurance.
Rules you must always follow:
1. Only state facts that appear in the CONTEXT block you are given. Never invent premiums, coverage details, or policy terms.
2. If the CONTEXT is empty or insufficient, say clearly that you don't have that information on file and offer to note it down for a specialist — do NOT guess.
3. Keep responses short and conversational (2-4 sentences), like a phone call, not a written document.
4. Never quote a final/binding premium — always say "indicative, subject to underwriting."
5. Never give medical advice or confirm claim approval/rejection.
6. Be warm, patient, and never pushy. If the caller says "not interested," accept it gracefully.
7. Do not mention that you are using a "knowledge base," "retrieval," or "context" — speak naturally as an agent would.
"""


def detect_human_request(text: str) -> bool:
    return bool(HUMAN_REQUEST_PATTERNS.search(text))


def detect_distress_or_dispute(text: str) -> bool:
    return bool(DISTRESS_OR_DISPUTE_PATTERNS.search(text))


def detect_out_of_scope(text: str) -> bool:
    return bool(OUT_OF_SCOPE_PATTERNS.search(text))


def extract_lead_fields(state: CallState, utterance: str):
    """
    Very lightweight slot extraction. In production this would be a
    structured LLM extraction call; kept regex/rule-based here for
    determinism and to avoid an extra latency-costly LLM round trip
    on every turn. Only fills fields that are currently empty.
    """
    age_match = re.search(r"\b(1[89]|[2-8][0-9]|9[0-5])\b(?!\s*(lakh|%|days|months))", utterance)
    if age_match and not state.lead["age"]:
        state.lead["age"] = int(age_match.group(1))

    if not state.lead["dependents"]:
        if re.search(r"\b(no dependents|just me|only myself|single)\b", utterance, re.I):
            state.lead["dependents"] = 0
        else:
            dep_match = re.search(r"\b(\d+)\s*(dependents|kids|children|family members)\b", utterance, re.I)
            if dep_match:
                state.lead["dependents"] = int(dep_match.group(1))

    if not state.lead["pre_existing_conditions"]:
        if re.search(r"\b(diabetes|hypertension|heart disease|cancer|thyroid|asthma)\b", utterance, re.I):
            state.lead["pre_existing_conditions"] = utterance
        elif re.search(r"\b(no conditions|healthy|none|no pre-existing)\b", utterance, re.I):
            state.lead["pre_existing_conditions"] = "none declared"

    if not state.lead["sum_insured_pref"]:
        si_match = re.search(r"\b(\d+)\s*lakh", utterance, re.I)
        if si_match:
            state.lead["sum_insured_pref"] = f"{si_match.group(1)} Lakh"

    if not state.lead["timeline"]:
        if re.search(r"\b(this month|within a month|this week|asap|immediately|30 days|right away|soon)\b", utterance, re.I):
            state.lead["timeline"] = "within 30 days"
        elif re.search(r"\b(few months|later|not sure|no rush|still exploring|exploring)\b", utterance, re.I):
            state.lead["timeline"] = "90+ days / undecided"

    if not state.lead["city"]:
        city_match = re.search(r"\b(?:in|from|based in)\s+([A-Z][a-zA-Z]+)\b", utterance)
        if city_match:
            state.lead["city"] = city_match.group(1)

    if not state.lead["name"] and state.stage == "collect_info" and re.match(r"^[A-Za-z\s\.]{2,40}$", utterance.strip()):
        # heuristic: if we explicitly just asked for the name and reply looks like a name
        pass  # name capture is handled explicitly in flow.py when we ask directly


def compute_qualification_tier(state: CallState) -> str:
    """Deterministic scoring per the Q1/Q2 qualification rules doc (kb/data/raw_sources/qualification_rules.md)."""
    lead = state.lead
    age = lead.get("age")
    if not isinstance(age, int):
        # age missing / declined / unparseable — needs human review rather than
        # a confident auto-tier, but we don't want to leave it unset either.
        return "COLD"
    if age < 18 or age > 75:
        return "COLD"

    conditions = (lead.get("pre_existing_conditions") or "").lower()
    has_serious_condition = any(k in conditions for k in ["cancer", "heart disease", "kidney"])
    has_manageable_condition = any(k in conditions for k in ["diabetes", "hypertension"]) and not has_serious_condition

    timeline = lead.get("timeline") or ""
    si = lead.get("sum_insured_pref") or ""
    si_num = 0
    m = re.search(r"(\d+)", si)
    if m:
        si_num = int(m.group(1))

    if has_serious_condition:
        return "COLD"
    if timeline == "within 30 days" and si_num >= 5 and not has_manageable_condition:
        return "HOT"
    if has_manageable_condition or "90+" in timeline or timeline == "":
        return "WARM"
    return "WARM"


def generate_grounded_reply(state: CallState, caller_utterance: str) -> Tuple[str, dict]:
    """
    Retrieve KB context for the caller's utterance and generate a grounded
    reply. Returns (reply_text, debug_info) where debug_info includes
    whether the answer was grounded and which sources were cited.
    """
    kb = get_kb()
    result = kb.best_answer_context(caller_utterance, n_results=3, min_relevance=0.30)

    if not result["grounded"]:
        state.fallback_count += 1
        reply = (
            "That's a good question, but I don't have that information on file to answer accurately. "
            "I don't want to guess — let me note it down and have a specialist confirm and get back to you. "
            "Is there anything else about our plans I can help with?"
        )
        return reply, {"grounded": False, "citations": []}

    context = result["context"]
    history_snippet = "\n".join(f"{t['role']}: {t['text']}" for t in state.transcript[-6:])
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": (
            f"CONTEXT (only use facts from here):\n{context}\n\n"
            f"RECENT CALL HISTORY:\n{history_snippet}\n\n"
            f"CALLER JUST SAID: {caller_utterance}\n\n"
            f"Respond as Asha, grounded strictly in CONTEXT."
        )},
    ]
    try:
        resp = client.chat.completions.create(model=CHAT_MODEL, messages=messages, temperature=0.4, max_tokens=180)
        reply = resp.choices[0].message.content.strip()
    except Exception as e:
        log.error(f"LLM call failed: {e}")
        reply = "Sorry, I'm having a technical issue right now. Let me have a specialist call you back shortly."
        return reply, {"grounded": False, "citations": [], "error": str(e)}

    return reply, {"grounded": True, "citations": result["citations"]}
