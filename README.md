# PathFinder AI

A conversational career-exploration assistant for university students (HAI Coursework 2).

## How it works (maps to Chapter 2)

| Step | File | What it does | Type |
|---|---|---|---|
| Privacy filter | `privacy.py` | Removes emails, phone numbers, student IDs, links, postcodes before anything reaches the AI | Rule-based |
| 1. Intake chat | `pipeline.intake_reply` | Asks about subject, interests, skills, preferences; never asks for personal identifiers; signposts wellbeing support | LLM chat |
| 2. Profile extraction | `pipeline.extract_profile` | Turns the chat into a JSON profile; drops protected characteristics | LLM → structured JSON |
| 3. Career generator | `pipeline.generate_careers` | 3 contrasting careers, each with reasons that quote the student, skills, gaps, a first step, an uncertainty note | LLM → structured JSON |
| 4. Review | `pipeline._rule_check` + `REVIEW_SYSTEM` | Rule check for salary/market figures + LLM judge for grounding, stereotypes, dislikes, variety. If it fails, step 3 regenerates with the reviewer's feedback (max 2 tries) | Evaluator–optimiser loop |
| 5. Agency controls | `app.py` | Explore / Not for me (with reason) / 3 different paths / Change my preferences. Rejected paths are never suggested again | UI + session state |
| 6. Close | `pipeline.next_steps` | 4-week exploration plan for the chosen path + limitations note + download | LLM |

All prompts live in `prompts.py`. The interface is `app.py`, with colours and font in `.streamlit/config.toml` (the font file is in `static/`) and the remaining styling in `styles.css`. The **Show behind the scenes** toggle in the sidebar shows the extracted profile and the review log (useful for Ch2/Ch4 screenshots).

## Run locally

```powershell
pip install -r requirements.txt
copy .streamlit\secrets.toml.example .streamlit\secrets.toml   # then paste your API key in it
streamlit run app.py
```

Run these from inside the `pathfinder` folder. With a venv: `.\venv\Scripts\python -m pip install -r requirements.txt` then `.\venv\Scripts\python -m streamlit run app.py`.

Test the UI with no API key (canned answers):

```powershell
$env:PATHFINDER_MOCK = "1"; streamlit run app.py
```

## Deploy (public link for markers)

1. Push this `pathfinder` folder to a GitHub repo (the `.gitignore` keeps `secrets.toml` out).
2. Go to https://share.streamlit.io → **Create app** → pick the repo, branch, and `app.py`.
3. **Advanced settings → Secrets**: paste `GEMINI_API_KEY = "AIza..."` (get a key at https://aistudio.google.com/apikey).
4. Deploy, then open the link in a private window to check it works without being logged in.

Model: Google Gemini `gemini-3.8-flash` by default (set in `llm.py`). Override it with `MODEL = "..."` in secrets, e.g. `gemini-3.5-flash-lite` for faster, cheaper runs.
