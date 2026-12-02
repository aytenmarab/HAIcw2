"""Canned answers for PATHFINDER_MOCK=1, so the UI can be tested without an API key.
Never used in the deployed app (the secret is not set there)."""
import re

_POOL = [
    "UX Researcher", "Data Analyst", "Science Communicator", "Policy Researcher",
    "Product Manager", "Learning Designer", "Clinical Data Coordinator", "Charity Programme Officer",
]


def _career(title):
    return {
        "title": title,
        "summary": f"(mock) {title} — a role to explore.",
        "why_it_fits": [{"reason": "You enjoy understanding people.", "your_input": "I like psychology"}],
        "skills_needed": ["Communication", "Analysis"],
        "gaps_to_develop": ["Portfolio of small projects"],
        "first_step": "Have a 20-minute chat with someone in this role.",
        "uncertainty_note": "I don't know how much you enjoy deadlines.",
    }


def mock_call(purpose, system, messages):
    last = messages[-1]["content"]
    if purpose == "intake":
        n_user = sum(1 for m in messages if m["role"] == "user")
        if n_user >= 3:
            return "Thanks! You study Psychology, like data and people, and prefer teamwork.\n[READY]"
        return f"(mock) Got it. Question {n_user + 1}: what else do you enjoy?"
    if purpose == "profile":
        return {"subject": "Psychology", "year_of_study": "2", "interests": ["data", "people"],
                "skills": ["statistics", "teamwork"], "work_preferences": ["team-based"], "dislikes": []}
    if purpose == "generate":
        n = int(re.search(r"exactly (\d+)", last).group(1))
        shown = " ".join(re.findall(r"already shown\): (.*)", last) + re.findall(r"- (.+)", last))
        titles = [t for t in _POOL if t not in shown][:n]
        return {"careers": [_career(t) for t in titles]}
    if purpose == "review":
        return {"passed": True, "issues": []}
    if purpose == "next_steps":
        return "### Your next 4 weeks\n- (mock) Talk to the careers service.\n\nThe decision is yours."
    raise ValueError(purpose)
