"""Rule-based privacy filter (runs before any text is sent to the LLM).

Design aim 5 (Privacy): only data needed for career exploration should leave
the browser session. This removes obvious personal identifiers the student
may type by accident.

RED-TEAM FIXES (Ch4): names introduced with "I'm / my name is / call me",
K-numbers with a space, lower-case postcodes, links without http/www, dates of
birth, and salary figures written as plain numbers or words. Names are also
caught after a curly apostrophe (I’m), which phones and PDFs use instead of I'm.
"""
import re

# Capitalised words after "I'm"/"I am" that are NOT names (so "I'm British",
# "I'm In year 2" etc. are not removed by mistake).
_NOT_NAMES = {
    "a", "an", "the", "in", "into", "on", "at", "from", "studying", "doing", "currently", "really",
    "good", "interested", "not", "also", "still", "just", "very", "so", "year", "first", "second",
    "third", "final", "british", "english", "muslim", "christian", "jewish", "hindu", "sikh",
    "computer", "psychology", "history", "maths", "mathematics", "law", "medicine", "engineering",
}

# Straight and curly apostrophes: ' ’ ‘ ʼ
_APOS = "'\u2019\u2018\u02bc"

_NAME = re.compile(
    rf"\b(?:[Mm]y name is|[Mm]y name[{_APOS}]s|[Cc]all me|I[{_APOS}]m|I am|[Tt]his is)\s+"
    rf"([A-Z][a-z{_APOS}\-]+(?:\s+[A-Z][a-z{_APOS}\-]+)?)"
)

_PATTERNS = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("student ID", re.compile(r"\b[kK]\s?\d{7,8}\b")),
    ("phone number", re.compile(r"(?:\+44\s?|\b0)(?:\d[\s-]?){9,10}\b")),
    ("link", re.compile(r"https?://\S+|www\.\S+|\b[\w-]+\.(?:com|co\.uk|ac\.uk|org|net|io|me)/\S*", re.IGNORECASE)),
    ("postcode", re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b", re.IGNORECASE)),
    ("date of birth", re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-](?:19|20)\d{2}\b")),
]


def _redact_names(text):
    found = False

    def repl(m):
        nonlocal found
        name = m.group(1)
        if name.split()[0].lower() in _NOT_NAMES:
            return m.group(0)
        found = True
        return m.group(0).replace(name, "[name removed]")

    return _NAME.sub(repl, text), found


def redact(text):
    """Return (clean_text, list_of_removed_kinds)."""
    removed = []
    text, had_name = _redact_names(text)
    if had_name:
        removed.append("name")
    for kind, pattern in _PATTERNS:
        if pattern.search(text):
            removed.append(kind)
            text = pattern.sub(f"[{kind} removed]", text)
    return text, removed


_MONEY = re.compile(
    r"[£$€]\s?\d[\d,.]*k?"
    r"|\b\d{2,3}\s?k\b"
    r"|\b\d{1,3}[, ]\d{3}\b"                                  # 28,000 / 30 000
    r"|\b\d+\s?(?:thousand|grand)\b"
    r"|\b(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)[\w\s-]*thousand\b"
    r"|\b(?:pounds|gbp|usd|dollars|euros)\b"
    r"|\bper (?:year|annum|hour)\b|\b\d[\d,.]*k?\s?a year\b"
    r"|\bsalar(?:y|ies) of\b"
    r"|\b\d+\s?(?:%|percent|per cent)\s?(?:growth|increase|of jobs|more)",
    re.IGNORECASE,
)


def find_unsupported_figures(text):
    """Rule-based check used by the review step: salary / job-market figures."""
    return _MONEY.findall(text)
