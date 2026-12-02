"""Rule-based privacy filter (runs before any text is sent to the LLM).

Design aim 5 (Privacy): only data needed for career exploration should leave
the browser session. This removes obvious personal identifiers the student
may type by accident.
"""
import re

_PATTERNS = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("student ID", re.compile(r"\b[kK]\d{7,8}\b")),
    ("phone number", re.compile(r"(?:\+44\s?|\b0)(?:\d[\s-]?){9,10}\b")),
    ("link", re.compile(r"https?://\S+|www\.\S+")),
    ("postcode", re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s\d[A-Z]{2}\b")),
]


def redact(text):
    """Return (clean_text, list_of_removed_kinds)."""
    removed = []
    for kind, pattern in _PATTERNS:
        if pattern.search(text):
            removed.append(kind)
            text = pattern.sub(f"[{kind} removed]", text)
    return text, removed


_MONEY = re.compile(
    r"[£$€]\s?\d[\d,.]*k?|\b\d{2,3}\s?k\b|\bper (?:year|annum)\b|\bsalar(?:y|ies) of\b|\b\d+\s?% (?:growth|increase|of jobs)",
    re.IGNORECASE,
)


def find_unsupported_figures(text):
    """Rule-based check used by the review step: salary / job-market figures."""
    return _MONEY.findall(text)
