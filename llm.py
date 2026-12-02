"""Thin wrapper around the Google Gemini API.

Every LLM call in the app goes through `call()`, so swapping models or
providers only means changing this file.
"""
import json
import os
import time

import httpx2
import streamlit as st
from google import genai
from google.genai import errors, types

DEFAULT_MODEL = "gemini-3.8-flash"


class LLMError(Exception):
    """A user-friendly error to show in the UI."""


def _secret(name, default=None):
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:  # no secrets.toml present
        pass
    return os.environ.get(name, default)


def model_name():
    return _secret("MODEL", DEFAULT_MODEL)


def mock_mode():
    """Offline mode with canned answers, for testing the UI without an API key."""
    return str(_secret("PATHFINDER_MOCK", "0")) == "1"


@st.cache_resource
def _client():
    key = _secret("GEMINI_API_KEY")
    return genai.Client(api_key=key) if key else genai.Client()


def _contents(messages):
    """Convert our {"role": "user"/"assistant", "content"} list to Gemini's format."""
    return [
        types.Content(
            role="model" if m["role"] == "assistant" else "user",
            parts=[types.Part(text=m["content"])],
        )
        for m in messages
    ]


FALLBACK_MODEL = "gemini-3.5-flash-lite"   # lighter model used if the main one is busy

# SPEED: quick steps (chat replies, profile, review) use the fast "lite" model;
# the steps that need the best quality (career ideas, final plan) use the main model.
FAST_PURPOSES = {"intake", "profile", "review"}


def fast_model_name():
    return _secret("FAST_MODEL", FALLBACK_MODEL)


def _generate_with_retry(model, contents, config):
    """Gemini sometimes answers 503 ("overloaded") or 500. Wait and retry, then
    try the lighter fallback model once, before giving up."""
    models = [model, model, FALLBACK_MODEL]
    for attempt, m in enumerate(models):
        try:
            return _client().models.generate_content(model=m, contents=contents, config=config)
        except errors.ServerError:
            if attempt == len(models) - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
        except errors.ClientError as e:
            # SPEED: we ask for "low" thinking. If a model doesn't support that
            # setting, try once more without it.
            if e.code == 400 and config.thinking_config is not None:
                config = config.model_copy(update={"thinking_config": None})
                return _client().models.generate_content(model=m, contents=contents, config=config)
            # RED-TEAM FIX (Ch4): a 429 means this model's free quota is used up.
            # Waiting won't help, so go straight to the lighter fallback model
            # instead of showing the student an error.
            if e.code == 429 and m != FALLBACK_MODEL:
                return _client().models.generate_content(model=FALLBACK_MODEL, contents=contents, config=config)
            raise


def call(system, messages, *, purpose, schema=None):
    """Run one LLM step.

    purpose: a label (intake / profile / generate / review / next_steps) used for
             mock mode.
    schema:  a JSON schema. If given, Gemini is constrained to return JSON
             matching it and the parsed dict is returned. Otherwise returns text.
    """
    if mock_mode():
        from mock_llm import mock_call
        return mock_call(purpose, system, messages)

    config = {
        "system_instruction": system,
        "max_output_tokens": 8192,
        # SPEED: less "thinking" before answering = much faster replies.
        "thinking_config": types.ThinkingConfig(thinking_level="low"),
    }
    model = fast_model_name() if purpose in FAST_PURPOSES else model_name()
    if schema:
        config["response_mime_type"] = "application/json"
        config["response_json_schema"] = schema

    try:
        resp = _generate_with_retry(model, contents=_contents(messages),
                                    config=types.GenerateContentConfig(**config))
    except errors.ClientError as e:
        if e.code in (401, 403) or "API key" in str(e) or "API_KEY" in str(e):
            raise LLMError("The Gemini API key is missing or invalid. Ask the team to check the app's secrets.")
        if e.code == 429:
            raise LLMError("The AI service is busy or the free quota is used up. Please wait a minute and try again.")
        if e.code == 404:
            raise LLMError(f"The model '{model}' was not found. Ask the team to check MODEL / FAST_MODEL in the secrets.")
        raise LLMError(f"The AI service rejected the request ({e.code}). Please try again.")
    except errors.APIError as e:
        if e.code in (500, 503):
            raise LLMError("Google's AI service is very busy right now. Please wait a few seconds and send your message again.")
        raise LLMError(f"The AI service returned an error ({e.code}). Please try again.")
    except httpx2.TransportError:
        raise LLMError("Could not reach the AI service. Check your internet connection and try again.")

    text = (resp.text or "").strip()
    if not text:
        raise LLMError("The AI didn't return an answer (it may have been blocked by a safety filter). Try rephrasing.")
    if not schema:
        return text
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise LLMError("The AI returned an unexpected format. Please try again.")
