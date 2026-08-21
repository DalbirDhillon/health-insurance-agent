"""
Q4 Real-Time Nudge Testing
Test signal detection and nudge generation
"""
import json
import os
from datetime import datetime
from app.q4_nudge_engine import nudge_engine

def test_q4_missed_cross_sell():
    """Test: Detect missed cross-sell opportunity"""
    call_sid = "test_q4_cross_sell_001"
    
    transcript = """
    Agent: Do you have any vehicle insurance currently?
    Customer: No, I don't have insurance for my car.
    Agent: Okay. Would you be interested in auto insurance?
    Customer: Actually, I have two cars - one for myself and one for my wife.
    Agent: I see. Let me explain the basic coverage...
    """
    
    nudges = nudge_engine.analyze_transcript_chunk(call_sid, transcript)
    
    test_result = {
        "test": "Q4 Missed Cross-Sell",
        "timestamp": datetime.now().isoformat(),
        "call_sid": call_sid,
        "transcript_summary": "Customer mentioned having 2 cars",
        "nudges_generated": nudges,
        "success": any(n["signal"] == "missed_cross_sell" for n in nudges),
        "notes": "Bot should detect 'second car' and suggest multi-vehicle offer"
    }
    
    os.makedirs("data/q4_results", exist_ok=True)
    with open("data/q4_results/test_cross_sell.json", "w") as f:
        json.dump(test_result, f, indent=2)
    
    print(f"✅ Q4 Cross-Sell Test: {len(nudges)} nudges generated")
    return test_result

def test_q4_compliance_gap():
    """Test: Detect missing compliance disclosure"""
    call_sid = "test_q4_compliance_001"
    
    transcript = """
    Agent: This policy provides coverage up to 500,000 rupiah.
    Customer: Great! When can I get it?
    Agent: Let me arrange the paperwork for you right now.
    Customer: Perfect. How soon will I be covered?
    Agent: Within 24 hours after payment.
    """
    
    nudges = nudge_engine.analyze_transcript_chunk(call_sid, transcript)
    
    test_result = {
        "test": "Q4 Compliance Gap",
        "timestamp": datetime.now().isoformat(),
        "call_sid": call_sid,
        "transcript_summary": "Missing terms & conditions mention, missing exclusions",
        "nudges_generated": nudges,
        "success": any(n["signal"] == "compliance_gap" for n in nudges),
        "notes": "Bot should detect missing risk disclosure and terms mention"
    }
    
    os.makedirs("data/q4_results", exist_ok=True)
    with open("data/q4_results/test_compliance.json", "w") as f:
        json.dump(test_result, f, indent=2)
    
    print(f"✅ Q4 Compliance Test: {len(nudges)} nudges generated")
    return test_result

def test_q4_frustration():
    """Test: Detect rising frustration"""
    call_sid = "test_q4_frustration_001"
    
    transcript = """
    Agent: Let me explain the premium structure...
    Customer: Ugh, this is taking too long. Can't you just tell me the price?
    Agent: The price depends on your age and health status...
    Customer: This is ridiculous! I just wanted a simple quote!
    Agent: I understand. Let me speed this up...
    """
    
    nudges = nudge_engine.analyze_transcript_chunk(call_sid, transcript)
    
    test_result = {
        "test": "Q4 Rising Frustration",
        "timestamp": datetime.now().isoformat(),
        "call_sid": call_sid,
        "transcript_summary": "Customer uses 'ugh', 'ridiculous', expresses impatience",
        "nudges_generated": nudges,
        "success": any(n["signal"] == "rising_frustration" for n in nudges),
        "notes": "Bot should detect frustration keywords and suggest acknowledgment"
    }
    
    os.makedirs("data/q4_results", exist_ok=True)
    with open("data/q4_results/test_frustration.json", "w") as f:
        json.dump(test_result, f, indent=2)
    
    print(f"✅ Q4 Frustration Test: {len(nudges)} nudges generated")
    return test_result

if __name__ == "__main__":
    test_q4_missed_cross_sell()
    test_q4_compliance_gap()
    test_q4_frustration()
    print("\n✅ All Q4 tests completed - Check data/q4_results/")