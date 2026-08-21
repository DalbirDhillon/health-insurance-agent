"""
Optional Business Action (per assessment Q1): lead creation + mock CRM
summary + escalation webhook stub. Writes to a local JSON "CRM" file
(data/leads.json) and optionally POSTs to CRM_WEBHOOK_URL if configured.
"""
import os
import json
import logging
from pathlib import Path
from datetime import datetime, timezone

import requests

from app.state import CallState

log = logging.getLogger("actions")

LEADS_PATH = Path(__file__).parent.parent / "data" / "leads.json"
CRM_WEBHOOK_URL = os.getenv("CRM_WEBHOOK_URL", "").strip()


def _load_leads() -> list:
    if LEADS_PATH.exists():
        try:
            return json.loads(LEADS_PATH.read_text())
        except Exception:
            return []
    return []


def _save_leads(leads: list):
    LEADS_PATH.parent.mkdir(parents=True, exist_ok=True)
    LEADS_PATH.write_text(json.dumps(leads, indent=2))


def create_lead_record(state: CallState, tier: str) -> dict:
    """Mock CRM summary record — the 'optional business action' deliverable."""
    record = {
        "call_sid": state.call_sid,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "lead": state.lead,
        "qualification_tier": tier,
        "escalation_requested": state.escalation_requested,
        "escalation_reason": state.escalation_reason,
        "fallback_count": state.fallback_count,
    }
    leads = _load_leads()
    leads.append(record)
    _save_leads(leads)
    log.info(f"Lead recorded: {state.call_sid} -> tier={tier}")

    if CRM_WEBHOOK_URL:
        try:
            requests.post(CRM_WEBHOOK_URL, json=record, timeout=5)
            log.info("Lead posted to CRM webhook.")
        except Exception as e:
            log.warning(f"CRM webhook post failed (non-fatal): {e}")

    return record


def schedule_callback(state: CallState, reason: str) -> dict:
    """Escalation webhook / callback scheduling stub."""
    entry = {
        "call_sid": state.call_sid,
        "requested_at": datetime.now(timezone.utc).isoformat(),
        "reason": reason,
        "lead_snapshot": state.lead,
    }
    callbacks_path = Path(__file__).parent.parent / "data" / "callbacks.json"
    existing = []
    if callbacks_path.exists():
        try:
            existing = json.loads(callbacks_path.read_text())
        except Exception:
            existing = []
    existing.append(entry)
    callbacks_path.write_text(json.dumps(existing, indent=2))
    log.info(f"Callback scheduled for {state.call_sid}: {reason}")
    return entry
