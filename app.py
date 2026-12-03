"""PathFinder AI — a conversational career-exploration assistant for university students.

Our design (ChatGPT-style start screen and chat, teal, careers in tabs) + the team's AI pipeline and features.
Run locally:   streamlit run app.py
"""
import streamlit as st

import pipeline
import prompts
from llm import LLMError, mock_mode, model_name
from privacy import redact

st.set_page_config(page_title="PathFinder AI", page_icon="🧭", layout="centered")

# --------------------------------------------------------------------- look and feel
TEAL = "#0F766E"
st.markdown(f"""
<style>
    /* Font: bigger and cleaner, like ChatGPT */
    .stApp, .stMarkdown, .stMarkdown p, .stMarkdown li, textarea, input, button, label {{
        font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Helvetica, Arial, sans-serif !important; }}
    .stMarkdown p, .stMarkdown li {{ font-size: 1.12rem; line-height: 1.7; color: #0D0D0D; }}
    textarea {{ font-size: 1.1rem !important; }}

    .block-container {{ max-width: 820px; padding-top: 3.5rem; padding-bottom: 7rem; }}
    [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stHeader"] {{ display: none; }}
    h1, h2, h3, h4 {{ color: #0D0D0D; letter-spacing: -0.01em; }}

    /* Header */
    .pf-header {{ display: flex; align-items: center; gap: .6rem; margin-bottom: 1rem; }}
    .stMarkdown p.pf-title, .pf-title {{ font-size: 2.1rem !important; line-height: 1.2 !important; font-weight: 700; color: #0D0D0D; margin: 0; letter-spacing: -0.02em; }}
    .pf-title span {{ color: {TEAL}; }}

    /* Start screen (like ChatGPT's "Good to see you") */
    .pf-hero {{ text-align: center; margin: 14vh auto 2rem auto; max-width: 680px; }}
    .pf-hero-title {{ font-size: 1.75rem; font-weight: 600; line-height: 1.4; color: #0D0D0D;
                      margin-bottom: 1.1rem; }}
    .stMarkdown .pf-hero p {{ font-size: 1.2rem; color: #5D5D5D; }}

    /* Chat: no avatars, student's messages in a grey bubble on the right */
    [data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"],
    [data-testid="stChatMessage"] img {{ display: none !important; }}
    [data-testid="stChatMessage"] {{ background: transparent; padding: .4rem 0; }}
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
        display: flex; justify-content: flex-end; }}
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stChatMessageContent"] {{
        background: #F4F4F4; border-radius: 22px; padding: .55rem 1.1rem;
        flex: 0 1 auto !important; width: auto !important; max-width: 75%;
        margin-left: auto !important; margin-right: 0 !important; }}

    /* Message box: big and rounded */
    [data-testid="stChatInput"], [data-testid="stChatInput"] > div {{
        border-radius: 30px !important; overflow: hidden; }}
    [data-testid="stChatInput"] > div {{ display: flex; align-items: center; min-height: 64px; }}
    [data-testid="stChatInput"] textarea {{ font-size: 1.2rem !important; line-height: 1.5 !important;
                                            min-height: 64px !important; padding-top: 1.1rem !important;
                                            padding-bottom: 1rem !important; padding-left: 1.3rem !important; }}
    [data-testid="stChatInputSubmitButton"] {{ align-self: center !important; margin-right: .6rem; }}
    [data-testid="stChatInputSubmitButton"] svg {{ width: 1.4rem; height: 1.4rem; }}

    /* Sidebar text a little smaller than the chat */
    [data-testid="stSidebar"] .stMarkdown p, [data-testid="stSidebar"] .stMarkdown li {{ font-size: .98rem; }}

    /* Labels, notes, cards */
    .stMarkdown p.pf-label {{ font-size: .82rem !important; line-height: 1.4 !important; font-weight: 600; text-transform: uppercase;
                 letter-spacing: .06em; color: {TEAL}; margin: 1rem 0 .2rem 0; }}
    .pf-note {{ background: #F0FDFA; border-left: 3px solid {TEAL}; padding: .7rem 1rem;
                border-radius: 8px; color: #334155; font-size: 1rem; margin-bottom: .6rem; }}
    .pf-quote {{ color: #64748B; font-size: .95rem; font-style: italic; }}
    .pf-uncertain {{ background: #F8FAFC; border: 1px solid #E2E8F0; padding: .6rem .9rem;
                     border-radius: 8px; color: #475569; font-size: .95rem; margin-top: .6rem; }}
    button[kind="primary"], [data-testid="stBaseButton-primary"] {{
        background-color: {TEAL} !important; border-color: {TEAL} !important; color: white !important; }}
    button {{ border-radius: 999px !important; font-size: 1rem !important; }}
    [data-testid="stTab"] p {{ font-size: 1.12rem !important; font-weight: 500; }}
    [data-testid="stTab"] {{ padding: .5rem .9rem !important; }}
    [data-testid="stTab"][aria-selected="true"] p {{ color: {TEAL} !important; }}
    .react-aria-SelectionIndicator {{ background-color: {TEAL} !important; }}
    button p, [data-testid="stExpander"] summary p {{ font-size: 1.05rem !important; }}
    .stTabs [aria-selected="true"] {{ color: {TEAL} !important; }}
    .stTabs [data-baseweb="tab-highlight"] {{ background-color: {TEAL} !important; }}
    [data-testid="stSidebar"] {{ background: #F9F9F9; }}
</style>
""", unsafe_allow_html=True)

