"""
Lightweight PII detection and redaction.

Not a substitute for a proper DLP tool in production (see README limitations),
but catches the common patterns (phone numbers, emails, full names in a
flagged context) so raw scraped/exported content doesn't get embedded as-is.
"""
import re

PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\d[-.\s]?){9,12}\d\b")
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
MASKED_PHONE_RE = re.compile(r"\b\d{2,4}X{4,8}\b")  # e.g. 98XXXXXXXX in source notes


def contains_pii(text: str) -> bool:
    return bool(PHONE_RE.search(text) or EMAIL_RE.search(text) or MASKED_PHONE_RE.search(text))


def redact(text: str) -> str:
    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = PHONE_RE.sub("[REDACTED_PHONE]", text)
    text = MASKED_PHONE_RE.sub("[REDACTED_PHONE]", text)
    return text


def strip_named_example_blocks(text: str) -> str:
    """
    Remove whole lines that are clearly a one-off customer example
    (e.g. 'My friend Rohan Mehta ... asked if ...') rather than just
    masking the contact details, since the surrounding sentence itself
    is customer-specific and shouldn't be treated as canonical FAQ content.
    Also strips the bracketed reviewer annotation itself.
    """
    lines = text.split("\n")
    kept = [
        ln for ln in lines
        if "[PII PRESENT" not in ln
        and not re.search(r"\bmy (friend|colleague|client)\b", ln, re.I)
    ]
    return "\n".join(kept)
