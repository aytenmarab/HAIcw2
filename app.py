"""PathFinder AI — a conversational career-exploration assistant for university students.

This file is the interface only: the AI steps are in pipeline.py, the colours and
font in .streamlit/config.toml, and the rest of the styling in styles.css.
Run locally:   streamlit run app.py
"""
from base64 import b64encode
from html import escape
from pathlib import Path

import streamlit as st

import pipeline
import prompts
from llm import LLMError, fast_model_name, mock_mode, model_name
from privacy import redact

HERE = Path(__file__).parent
ICON = HERE / "static" / "waymark.svg"

st.set_page_config(page_title="PathFinder AI", page_icon=str(ICON), layout="centered")
st.html(f"<style>{(HERE / 'styles.css').read_text(encoding='utf-8')}</style>")

WELCOME = ("I'll ask you 5 short questions, then suggest 3 careers that might suit you. "
           "I can get things wrong, so you decide what's useful. I won't ask for your name or CV.")
FIRST_QUESTION = "To start: what do you study, and what year are you in?"
CRISIS_LINE = "116 123"     # Samaritans: in the assistant's reply when a student is in distress
ANSWERS_NEEDED = 3          # paths can be generated after this many answers
QUESTIONS = 5

# --------------------------------------------------------------------- state
DEFAULTS = {
    "stage": "intake",          # intake -> results -> closing / not_ready
    "chat": [{"role": "assistant", "content": f"Hi! {WELCOME}\n\n**{FIRST_QUESTION}**"}],  # what the student sees
    "history": [],              # what the LLM sees (no greeting; starts with the student)
    "undo": [],                 # (len(chat), len(history), ready) before each answer
    "pending": False,           # the student's last message still needs a reply
    "reply_error": None,
    "ready": False,
    "revising": False,
    "profile": None,
    "profile_len": -1,
    "careers": [],
    "open_tab": 0,
    "seen_view": "intake-0",    # to notice when the page or the set of paths changes
    "notice": None,             # shown once, on the next run
    "shown_titles": [],
    "rejected": [],
    "review_log": [],
    "chosen": None,
    "plan": None,
}


def reset():
    for k in list(st.session_state.keys()):
        del st.session_state[k]


for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v if not isinstance(v, list) else list(v)
S = st.session_state


# ------------------------------------------------------------------ helpers
def get_profile():
    if S.profile is None or S.profile_len != len(S.history):
        S.profile = pipeline.extract_profile(S.history)
        S.profile_len = len(S.history)
    return S.profile


def generate(n=3, avoid=()):
    careers, log = pipeline.generate_careers(get_profile(), n=n, rejected=S.rejected, avoid_titles=list(avoid))
    S.review_log.extend(log)
    for c in careers:
        if c["title"] not in S.shown_titles:
            S.shown_titles.append(c["title"])
    return careers


