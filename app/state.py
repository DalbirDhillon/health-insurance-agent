"""
In-memory call state store, keyed by Twilio CallSid.

Production note: this is intentionally simple (dict in process memory) —
see README "Known Limitations" for why this doesn't survive across
multiple app workers / restarts, and what to use instead (Redis).
"""
from dataclasses import dataclass, field
from typing import List, Dict, Optional
from datetime import datetime, timezone
import threading

_lock = threading.Lock()
_STORE: Dict[str, "CallState"] = {}


@dataclass
class CallState:
    call_sid: str
    stage: str = "greeting"  # greeting -> collect_info -> qualify -> answer_questions -> wrap_up -> ended
    transcript: List[dict] = field(default_factory=list)  # [{"role": "agent"/"caller", "text": ...}]
    lead: dict = field(default_factory=lambda: {
        "name": None, "age": None, "city": None, "dependents": None,
        "pre_existing_conditions": None, "sum_insured_pref": None,
        "timeline": None, "callback_number": None,
    })
    qualification_tier: Optional[str] = None  # HOT / WARM / COLD
    escalation_requested: bool = False
    escalation_reason: Optional[str] = None
    fallback_count: int = 0
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def log_turn(self, role: str, text: str):
        self.transcript.append({"role": role, "text": text, "ts": datetime.now(timezone.utc).isoformat()})

    def missing_fields(self) -> List[str]:
        required = ["name", "age", "city", "dependents", "pre_existing_conditions", "sum_insured_pref", "timeline"]
        return [f for f in required if not self.lead.get(f)]


def get_state(call_sid: str) -> CallState:
    with _lock:
        if call_sid not in _STORE:
            _STORE[call_sid] = CallState(call_sid=call_sid)
        return _STORE[call_sid]


def all_states() -> Dict[str, CallState]:
    with _lock:
        return dict(_STORE)


def clear_state(call_sid: str):
    with _lock:
        _STORE.pop(call_sid, None)
