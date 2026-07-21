import streamlit as st
import json
import datetime

DATA_FILE = "planner_data.json"

st.title("My Study Planner")

# ---------------------------------------------------------------
# STAGE 3: PERSISTENCE
# Save/load subjects to a plain JSON file so they survive closing
# the tab. This is just plain Python file I/O — nothing Streamlit-
# specific about load_subjects() or save_subjects() themselves.
# ---------------------------------------------------------------
def load_subjects():
    try:
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        # First time running, or the file got corrupted/deleted —
        # either way, start with an empty list instead of crashing.
        return []


def save_subjects():
    with open(DATA_FILE, "w") as f:
        # NOTE: datetime.date objects can't be saved to JSON directly,
        # so we store deadlines as plain strings (see below, where we
        # call .isoformat() before storing).
        json.dump(st.session_state.subjects, f)


# Load from disk ONCE per session, same pattern as Stage 1 — after
# this, st.session_state.subjects persists across every rerun.
if "subjects" not in st.session_state:
    st.session_state.subjects = load_subjects()


# ---------------------------------------------------------------
# STAGE 4: PRIORITY LOGIC
# Plain Python functions — no Streamlit involved. Test these by
# reading them and predicting the output before you trust them.
# ---------------------------------------------------------------
def days_until(deadline_str):
    """deadline_str is a string like '2026-08-01'. Returns how many
    days from today until that date (negative if it already passed)."""
    deadline_date = datetime.date.fromisoformat(deadline_str)
    return (deadline_date - datetime.date.today()).days


def priority_of(subject):
    """Higher number = schedule this sooner. Combines two things:
    - urgency: how close the deadline is
    - need: how far from "solid" the subject currently feels
    """
    if subject["deadline"]:
        days_left = days_until(subject["deadline"])
        if days_left <= 0:
            urgency = 1.0          # overdue or due today = max urgency
        else:
            urgency = max(0.1, min(1.0, 1 / (days_left + 1)))
    else:
        urgency = 0.15             # no deadline = low, steady urgency

    need = (6 - subject["understanding"]) / 5   # lower understanding = higher need

    return 0.6 * urgency + 0.4 * need


# ---------------------------------------------------------------
# UI — same shape as Stage 1, just calling save_subjects() any
# time the data actually changes (add or remove).
# ---------------------------------------------------------------
st.subheader("Add a subject")

name = st.text_input("Subject or task name")
deadline = st.date_input("Deadline", min_value=datetime.date.today())
understanding = st.slider("How solid do you feel on this? (1=shaky, 5=solid)", 1, 5, 3)
importance = st.slider("How important is it? (1=low stakes, 5=high stakes)", 1, 5, 3)
difficulty = st.slider("How difficult is the material? (1=easy, 5=hard)", 1, 5, 3)

if st.button("Add subject"):
    if name.strip() == "":
        st.warning("Give it a name first.")
    else:
        # A dictionary is just a labeled bundle of info about
        # one subject. We build one and add it to our list.
        new_subject = {
            "name": name,
            "deadline": deadline,
            "understanding": understanding,
            "importance": importance,
            "difficulty": difficulty,
        }
        st.session_state.subjects.append(new_subject)
        st.success(f"Added {name}!")
        st.rerun()

st.subheader("Your subjects, sorted by priority")

if len(st.session_state.subjects) == 0:
    st.write("Nothing added yet.")
else:
    # sorted() with key=priority_of and reverse=True puts the
    # highest-priority subject first, without changing the
    # original list's order in session_state.
    ranked = sorted(st.session_state.subjects, key=priority_of, reverse=True)

    for i, subject in enumerate(ranked):
        days_left = days_until(subject["deadline"])
        score = priority_of(subject)
        st.write(
            f"**{i + 1}. {subject['name']}** — due in {days_left} days "
            f"| understanding: {subject['understanding']}/5 "
            f"| priority score: {score:.2f}"
        )

    if st.button("Remove all (start over)"):
        st.session_state.subjects = []
        save_subjects()
        st.rerun()