"""
Conversation flow / state machine.

Stages:
  greeting -> collect_info -> qualify -> answer_questions <-> (loop) -> wrap_up -> ended

`answer_questions` is a loop stage: after required info is collected, the
caller can ask free-form questions (grounded via agent.generate_grounded_reply)
until they say they're done or ask to end / speak to a human.
"""
import logging
import re
from typing import Tuple

from app.state import CallState
from app.agent import (
    detect_human_request, detect_distress_or_dispute, detect_out_of_scope,
    extract_lead_fields, compute_qualification_tier, generate_grounded_reply,
)
from app.actions import create_lead_record, schedule_callback

log = logging.getLogger("flow")

COLLECT_QUESTIONS = [
    ("name", "Could I get your full name, please?"),
    ("age", "Thanks! And what's your age?"),
    ("city", "Which city are you based in?"),
    ("dependents", "Would this cover be just for you, or do you have dependents to include — like a spouse or children?"),
    ("pre_existing_conditions", "Do you or anyone to be covered have any pre-existing health conditions, like diabetes or hypertension? This is just a quick declaration, not a medical exam."),
    ("sum_insured_pref", "Do you have a sum insured amount in mind, roughly — for example 3, 5, or 10 Lakh?"),
    ("timeline", "And when are you looking to get covered — within the next month, or are you still exploring?"),
]


def escalate(state: CallState, reason: str) -> str:
    state.escalation_requested = True
    state.escalation_reason = reason
    state.stage = "wrap_up"
    schedule_callback(state, reason=reason)
    return (
        "Of course — I'll connect you with one of our specialists. "
        "I've logged your details and someone from our team will call you back shortly during business hours, "
        "9 AM to 7 PM, Monday to Saturday. Is there anything else I should note before I do that?"
    )


def handle_turn(state: CallState, caller_utterance: str) -> str:
    """Main entry point: given the current state + what the caller just said, return the agent's reply."""
    state.log_turn("caller", caller_utterance)

    # Global interrupts checked on every turn regardless of stage
    if detect_distress_or_dispute(caller_utterance):
        reply = escalate(state, reason="Caller mentioned a claim dispute/complaint — routed to human per escalation rules, not resolved by bot.")
        state.log_turn("agent", reply)
        return reply

    if detect_human_request(caller_utterance):
        reply = escalate(state, reason="Caller explicitly requested a human agent.")
        state.log_turn("agent", reply)
        return reply

    if state.stage == "greeting":
        reply = (
            "Hi, this is Asha calling from SecureLife Health Insurance — thanks for your interest in our health plans. "
            "I'd like to ask a few quick questions to understand what you're looking for, then I can answer any questions you have. "
            "Is now an okay time to talk?"
        )
        state.stage = "collect_info"
        state.log_turn("agent", reply)
        return reply

    if state.stage == "collect_info":
        reply = _handle_collect_info(state, caller_utterance)
        state.log_turn("agent", reply)
        return reply

    if state.stage == "qualify":
        reply = _handle_qualify(state)
        state.log_turn("agent", reply)
        return reply

    if state.stage == "answer_questions":
        reply = _handle_answer_questions(state, caller_utterance)
        state.log_turn("agent", reply)
        return reply

    if state.stage == "wrap_up":
        reply = "Thank you for your time today. Have a great day, and our specialist will be in touch soon. Goodbye!"
        state.stage = "ended"
        state.log_turn("agent", reply)
        return reply

    reply = "Thanks for calling SecureLife. Goodbye!"
    state.log_turn("agent", reply)
    return reply


def _handle_collect_info(state: CallState, caller_utterance: str) -> str:
    missing = state.missing_fields()
    # capture the answer to the field we most recently asked about
    if getattr(state, "_last_asked_field", None):
        field = state._last_asked_field
        if field == "name":
            name = caller_utterance.strip()
            name = re.sub(r"^(my name is|this is|i am|i'm|call me)\s+", "", name, flags=re.I)
            state.lead["name"] = name.title() if name else caller_utterance.strip().title()
        else:
            extract_lead_fields(state, caller_utterance)
            if not state.lead.get(field):
                # couldn't parse — store raw text as best-effort so we don't loop forever
                state.lead[field] = caller_utterance.strip()

    missing = state.missing_fields()
    if not missing:
        state.stage = "qualify"
        return _handle_qualify(state)

    next_field, question = next((f, q) for f, q in COLLECT_QUESTIONS if f == missing[0])
    state._last_asked_field = next_field
    return question


def _handle_qualify(state: CallState) -> str:
    tier = compute_qualification_tier(state)
    state.qualification_tier = tier
    create_lead_record(state, tier)

    if tier == "HOT":
        msg = (
            f"Great, {state.lead['name'].split()[0] if state.lead.get('name') else 'thanks'} — based on what you've shared, "
            "you look like a strong fit for immediate coverage. I've noted your details for a specialist to "
            "share an indicative quote, subject to underwriting. "
            "In the meantime, do you have any questions about our plans, riders, or how coverage works?"
        )
    elif tier == "COLD" and state.lead.get("pre_existing_conditions") and any(
        k in state.lead["pre_existing_conditions"].lower() for k in ["cancer", "heart disease", "kidney"]
    ):
        msg = (
            "Thanks for sharing that. Given the condition you mentioned, this would need to go through our "
            "underwriting team for a proper review rather than me confirming anything over the phone — "
            "I'll flag this for a specialist callback. Do you have any general questions I can help with first?"
        )
    else:
        msg = (
            "Thanks, that's really helpful. I've noted your details. Do you have any questions about our plans, "
            "coverage, or pricing before I schedule your next step?"
        )

    state.stage = "answer_questions"
    return msg


def _handle_answer_questions(state: CallState, caller_utterance: str) -> str:
    lower = caller_utterance.lower().strip()

    if any(p in lower for p in ["no that's all", "no, that's all", "nothing else", "i'm done", "that's it", "no thanks", "no thank you"]):
        state.stage = "ended"
        return "Perfect, thank you for your time today. Our specialist will follow up soon based on what we discussed. Have a great day — goodbye!"

    if detect_out_of_scope(caller_utterance):
        state.fallback_count += 1
        return (
            "That's outside health insurance — I specialize in our health plans, so I can't advise on that. "
            "I can note down your interest and have the right specialist reach out. Anything else about health "
            "coverage I can help with?"
        )

    reply, debug = generate_grounded_reply(state, caller_utterance)
    if not debug.get("grounded"):
        log.info(f"Fallback triggered for query: '{caller_utterance[:60]}' (fallback_count={state.fallback_count})")
    else:
        cited = ", ".join(c["record_id"] for c in debug["citations"])
        log.info(f"Grounded answer using: {cited}")
    return reply