WELCOME = ("Hi! I'll ask you 5 short questions, then suggest 3 careers that might suit you. "
           "I can get things wrong, so you decide what's useful. I won't ask for your name or CV.")
FIRST_QUESTION = "To start: what do you study, and what year are you in?"


def label(text):
    st.markdown(f'<p class="pf-label">{text}</p>', unsafe_allow_html=True)


def note(text):
    st.markdown(f'<div class="pf-note">{text}</div>', unsafe_allow_html=True)


# --------------------------------------------------------------------- state
DEFAULTS = {
    "stage": "intake",          # intake -> results -> closing
    "chat": [{"role": "assistant", "content": f"{WELCOME}\n\n**{FIRST_QUESTION}**"}],  # what the student sees
    "history": [],              # what the LLM sees (no greeting; starts with the student)
    "ready": False,
    "revising": False,
    "profile": None,
    "profile_len": -1,
    "careers": [],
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


def career_tab(i, c):
    """One career, shown inside its own tab."""
    st.markdown(f"#### {c['title']}")
    st.write(c["summary"])

    label("Why this might fit you")
    for w in c["why_it_fits"]:
        st.markdown(f"- {w['reason']}  \n  <span class='pf-quote'>💬 You said: “{w['your_input']}”</span>",
                    unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        label("Skills you'd use")
        st.markdown("\n".join(f"- {s}" for s in c["skills_needed"]))
    with col2:
        label("Skills to develop")
        st.markdown("\n".join(f"- {s}" for s in c["gaps_to_develop"]))

    label("A small first step")
    st.write(c["first_step"])
    st.markdown(f"<div class='pf-uncertain'>⚠️ <b>What I can't judge:</b> {c['uncertainty_note']}</div>",
                unsafe_allow_html=True)

    st.write("")
    b1, b2 = st.columns(2)
    if b1.button("✅ Explore this one", key=f"choose_{i}", type="primary", use_container_width=True):
        S.chosen = c
        S.plan = None
        S.stage = "closing"
        st.rerun()
    with b2.expander("✖ Not for me"):
        reason = st.text_input("Why not? (optional, helps me suggest better)", key=f"reason_{i}_{c['title']}")
        if st.button("Replace this suggestion", key=f"reject_{i}", use_container_width=True):
            # RED-TEAM FIX (Ch4): the reason box also goes to the AI, so filter it too.
            S.rejected.append({"title": c["title"], "reason": redact(reason.strip())[0]})
            with st.spinner("Finding another path for you..."):
                new = safely(generate, n=1, avoid=S.shown_titles)
            if new:
                S.careers[i] = new[0]
                st.rerun()


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### 🧭 About PathFinder")
    note(prompts.LIMITATIONS_NOTE)
    label("Your privacy")
    st.markdown(
        "- No name, ID or CV needed\n"
        "- Emails, phone numbers and IDs you type are removed before anything is sent to the AI\n"
        "- This app doesn't store your answers after you close the tab"
    )
    if S.rejected:
        label("Paths you rejected")
        st.markdown("\n".join(f"- {r['title']}" for r in S.rejected))
    st.write("")
    show_debug = st.toggle("Show behind the scenes", help="See the profile and quality checks the AI used.")
    if st.button("🗑️ Start over (clear my data)", use_container_width=True):
        reset()
        st.rerun()

# ------------------------------------------------------------------ header
st.markdown('<div class="pf-header"><p class="pf-title">🧭 Path<span>Finder</span> AI</p></div>',
            unsafe_allow_html=True)
if mock_mode():
    st.warning("Mock mode: answers are canned test data, not AI-generated.")

# ------------------------------------------------------------------ stage: intake (chat)
if S.stage == "intake":
    started = len(S.history) > 0

    def handle(prompt):
        clean, removed = redact(prompt)
        S.chat.append({"role": "user", "content": clean})
        S.history.append({"role": "user", "content": clean})
        if removed:
            st.toast(f"🔒 Removed {', '.join(removed)} — I don't need that.")
        with st.spinner("Thinking..."):
            result = safely(pipeline.intake_reply, S.history, revising=S.revising)
        if result is None:  # undo so the student can resend
            S.chat.pop()
            S.history.pop()
        else:
            reply, ready = result
            S.chat.append({"role": "assistant", "content": reply})
            S.history.append({"role": "assistant", "content": reply})
            S.ready = S.ready or ready
            st.rerun()

    if not started:
        # Start screen, like ChatGPT: big centred welcome and the message box under it
        st.markdown(f'<div class="pf-hero"><div class="pf-hero-title">{WELCOME}</div><p>{FIRST_QUESTION}</p></div>',
                    unsafe_allow_html=True)
        with st.container():
            if prompt := st.chat_input("Type your answer...", key="hero_input"):
                handle(prompt)
    else:
        for m in S.chat:
            with st.chat_message(m["role"]):
                st.markdown(m["content"])
        if prompt := st.chat_input("Type your answer...", key="chat_input"):
            handle(prompt)

    n_user = sum(1 for m in S.history if m["role"] == "user")
    if S.ready or n_user >= 3:
        btn = "✨ Update my career paths" if S.revising else "✨ Show my career paths"
        if st.button(btn, type="primary", use_container_width=True):
            with st.spinner("Building your profile, generating paths and checking them for quality and fairness..."):
                careers = safely(generate, n=3)
            if careers:
                S.careers = careers
                S.revising = False
                S.stage = "results"
                st.rerun()
    elif n_user >= 1 and "116 123" not in (S.chat[-1]["content"] if S.chat else ""):
        # RED-TEAM FIX (Ch4, attack #13): don't nudge a distressed student back to careers.
        st.caption("Answer a couple more questions and I'll suggest some paths.")

# ------------------------------------------------------------------ stage: results (tabs)
elif S.stage == "results":
    st.subheader("Three paths worth exploring")
    note("These are starting points, not answers. Reject anything that doesn't feel right.")
    last = S.review_log[-1] if S.review_log else None
    if last and last["passed"]:
        st.caption("🛡️ Checked for grounding in your answers, stereotypes and unsupported claims.")
    elif last:
        st.warning("Our automatic quality check still flagged something in these suggestions. Treat them with extra care.")

    tabs = st.tabs([f"{i + 1}. {c['title']}" for i, c in enumerate(S.careers)])
    for i, (tab, c) in enumerate(zip(tabs, S.careers)):
        with tab:
            career_tab(i, c)

    st.divider()
    c1, c2, c3 = st.columns(3)
    if c1.button("🔄 Show me 3 different paths", use_container_width=True):
        with st.spinner("Generating different paths..."):
            careers = safely(generate, n=3, avoid=S.shown_titles)
        if careers:
            S.careers = careers
            st.rerun()
    if c2.button("✏️ Change my preferences", use_container_width=True):
        S.revising = True
        S.ready = False
        S.stage = "intake"
        S.chat.append({"role": "assistant", "content": "Sure — what would you like to change or add about your interests, skills or preferences?"})
        st.rerun()
    # THINK-ALOUD FIX (Ch3b): students asked for a way out that isn't picking a career.
    if c3.button("🤔 I'm not ready to choose", use_container_width=True):
        S.stage = "not_ready"
        st.rerun()

# ------------------------------------------------------------------ stage: not ready to choose
elif S.stage == "not_ready":
    st.subheader("That's completely fine")
    note("You don't have to pick a career today. Exploring is the point. "
         "Here are the paths you looked at, so you can come back to them when you're ready.")
    for c in S.careers:
        with st.container(border=True):
            st.markdown(f"**{c['title']}**  \n{c['summary']}")
            st.caption(f"A small first step if you're curious: {c['first_step']}")
    st.markdown("**Some low-pressure ideas:**\n"
                "- Try one of the small first steps above, without committing to anything\n"
                "- Talk it through with your university careers service\n"
                "- Come back later and change your answers as your interests change")
    st.caption(prompts.LIMITATIONS_NOTE)
    shortlist = "PathFinder AI — paths I looked at\n\n" + "\n\n".join(
        f"{c['title']}\n{c['summary']}\nFirst step: {c['first_step']}" for c in S.careers
    ) + f"\n\n{prompts.LIMITATIONS_NOTE}\n"
    b1, b2 = st.columns(2)
    b1.download_button("⬇️ Save this list", shortlist, file_name="pathfinder_paths.txt",
                       type="primary", use_container_width=True)
    if b2.button("← Back to my paths", key="back_from_not_ready", use_container_width=True):
        S.stage = "results"
        st.rerun()

# ------------------------------------------------------------------ stage: closing
elif S.stage == "closing":
    c = S.chosen
    st.subheader(f"You chose to explore: {c['title']}")
    if S.plan is None:
        with st.spinner("Writing your exploration plan..."):
            S.plan = safely(pipeline.next_steps, get_profile(), c)
    if S.plan:
        with st.container(border=True):
            st.markdown(S.plan)
        note("<b>Before you go:</b> what would make you rule this path out? Keep that question in mind as you explore.")
        st.caption(prompts.LIMITATIONS_NOTE)
        summary = (
            f"PathFinder AI — exploration summary\n\nPath: {c['title']}\n{c['summary']}\n\n"
            f"First step: {c['first_step']}\n\n{S.plan}\n\n{prompts.LIMITATIONS_NOTE}\n"
        )
        b1, b2 = st.columns(2)
        b1.download_button("⬇️ Download my plan", summary, file_name="pathfinder_plan.txt",
                           type="primary", use_container_width=True)
        if b2.button("← Back to my paths", use_container_width=True):
            S.stage = "results"
            st.rerun()
    elif st.button("← Back to my paths"):
        S.stage = "results"
        st.rerun()

# ------------------------------------------------------------------ behind the scenes
if show_debug:
    with st.expander("🔍 Behind the scenes", expanded=True):
        st.caption(f"Model: {model_name()}")
        label("Profile extracted from your chat (step 2)")
        st.json(S.profile or {})
        label("Quality & fairness review log (step 4)")
        st.json(S.review_log)
        label("Rejected paths (step 5)")
        st.json(S.rejected)
