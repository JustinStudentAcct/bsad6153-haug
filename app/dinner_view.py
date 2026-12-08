"""Signed-in dinner proposal controls and trace display."""

import os

import streamlit as st

from .dinner_agent import MAX_PANTRY_ITEMS, MAX_STEPS, MESSAGES, recent_runs, review_proposal, run_dinner_agent


def show_dinner_agent(read_catalog):
    st.header("Dinner agent", anchor=False)
    if not os.environ.get("AGENT_DATABASE_URL") or not os.environ.get("APP_DATABASE_URL"):
        st.info("The dinner agent is waiting for the site owner to finish setup.")
        return

    ingredients = dict(read_catalog(
        "select ingredient_key, name from public.ingredients order by name, ingredient_key"
    ))
    categories = [row[0] for row in read_catalog("select distinct category from public.recipes order by category")]
    with st.form("run_dinner_agent"):
        pantry = st.multiselect("Ingredients you have", list(ingredients), format_func=ingredients.__getitem__,
                                max_selections=MAX_PANTRY_ITEMS)
        category = st.selectbox("Category", categories, index=None, placeholder="Any category")
        submitted = st.form_submit_button("Run agent", type="primary")

    if submitted:
        with st.status("Starting dinner agent…", expanded=True) as progress:
            def show_step(name):
                progress.write(name.replace("_", " ").capitalize())

            result = run_dinner_agent(pantry, category, progress=show_step)
            progress.update(label=MESSAGES[result.reason],
                            state="complete" if result.status in ("proposed", "declined") else "error")

    flash = st.session_state.pop("dinner_review_message", None)
    if flash:
        st.info(flash)
    st.subheader("Proposals and recent runs", anchor=False)
    runs = recent_runs()
    if not runs:
        st.caption("Run the agent to draft a proposal.")
    for run in runs:
        number = run["run_id"]
        proposal_id = run["proposal_id"]
        status = run["status"] or run["run_status"]
        with st.expander(f"Run {number} · {status.capitalize()}", expanded=bool(proposal_id and status == "pending")):
            if proposal_id:
                st.text(run["content"], wrap=True)
                st.write("Evidence")
                st.json(run["evidence"], expanded=False)
                if status == "pending":
                    with st.form(f"review_proposal_{proposal_id}"):
                        note = st.text_area("Review note (optional)", max_chars=500)
                        accept, reject = st.columns(2)
                        accepted = accept.form_submit_button("Accept")
                        rejected = reject.form_submit_button("Reject")
                    if accepted or rejected:
                        choice = "accepted" if accepted else "rejected"
                        changed = review_proposal(proposal_id, choice, note)
                        st.session_state["dinner_review_message"] = (
                            f"Proposal {choice}." if changed else "Someone already reviewed this proposal."
                        )
                        st.rerun()
                elif run["reviewer_note"]:
                    st.text(run["reviewer_note"], wrap=True)
            st.write(f"Trace · {len(run['steps'])} of {MAX_STEPS} steps")
            st.json(run["steps"], expanded=False)
