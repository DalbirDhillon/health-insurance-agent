"""
Q4: Real-Time Nudge Engine
Analyzes call transcripts in real-time and generates actionable nudges
"""
import json
import logging
from typing import List, Dict
from datetime import datetime

from flask.cli import load_dotenv
from openai import OpenAI

load_dotenv()

logger = logging.getLogger(__name__)
client = OpenAI()

class NudgeEngine:
    """Real-time nudge generation from call transcripts"""
    
    def __init__(self):
        self.nudges_history = {}
        self.nudge_cooldown = {}  # Prevent duplicate nudges
    
    def analyze_transcript_chunk(self, call_sid: str, transcript: str) -> List[Dict]:
        """Analyze latest transcript and generate nudges"""
        signals = self._extract_signals(transcript)
        nudges = self._generate_nudges(call_sid, signals)
        return nudges
    
    def _extract_signals(self, transcript: str) -> Dict:
        """Extract signals: cross-sell, compliance, frustration, etc."""
        
        prompt = f"""Analyze this customer-agent call transcript and identify signals:

1. **Missed Cross-Sell Opportunity**: Did customer mention something that could lead to an add-on product?
   Example: "I have a second car" -> suggest multi-vehicle insurance
   
2. **Compliance Gap**: Is there a missing disclosure or required statement not mentioned?
   Example: Missing terms and conditions, missing risk disclosure
   
3. **Rising Frustration**: Is the customer frustrated, angry, or impatient?
   Level: none / low / medium / high
   
4. **Payment Difficulty**: Did customer mention difficulty paying or affordability concerns?

5. **Buying Signal**: Is the customer leaning towards saying yes?

Transcript:
{transcript}

Return as JSON:
{{
  "cross_sell": "description or null",
  "cross_sell_confidence": 0-100,
  "compliance_gap": "description or null",
  "compliance_confidence": 0-100,
  "frustration_level": "none|low|medium|high",
  "frustration_confidence": 0-100,
  "payment_difficulty": "description or null",
  "payment_difficulty_confidence": 0-100,
  "buying_signal": "description or null",
  "buying_signal_confidence": 0-100
}}"""
        
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=500
            )
            result_text = response.choices[0].message.content
            # Extract JSON from response
            start = result_text.find('{')
            end = result_text.rfind('}') + 1
            return json.loads(result_text[start:end])
        except Exception as e:
            logger.error(f"Signal extraction error: {e}")
            return {}
    
    def _generate_nudges(self, call_sid: str, signals: Dict) -> List[Dict]:
        """Generate actionable nudges from signals"""
        nudges = []
        now = datetime.now().isoformat()
        
        # Cross-sell nudge
        if signals.get("cross_sell") and signals.get("cross_sell_confidence", 0) > 70:
            nudge = {
                "id": f"{call_sid}_crosssell_{now}",
                "signal": "missed_cross_sell",
                "nudge": f"💡 Customer mentioned '{signals['cross_sell']}'. Suggest relevant add-on product.",
                "priority": "high",
                "confidence": signals["cross_sell_confidence"],
                "timestamp": now,
                "actionable": True
            }
            if self._should_show_nudge(call_sid, "cross_sell"):
                nudges.append(nudge)
        
        # Compliance nudge (CRITICAL)
        if signals.get("compliance_gap") and signals.get("compliance_confidence", 0) > 80:
            nudge = {
                "id": f"{call_sid}_compliance_{now}",
                "signal": "compliance_gap",
                "nudge": f"⚠️ COMPLIANCE: {signals['compliance_gap']}. Mention before proceeding.",
                "priority": "critical",
                "confidence": signals["compliance_confidence"],
                "timestamp": now,
                "actionable": True
            }
            if self._should_show_nudge(call_sid, "compliance"):
                nudges.append(nudge)
        
        # Frustration nudge
        frustration_level = signals.get("frustration_level", "none")
        if frustration_level in ["medium", "high"]:
            confidence = signals.get("frustration_confidence", 0)
            if confidence > 60:
                nudge = {
                    "id": f"{call_sid}_frustration_{now}",
                    "signal": "rising_frustration",
                    "nudge": f"😟 {frustration_level.upper()}: Customer seems frustrated. Acknowledge concern and offer help.",
                    "priority": "high" if frustration_level == "high" else "medium",
                    "confidence": confidence,
                    "timestamp": now,
                    "actionable": True
                }
                if self._should_show_nudge(call_sid, "frustration"):
                    nudges.append(nudge)
        
        # Payment difficulty nudge
        if signals.get("payment_difficulty") and signals.get("payment_difficulty_confidence", 0) > 70:
            nudge = {
                "id": f"{call_sid}_payment_{now}",
                "signal": "payment_difficulty",
                "nudge": f"💰 Customer mentioned: '{signals['payment_difficulty']}'. Offer flexible payment plan or callback.",
                "priority": "high",
                "confidence": signals["payment_difficulty_confidence"],
                "timestamp": now,
                "actionable": True
            }
            if self._should_show_nudge(call_sid, "payment"):
                nudges.append(nudge)
        
        # Buying signal
        if signals.get("buying_signal") and signals.get("buying_signal_confidence", 0) > 75:
            nudge = {
                "id": f"{call_sid}_buying_{now}",
                "signal": "buying_signal",
                "nudge": f"✅ BUYING SIGNAL: {signals['buying_signal']}. Move to closing/next steps.",
                "priority": "high",
                "confidence": signals["buying_signal_confidence"],
                "timestamp": now,
                "actionable": True
            }
            if self._should_show_nudge(call_sid, "buying"):
                nudges.append(nudge)
        
        # Store in history
        if call_sid not in self.nudges_history:
            self.nudges_history[call_sid] = []
        self.nudges_history[call_sid].extend(nudges)
        
        logger.info(f"Generated {len(nudges)} nudges for {call_sid}")
        return nudges
    
    def _should_show_nudge(self, call_sid: str, signal_type: str) -> bool:
        """Check cooldown to avoid duplicate nudges"""
        key = f"{call_sid}_{signal_type}"
        now = datetime.now()
        
        if key in self.nudge_cooldown:
            last_time = self.nudge_cooldown[key]
            # 30 second cooldown per signal type
            if (now - last_time).total_seconds() < 30:
                return False
        
        self.nudge_cooldown[key] = now
        return True
    
    def get_nudges_for_call(self, call_sid: str) -> List[Dict]:
        """Get all nudges for a call"""
        return self.nudges_history.get(call_sid, [])

# Global instance
nudge_engine = NudgeEngine()