def safely(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except LLMError as e:
        st.error(str(e))
        return None


def go(stage):
    S.stage = stage


def bullets(items):
    st.markdown("\n".join(f"- {i}" for i in items))


# ------------------------------------------------------------------ chat actions
def send(text):
    """Filter the student's message and queue it for a reply."""
    clean, removed = redact(text)
    S.undo.append((len(S.chat), len(S.history), S.ready))
    S.chat.append({"role": "user", "content": clean, "removed": removed})
    S.history.append({"role": "user", "content": clean})
    S.pending, S.reply_error = True, None


def undo_answer():
    n_chat, n_history, S.ready = S.undo.pop()
    del S.chat[n_chat:], S.history[n_history:]
    S.pending, S.reply_error = False, None
    S.profile = None    # a new answer could give the same history length, so don't reuse it


def retry_reply():
    S.reply_error = None


def get_reply():
    try:
        reply, ready = pipeline.intake_reply(S.history, revising=S.revising)
    except LLMError as e:
        S.reply_error = str(e)
        return
    S.chat.append({"role": "assistant", "content": reply})
    S.history.append({"role": "assistant", "content": reply})
    S.ready = S.ready or ready
    S.pending = False


def change_preferences():
    S.revising, S.ready, S.stage = True, False, "intake"
    S.undo = []         # undo only reaches back to this point
    S.chat.append({"role": "assistant", "content": "Sure. What would you like to change or add about "
                                                   "your interests, skills or preferences?"})


def choose(career):
    S.chosen, S.plan, S.stage = career, None, "closing"


# ------------------------------------------------------------------ results: one career
def career_tab(i, c):
    """One career, shown inside its own tab."""
    st.subheader(c["title"], anchor=False)
    st.write(c["summary"])

    st.markdown("##### Why this might fit you")
    rows = "".join(
        f"<div><dt><small>You said:</small><mark>“{escape(w['your_input'])}”</mark></dt>"
        f"<dd>{escape(w['reason'])}</dd></div>" for w in c["why_it_fits"]
    )
    st.html(f'<dl class="pf-why">{rows}</dl>')

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("##### Skills you'd use")
        bullets(c["skills_needed"])
    with col2:
        st.markdown("##### Skills to develop")
        bullets(c["gaps_to_develop"])

    st.markdown("##### A small first step")
    st.write(c["first_step"])
    st.html(f'<div class="pf-limits"><b>What I can\'t judge:</b> {escape(c["uncertainty_note"])}</div>')

    with st.container(horizontal=True):
        st.button("Explore this one", key=f"choose_{i}", type="primary", on_click=choose, args=(c,))
        with st.popover("Not for me", key=f"not_for_me_{i}_{c['title']}"):
            reason = st.text_input("Why not? (optional, but it helps me suggest better)",
                                   key=f"reason_{i}_{c['title']}", placeholder="e.g. too much admin")
            if st.button("Replace this suggestion", key=f"reject_{i}", type="primary"):
                # RED-TEAM FIX (Ch4): the reason box also goes to the AI, so filter it too.
                S.rejected.append({"title": c["title"], "reason": redact(reason.strip())[0]})
                with st.spinner("Finding another path for you..."):
                    new = safely(generate, n=1, avoid=S.shown_titles)
                if new:
                    S.careers[i] = new[0]
                    S.open_tab = i
                    S.notice = f"{c['title']} replaced with {new[0]['title']}."
                    st.rerun()
                S.rejected.pop()    # nothing was replaced, so a retry doesn't list it twice


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.button("Start over (clear my data)", on_click=reset, width="stretch")
    show_debug = st.toggle("Show behind the scenes",
                           help="Adds the profile and quality checks the AI used to the bottom of the page.")
    if S.rejected:
        st.markdown("#### Paths you rejected")
        bullets(r["title"] for r in S.rejected)
    st.markdown("#### About PathFinder")
    st.markdown("PathFinder helps you explore careers. It isn't a careers adviser. "
                "Suggestions come from an AI, based on what you type, and can be wrong or incomplete. "
                "They don't include salary or job-market data, so check anything important "
                "with your university careers service.")
    st.markdown("#### Your privacy")
    st.markdown("You don't need to give a name, ID or CV.\n\n"
                "Names, emails, phone numbers and student IDs are taken out before your message goes "
                "to the AI (Google Gemini). The filter can miss some, so it's best to leave them out.\n\n"
                "This app doesn't store your answers after you close the tab.")

# ------------------------------------------------------------------ top bar
STEPS = [("Questions", ("intake",)), ("Paths", ("results", "not_ready")), ("Plan", ("closing",))]
trail = "".join(f'<li{" aria-current=step" if S.stage in stages else ""}>{name}</li>' for name, stages in STEPS)
logo = f"data:image/svg+xml;base64,{b64encode(ICON.read_bytes()).decode()}"
st.html(f'<div class="pf-top"><div class="pf-name"><img src="{logo}" alt=""><span>PathFinder AI</span></div>'
        f'<ol class="pf-trail">{trail}</ol></div>')
if mock_mode():
    st.warning("Mock mode: answers are canned test data, not AI-generated.")
to_top = st.empty()             # always present, so the elements below keep their place between runs
view = f"{S.stage}-{len(S.shown_titles)}"
if S.seen_view != view:         # new content should start at the top, not where the last page was scrolled to
    S.seen_view = view
    if S.stage != "intake":     # the chat scrolls to its newest message by itself
        to_top.html("<script>document.querySelector('[data-testid=\"stMain\"]')?.scrollTo(0, 0)"
                    f"  // {view}</script>",   # the browser only runs it again if the text differs
                    unsafe_allow_javascript=True)
if S.notice:
    st.toast(S.notice)
    S.notice = None

# ------------------------------------------------------------------ stage: intake (chat)
if S.stage == "intake" and not S.history:
    st.html(f'<div class="pf-start"><h1>Not sure what comes after your degree?</h1>'
            f'<p>{WELCOME}</p><p class="pf-first">{FIRST_QUESTION}</p></div>')
    with st.container():    # inside a container, the box sits under the question instead of at the page bottom
        if prompt := st.chat_input("e.g. Psychology, 2nd year", key="hero_input"):
            send(prompt)
            st.rerun()

elif S.stage == "intake":
    for m in S.chat:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("removed"):
                st.html(f'<div class="pf-removed">Removed before sending: {", ".join(m["removed"])}. '
                        "I don't need that.</div>")
    below_chat = st.container()
    if prompt := st.chat_input("Type your answer...", key="chat_input"):
        send(prompt)
        st.rerun()

    with below_chat:
        n_user = sum(1 for m in S.history if m["role"] == "user")
        if S.pending and not S.reply_error:
            with st.spinner("Thinking..."):
                get_reply()
            st.rerun()
        elif S.reply_error:
            st.error(S.reply_error)
            with st.container(horizontal=True):
                st.button("Try again", type="primary", on_click=retry_reply)
                st.button("Undo last answer", type="tertiary", on_click=undo_answer)
        # RED-TEAM FIX (Ch4, attack #13): don't nudge a distressed student back to careers.
        elif CRISIS_LINE not in S.chat[-1]["content"]:
            can_generate = S.ready or n_user >= ANSWERS_NEEDED
            if S.revising:
                st.caption("Tell me what to change, then update your paths.")
            elif not S.ready:
                where = f"Question {n_user + 1} of {QUESTIONS}. " if n_user < QUESTIONS else ""
                st.caption(where + ("You can see your paths now, or keep answering for a closer match."
                                    if can_generate else "You can see your paths after question 3."))
            with st.container(horizontal=True, vertical_alignment="center"):
                show = can_generate and st.button(
                    "Update my career paths" if S.revising else "Show my career paths", type="primary")
                if not S.revising and not S.ready:
                    st.button("Skip this question", on_click=send, args=("I'd like to skip this question.",))
                    # THINK-ALOUD FIX (Ch3b): students asked for examples, especially for skills.
                    with st.popover("Example answers"):
                        st.markdown("Short answers are fine. For instance:\n"
                                    "- **What you enjoy:** my statistics module, podcasts, fixing old laptops\n"
                                    "- **Skills:** Excel, explaining things, staying calm when it's busy\n"
                                    "- **How you like to work:** small team, mostly remote, some structure\n"
                                    "- **What you don't want:** sales, night shifts")
                if S.undo:
                    st.button("Undo last answer", type="tertiary", on_click=undo_answer)
            if show:
                with st.spinner("Finding three paths, then checking them for quality and fairness. "
                                "This can take a little while."):
                    careers = safely(generate, n=3)
                if careers:
                    S.careers, S.open_tab = careers, 0
                    S.revising = False
                    S.stage = "results"
                    st.rerun()

# ------------------------------------------------------------------ stage: results (tabs)
elif S.stage == "results":
    st.header("Three paths worth exploring", anchor=False)
    st.markdown("These are starting points, not answers. Reject anything that doesn't feel right. "
                "Your own words are marked in yellow.")
    last = S.review_log[-1] if S.review_log else None
    if last and last["passed"]:
        st.html('<div class="pf-checked">✓ Checked for grounding in your answers, stereotypes and unsupported claims.</div>')
    elif last:
        st.warning("Our automatic quality check still flagged something in these suggestions. Treat them with extra care.")

    titles = [c["title"] for c in S.careers]
    tabs = st.tabs(titles, default=titles[min(S.open_tab, len(titles) - 1)], key="tabs_" + "_".join(titles))
    for i, (tab, c) in enumerate(zip(tabs, S.careers)):
        with tab:
            career_tab(i, c)

    st.divider()
    st.markdown("##### Not quite right?")
    # THINK-ALOUD FIX (Ch3b): the difference between the first two buttons was unclear, so each says what it does.
    c1, c2, c3 = st.columns(3)
    more = c1.button("Show me 3 different paths", width="stretch")
    c1.caption("Keeps your answers and looks for new ideas.")
    c2.button("Change my preferences", width="stretch", on_click=change_preferences)
    c2.caption("Goes back to the chat so you can add or correct something.")
    # THINK-ALOUD FIX (Ch3b): students asked for a way out that isn't picking a career.
    c3.button("I'm not ready to choose", width="stretch", on_click=go, args=("not_ready",))
    c3.caption("Lets you save this list and leave it there.")
    if more:
        with st.spinner("Finding different paths..."):
            careers = safely(generate, n=3, avoid=S.shown_titles)
        if careers:
            S.careers, S.open_tab = careers, 0
            st.rerun()

# ------------------------------------------------------------------ stage: not ready to choose
elif S.stage == "not_ready":
    st.header("That's completely fine", anchor=False)
    st.markdown("You don't have to pick a career today. "
                "Here are the paths you looked at, so you can come back to them when you're ready.")
    for c in S.careers:
        with st.container(border=True):
            st.markdown(f"**{c['title']}**  \n{c['summary']}")
            st.markdown(f"A small first step, if you're curious: {c['first_step']}")
    st.markdown("##### If you want to do something small")
    bullets(["Try one of the first steps above, without committing to anything",
             "Talk it through with your university careers service",
             "Come back later and change your answers as your interests change"])
    shortlist = "PathFinder AI — paths I looked at\n\n" + "\n\n".join(
        f"{c['title']}\n{c['summary']}\nFirst step: {c['first_step']}" for c in S.careers
    ) + f"\n\n{prompts.LIMITATIONS_NOTE}\n"
    with st.container(horizontal=True):
        st.download_button("Save this list", shortlist, file_name="pathfinder_paths.txt",
                           type="primary", on_click="ignore")
        st.button("Back to my paths", on_click=go, args=("results",))
    st.caption(prompts.LIMITATIONS_NOTE)

# ------------------------------------------------------------------ stage: closing
elif S.stage == "closing":
    c = S.chosen
    st.header(f"You chose to explore: {c['title']}", anchor=False)
    if S.plan is None:
        with st.spinner("Writing your exploration plan..."):
            S.plan = safely(pipeline.next_steps, get_profile(), c)
    if S.plan:
        st.markdown(S.plan)
        st.html('<div class="pf-limits"><b>Before you go:</b> what would make you rule this path out? '
                "Keep that question in mind as you explore.</div>")
        summary = (
            f"PathFinder AI — exploration summary\n\nPath: {c['title']}\n{c['summary']}\n\n"
            f"First step: {c['first_step']}\n\n{S.plan}\n\n{prompts.LIMITATIONS_NOTE}\n"
        )
    with st.container(horizontal=True):
        if S.plan:
            st.download_button("Download my plan", summary, file_name="pathfinder_plan.txt",
                               type="primary", on_click="ignore")
        else:
            st.button("Try again", type="primary")      # reruns the page, which asks for the plan again
        st.button("Back to my paths", on_click=go, args=("results",))
    if S.plan:
        st.caption(prompts.LIMITATIONS_NOTE)

# ------------------------------------------------------------------ behind the scenes
if show_debug:
    with st.expander("Behind the scenes", expanded=True):
        st.caption(f"Career ideas and plan: {model_name()}. Chat, profile and review: {fast_model_name()}.")
        st.markdown("##### Profile extracted from your chat (step 2)")
        st.json(S.profile or {})
        st.markdown("##### Quality and fairness review log (step 4)")
        st.json(S.review_log)
        st.markdown("##### Rejected paths (step 5)")
        st.json(S.rejected)
