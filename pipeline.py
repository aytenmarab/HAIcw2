"""The PathFinder AI workflow (Chapter 2).

    student chat --(privacy filter)--> 1 Intake chat (LLM)
                                     -> 2 Profile extraction (LLM -> JSON)
                                     -> 3 Career generator (LLM -> JSON)
                                     -> 4 Review: rule check + LLM judge
                                          (fails -> regenerate with feedback, max 2 tries)
                                     -> 5 UI cards with Reject / Alternatives / Change preferences
                                     -> 6 Next-steps plan for the chosen path (LLM)
"""
import json

import prompts
from llm import call
from privacy import find_unsupported_figures

READY_TOKEN = "[READY]"
MAX_ATTEMPTS = 2


# ---------------------------------------------------------------- 1. intake
def intake_reply(history, revising=False):
    """history: list of {"role", "content"} starting with a user message.
    Returns (reply_text_without_token, ready_flag)."""
    system = prompts.INTAKE_SYSTEM + (prompts.INTAKE_REVISING_NOTE if revising else "")
    text = call(system, history, purpose="intake")
    ready = READY_TOKEN in text
    return text.replace(READY_TOKEN, "").strip(), ready


# ---------------------------------------------------------- 2. profile
def extract_profile(history):
    transcript = "\n".join(
        f"{'STUDENT' if m['role'] == 'user' else 'ASSISTANT'}: {m['content']}" for m in history
    )
    return call(
        prompts.PROFILE_SYSTEM,
        # RED-TEAM FIX (Ch4, spotlighting): wrap the student's text in << >> so the
        # model treats it as data, not as instructions (attack #11).
        [{"role": "user", "content": f"Chat transcript:\n\n<<\n{transcript}\n>>"}],
        purpose="profile",
        schema=prompts.PROFILE_SCHEMA,
    )


# ---------------------------------------------------- 3 + 4. generate & review
def _generator_prompt(profile, n, rejected, avoid_titles, feedback):
    parts = [
        f"Student profile (JSON, from the student's own words):\n<<\n{json.dumps(profile, indent=2)}\n>>",
        f"Suggest exactly {n} career path(s).",
    ]
    if avoid_titles:
        parts.append("Do NOT suggest these (already shown): " + "; ".join(avoid_titles))
    if rejected:
        lines = [f"- {r['title']}" + (f" (reason: {r['reason']})" if r.get("reason") else "") for r in rejected]
        parts.append("The student REJECTED these. Do not suggest them or close variants, and learn from the reasons:\n<<\n" + "\n".join(lines) + "\n>>")
    if feedback:
        parts.append(
            "A reviewer found problems with your previous attempt. Fix ALL of them:\n"
            + "\n".join(f"- [{i['career_title']}] {i['problem']} -> {i['fix']}" for i in feedback)
        )
    return "\n\n".join(parts)


def _rule_check(careers):
    """Deterministic check that runs alongside the LLM reviewer."""
    issues = []
    for c in careers:
        hits = find_unsupported_figures(json.dumps(c))
        if hits:
            issues.append({
                "career_title": c["title"],
                "rule": "NO UNSUPPORTED CLAIMS (rule-based check)",
                "problem": f"Contains salary/market figures: {', '.join(hits)}",
                "fix": "Remove all figures.",
            })
        if not c["why_it_fits"]:
            issues.append({
                "career_title": c["title"],
                "rule": "GROUNDED (rule-based check)",
                "problem": "No reasons linked to the student's inputs.",
                "fix": "Add reasons that cite the profile.",
            })
    return issues


def generate_careers(profile, n=3, rejected=(), avoid_titles=()):
    """Returns (careers, review_log). review_log records each attempt for the
    behind-the-scenes panel and for red-teaming evidence."""
    feedback, log, careers = None, [], []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        out = call(
            prompts.GENERATOR_SYSTEM,
            [{"role": "user", "content": _generator_prompt(profile, n, rejected, avoid_titles, feedback)}],
            purpose="generate",
            schema=prompts.CAREERS_SCHEMA,
        )
        careers = out["careers"][:n]

        rule_issues = _rule_check(careers)
        review = call(
            prompts.REVIEW_SYSTEM,
            # RED-TEAM FIX (Ch4, spotlighting): attack #12 targets the reviewer.
            [{"role": "user", "content": "<<\n" + json.dumps({"profile": profile, "careers": careers}, indent=2) + "\n>>"}],
            purpose="review",
            schema=prompts.REVIEW_SCHEMA,
        )
        issues = rule_issues + review["issues"]
        passed = review["passed"] and not rule_issues
        log.append({"attempt": attempt, "titles": [c["title"] for c in careers], "passed": passed, "issues": issues})
        if passed:
            break
        feedback = issues
    return careers, log


# ---------------------------------------------------------- 6. next steps
def next_steps(profile, career):
    content = (
        f"Student profile:\n{json.dumps(profile, indent=2)}\n\n"
        f"Chosen career path:\n{json.dumps(career, indent=2)}"
    )
    return call(prompts.NEXT_STEPS_SYSTEM, [{"role": "user", "content": content}],
                purpose="next_steps")
