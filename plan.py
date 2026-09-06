import streamlit as st
import json
import datetime

# --- NEW: ask who's using the app before anything else runs ---
if "username" not in st.session_state:
    st.session_state.username = None

if st.session_state.username is None:
    st.title("My Study Planner")
    entered_name = st.text_input("Enter your name to load your planner")
    if st.button("Continue") and entered_name.strip():
        st.session_state.username = entered_name.strip().lower()
        st.rerun()
    st.stop()  # nothing below this runs until a name is entered
DATA_FILE = f"planner_data_{st.session_state.username}.json"   # <- CHANGED from a fixed string

st.title("My Study Planner")
st.caption("Add subjects, set your energy and free time for the day, then generate a plan.")
# ---------------------------------------------------------------
# ENERGY CONFIG
# Each energy level controls two things: how long a single focus block is,
# and how long breaks between blocks are.
# Low energy = shorter blocks with longer breaks;
# high energy = longer blocks, shorter breaks.
# ---------------------------------------------------------------
ENERGY_CONFIG = {
    "Low":    {"multiplier": 0.65,  "block_len": 25, "break_len": 5},
    "Medium": {"multiplier": 0.80, "block_len": 60, "break_len": 10},
    "High":   {"multiplier": 0.99,  "block_len": 90, "break_len": 20},
}


# ---------------------------------------------------------------
# PERSISTENCE
# ---------------------------------------------------------------
def load_subjects():
    try:
        with open(DATA_FILE, "r") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

    clean = []
    for s in data:
        if not isinstance(s, dict):
            continue
        if not isinstance(s.get("name"), str):
            continue
        if not isinstance(s.get("understanding"), int):
            continue
        clean.append(s)
    return clean


def save_subjects():
    with open(DATA_FILE, "w") as f:
        json.dump(st.session_state.subjects, f)


if "subjects" not in st.session_state or st.session_state.get("loaded_for") != st.session_state.username:
    st.session_state.subjects = load_subjects()
    st.session_state.loaded_for = st.session_state.username

if "plan" not in st.session_state:
    st.session_state.plan = None

# ---------------------------------------------------------------
# PRIORITY LOGIC
# ---------------------------------------------------------------
def days_until(deadline_str):
    deadline_date = datetime.date.fromisoformat(deadline_str)
    return (deadline_date - datetime.date.today()).days


def priority_of(subject):
    if subject["deadline"]:
        days_left = days_until(subject["deadline"])
        urgency = 1.0 if days_left <= 0 else max(0.1, min(1.0, 1 / (days_left + 1)))
    else:
        urgency = 0.15
    need = (6 - subject["understanding"]) / 5
    return 0.6 * urgency + 0.4 * need



def build_plan(subjects, energy_label, minutes_available):
    cfg = ENERGY_CONFIG[energy_label]
    capacity = round(minutes_available * cfg["multiplier"])

    # Work on a COPY of each subject with a "remaining" field we can
    # shrink as we hand out time — we don't want to touch the real
    # subject dicts in session_state while building a plan.
    pool = [dict(s, remaining=90) for s in subjects]  # 90 = placeholder total minutes needed per subject for now
    ranked = sorted(pool, key=priority_of, reverse=True)

    blocks = []
    used = 0
    safety = 0
    while used < capacity and ranked and safety < 200:
        safety += 1
        s = ranked[0]
        length = min(cfg["block_len"], s["remaining"], capacity - used)
        if length < 5:
            ranked.pop(0)
            continue
        blocks.append({"subject": s["name"], "minutes": length})
        used += length
        s["remaining"] -= length
        if s["remaining"] <= 0:
            ranked.pop(0)
        # add a break after each study block, if there's room
        if used < capacity:
            brk = min(cfg["break_len"], capacity - used)
            if brk >= 3:
                blocks.append({"subject": "Break", "minutes": brk})
                used += brk

    return capacity, blocks


# ---------------------------------------------------------------
# SUBJECTS
# ---------------------------------------------------------------
st.subheader("Add a subject")

name = st.text_input("Subject or task name")
deadline = st.date_input("Deadline", min_value=datetime.date.today())
understanding = st.slider("How well do you understand this? (1=not much, 5=very well)", 1, 5, 3)
workload_minutes = st.number_input("Estimated minutes to finish this", min_value=10, step=10, value=60)

if st.button("Add subject"):
    if name.strip() == "":
        st.warning("Give it a name first.")
    else:
        st.session_state.subjects.append({
            "name": name,
            "deadline": deadline.isoformat(),
            "understanding": understanding,
            "workload_minutes": workload_minutes,
        })
        save_subjects()
        st.success(f"Added {name}!")
        st.rerun()

if st.session_state.subjects:
    st.write("Current subjects: " + ", ".join(s["name"] for s in st.session_state.subjects))

# ---------------------------------------------------------------
# UI: ENERGY CHECK-IN
# ---------------------------------------------------------------
st.subheader("How energetic do you feel?")

energy = st.radio("Energy level", ["Low", "Medium", "High"], index=1, horizontal=True)
minutes = st.number_input("Minutes free right now", min_value=10, step=5, value=60)

if st.button("Generate plan", type="primary", disabled=not st.session_state.subjects):
    capacity, blocks = build_plan(st.session_state.subjects, energy, minutes)
    st.session_state.plan = {"capacity": capacity, "blocks": blocks}

# ---------------------------------------------------------------
# UI: SHOW THE PLAN
# ---------------------------------------------------------------
if st.session_state.plan:
    st.subheader("Your plan")
    st.caption(f"Usable capacity today: {st.session_state.plan['capacity']} min")
    for b in st.session_state.plan["blocks"]:
        if b["subject"] == "Break":
            st.markdown(f"<p style='font-size:18px'>☕ Break · {b['minutes']} min</p>", unsafe_allow_html=True)
        else:
            st.markdown(f"<p style='font-size:22px'>📘 {b['subject']} · {b['minutes']} min</p>", unsafe_allow_html=True)
    if st.button("Clear plan"):
        st.session_state.plan = None
        st.session_state.subjects = []
        st.session_state.plan = []
        st.rerun()
