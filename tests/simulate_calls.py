"""
Text-based call simulator. Drives app/flow.py exactly as Twilio would
(same handle_turn() function), but over stdin/stdout or a scripted
conversation list — so the agent, qualification, grounding, and
escalation logic can be tested/demoed without live telephony.

Two modes:
  python -m tests.simulate_calls            -> interactive REPL
  python -m tests.simulate_calls --scripted  -> runs the 5 required test
                                                 scenarios and writes
                                                 transcripts to data/test_calls/
"""
import sys
import os
import json
import argparse
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.state import get_state, clear_state
from app.flow import handle_turn

OUT_DIR = Path(__file__).parent.parent / "data" / "test_calls"

# Required test coverage per assessment: cooperative customer; objection;
# incomplete/conflicting details; out-of-scope question; human-assistance request.
SCENARIOS = {
    "01_cooperative_customer": [
        "Yes, this is a good time.",
        "My name is Priya Sharma",
        "I'm 29 years old",
        "in Pune",
        "Just for myself, no dependents",
        "No pre-existing conditions, I'm healthy",
        "Around 5 lakh",
        "I want to buy within this month",
        "What's the waiting period for pre-existing diseases on a plan like this?",
        "That's great, no other questions, thanks",
    ],
    "02_objection_handling": [
        "Sure, go ahead",
        "Arjun Verma",
        "42",
        "Bangalore",
        "My wife and 2 kids",
        "No conditions",
        "10 lakh",
        "still exploring, maybe in a few months",
        "Honestly this premium feels too expensive for what I get",
        "I already have insurance through my employer anyway",
        "okay that makes sense, no more questions",
    ],
    "03_incomplete_conflicting_details": [
        "okay",
        "Just call me Sam",
        "I'd rather not say my age right now",
        "somewhere in the south",
        "maybe my parents too, not sure",
        "I have diabetes, well actually it's my father who has it not me",
        "not sure about the amount",
        "no idea when, depends",
        "what plan would even work for this",
        "nothing else",
    ],
    "04_out_of_scope_question": [
        "yes okay",
        "Neha Kapoor",
        "35",
        "Mumbai",
        "just me",
        "no conditions",
        "5 lakh",
        "within 30 days",
        "do you also sell car insurance or term life insurance?",
        "okay fine, no other questions then",
    ],
    "05_human_assistance_request": [
        "sure",
        "Karan Malhotra",
        "55",
        "Delhi",
        "my spouse",
        "I have hypertension, controlled with medication",
        "10 lakh",
        "within a month",
        "actually I'd rather speak to a real human agent about this",
    ],
}


def run_scenario(name: str, turns: list) -> dict:
    call_sid = f"SIM-{name}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}"
    clear_state(call_sid)
    state = get_state(call_sid)

    transcript = []
    opening = handle_turn(state, "")  # greeting
    transcript.append({"role": "agent", "text": opening})

    for turn in turns:
        transcript.append({"role": "caller", "text": turn})
        reply = handle_turn(state, turn)
        transcript.append({"role": "agent", "text": reply})
        if state.stage == "ended":
            break

    result = {
        "scenario": name,
        "call_sid": call_sid,
        "final_stage": state.stage,
        "qualification_tier": state.qualification_tier,
        "escalation_requested": state.escalation_requested,
        "escalation_reason": state.escalation_reason,
        "fallback_count": state.fallback_count,
        "lead": state.lead,
        "transcript": transcript,
    }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scripted", action="store_true", help="Run the 5 required test scenarios")
    args = parser.parse_args()

    if args.scripted:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        for name, turns in SCENARIOS.items():
            print(f"\n=== Running scenario: {name} ===")
            result = run_scenario(name, turns)
            out_path = OUT_DIR / f"{name}.json"
            out_path.write_text(json.dumps(result, indent=2))
            for t in result["transcript"]:
                print(f"  [{t['role']:>6}] {t['text']}")
            print(f"  -> tier={result['qualification_tier']} escalation={result['escalation_requested']} fallbacks={result['fallback_count']}")
            print(f"  Saved to {out_path}")
        print(f"\nAll scenario transcripts written to {OUT_DIR}")
    else:
        call_sid = "SIM-interactive"
        clear_state(call_sid)
        state = get_state(call_sid)
        print(handle_turn(state, ""))
        while state.stage != "ended":
            try:
                user_input = input("You: ")
            except (EOFError, KeyboardInterrupt):
                break
            print("Agent:", handle_turn(state, user_input))


if __name__ == "__main__":
    main()
