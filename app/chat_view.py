"""Streamlit sign-in and session-only recipe chat."""

import hashlib
import hmac
import os

import streamlit as st

from .chatbot import MAX_QUESTION_LENGTH, MAX_SESSION_MESSAGES, ask


def chat_signed_in():
    password = os.environ.get("APP_PASSWORD")
    if not password:
        st.session_state.pop("chat_auth", None)
        st.session_state.pop("chat_turns", None)
        return False
    expected = hashlib.sha256(password.encode()).digest()
    authenticated = hmac.compare_digest(st.session_state.get("chat_auth", b""), expected)
    with st.sidebar:
        if authenticated:
            if st.button("Sign out"):
                st.session_state.pop("chat_auth", None)
                st.session_state.pop("chat_turns", None)
                st.session_state.pop("dinner_review_message", None)
                st.rerun()
        else:
            st.session_state.pop("chat_auth", None)
            st.session_state.pop("chat_turns", None)
            with st.form("chat_sign_in", clear_on_submit=True):
                entered = st.text_input("Recipe chat and dinner agent password", type="password")
                if st.form_submit_button("Sign in"):
                    if hmac.compare_digest(hashlib.sha256(entered.encode()).digest(), expected):
                        st.session_state["chat_auth"] = expected
                        st.rerun()
                    st.error("That password didn't match.")
    return authenticated


def _show_answer(answer):
    with st.chat_message("assistant"):
        st.text(answer.display_text(), wrap=True)
        with st.expander("Answer trace"):
            trace = answer.trace()
            trace.pop("text")
            trace.pop("warning")
            st.json(trace)


def show_chat():
    st.header("Recipe chat", anchor=False)
    if not os.environ.get("GROQ_API_KEY"):
        st.info("Recipe chat is waiting for the site owner to finish setup.")
        return
    st.caption("Ask about recipes, ingredients, or the last catalog sync. Keep personal information out of questions.")
    turns = st.session_state.setdefault("chat_turns", [])
    for question, answer in turns:
        with st.chat_message("user"):
            st.text(question, wrap=True)
        _show_answer(answer)
    if len(turns) * 2 >= MAX_SESSION_MESSAGES:
        st.info("This session has reached its chat message limit. Start a new browser session to ask more questions.")
        return

    question = st.chat_input("Ask about the recipe catalog", max_chars=MAX_QUESTION_LENGTH)
    if question:
        with st.chat_message("user"):
            st.text(question, wrap=True)
        with st.spinner("Checking the recipe catalog…"):
            answer = ask(question, previous_questions=[previous for previous, _ in turns[-2:]])
        turns.append((question, answer))
        st.rerun()
