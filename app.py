import streamlit as st
import json
import random
import string
from datetime import date, timedelta

st.set_page_config(page_title="Study Planner", layout="wide")

DATA_FILE = "planner_data.json"

ENERGY_CONFIG = {
    "low":    {"label": "Low",  "multiplier": 0.50, "block_len": 18, "break_len": 8},
    "medium": {"label": "Med",  "multiplier": 0.65, "block_len": 28, "break_len": 6},
    "high":   {"label": "High", "multiplier": 0.80, "block_len": 42, "break_len": 5},
}


def uid():
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=8))


# ---------------------------------------------------------------
# PERSISTENCE — save/load subjects to a plain JSON file so they
# survive closing the tab. Week plans are NOT saved, since they're
# cheap to regenerate and depend on that day's energy/time anyway.
# ---------------------------------------------------------------
def load_subjects():
    try:
        with open(DATA_FILE, "r") as f:
            return json.load(f).get("subjects", [])
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_subjects():
    try:
        with open(DATA_FILE, "w") as f:
            json.dump({"subjects": st.session_state.subjects}, f)
    except OSError:
        st.session_state.save_error = True


# ---------------------------------------------------------------
# PLANNING LOGIC
# ---------------------------------------------------------------
def priority_of(subject):
    """Higher = more urgent to schedule. Blends deadline pressure,
    stated importance, and how shaky the subject currently feels."""
    if subject["deadline"]:
        days_left = (date.fromisoformat(subject["deadline"]) - date.today()).days
        urgency = 1.0 if days_left <= 0 else max(0.1, min(1.0, 1 / (days_left + 0.6)))
    else:
        urgency = 0.15
    need = (6 - subject["understanding"]) / 5
    return 0.35 * urgency + 0.35 * (subject["importance"] / 5) + 0.30 * need


def sandwich(blocks):
    """Reorders study blocks so every hard task (difficulty > 3) has
    an easier task on each side of it, instead of hard tasks stacking
    back to back."""
    easy = sorted([b for b in blocks if b["difficulty"] <= 3], key=lambda b: b["difficulty"])
    hard = sorted([b for b in blocks if b["difficulty"] > 3], key=lambda b: -b["difficulty"])
    out, i = [], 0
    for h in hard:
        if i < len(easy):
            out.append(easy[i]); i += 1
        out.append(h)
        if i < len(easy):
            out.append(easy[i]); i += 1
    out.extend(easy[i:])
    return out


def build_day_blocks(pool, energy_key, minutes_available):
    """pool: list of subject dicts (with a 'remaining' field) that are
    still eligible on this day. Mutates 'remaining' in place as it
    allocates time, same objects are reused across the whole week."""
    cfg = ENERGY_CONFIG[energy_key]
    capacity = round((minutes_available or 0) * cfg["multiplier"])
    ranked = sorted([s for s in pool if s["remaining"] > 0], key=priority_of, reverse=True)

    study_blocks = []
    used = 0
    safety = 0
    while used < capacity and ranked and safety < 300:
        safety += 1
        s = ranked[0]
        length = min(cfg["block_len"], s["remaining"], capacity - used)
        if length < 5:
            ranked.pop(0)
            continue
        study_blocks.append({
            "id": uid(), "type": "study", "subject_id": s["id"], "subject_name": s["name"],
            "color": s["color"], "difficulty": s["difficulty"], "minutes": length,
            "done": False, "feedback": None,
        })
        used += length
        s["remaining"] -= length
        ranked.sort(key=priority_of, reverse=True)
        if s["remaining"] <= 0:
            ranked.pop(0)

    ordered = sandwich(study_blocks)
    with_breaks = []
    for idx, b in enumerate(ordered):
        with_breaks.append(b)
        if idx < len(ordered) - 1:
            with_breaks.append({"id": uid(), "type": "break", "minutes": cfg["break_len"], "done": False})

    return {"capacity": capacity, "blocks": with_breaks}


def build_week_plan(subjects, week_config):
    working = [dict(s, remaining=s["est_minutes_needed"]) for s in subjects]
    plan_by_day = {}
    for day in week_config:
        pool = [s for s in working if s["remaining"] > 0 and (not s["deadline"] or day["date"] <= s["deadline"])]
        plan_by_day[day["date"]] = build_day_blocks(pool, day["energy"], day["minutes"])
    return plan_by_day


# ---------------------------------------------------------------
# STATE SETUP — runs once per session, then persists via
# st.session_state across every rerun (every click).
# ---------------------------------------------------------------
if "subjects" not in st.session_state:
    st.session_state.subjects = load_subjects()
if "week_config" not in st.session_state:
    st.session_state.week_config = [
        {"date": (date.today() + timedelta(days=i)).isoformat(), "energy": "medium", "minutes": 60}
        for i in range(7)
    ]
if "week_plan" not in st.session_state:
    st.session_state.week_plan = None
if "selected_date" not in st.session_state:
    st.session_state.selected_date = st.session_state.week_config[0]["date"]
if "feedback_for" not in st.session_state:
    st.session_state.feedback_for = None
if "save_error" not in st.session_state:
    st.session_state.save_error = False

PALETTE = ["🟥", "🟦", "🟩", "🟨", "🟪"]

st.title("Study Planner")
st.caption("Add subjects, set your energy and free time for the week, then generate a plan.")

# ---------------------------------------------------------------
# SUBJECTS
# ---------------------------------------------------------------
st.header("Subjects")

for s in st.session_state.subjects:
    cols = st.columns([6, 1])
    with cols[0]:
        dl_text = f"due {s['deadline']}" if s["deadline"] else "no deadline"
        st.write(
            f"{PALETTE[st.session_state.subjects.index(s) % len(PALETTE)]} **{s['name']}** — {dl_text} · "
            f"understanding {s['understanding']}/5 · importance {s['importance']}/5 · "
            f"difficulty {s['difficulty']}/5 · needs {s['est_minutes_needed']}min total"
        )
    with cols[1]:
        if st.button("Remove", key=f"remove_{s['id']}"):
            st.session_state.subjects = [x for x in st.session_state.subjects if x["id"] != s["id"]]
            save_subjects()
            st.rerun()

if not st.session_state.subjects:
    st.write("No subjects yet — add one below.")

with st.expander("Add a subject", expanded=len(st.session_state.subjects) == 0):
    name = st.text_input("Subject or task name")
    deadline = st.date_input("Deadline", value=None, min_value=date.today())
    est_minutes = st.number_input("Total minutes needed before deadline", min_value=10, step=10, value=90)
    understanding = st.slider("How solid do you feel? (1=shaky, 5=solid)", 1, 5, 3)
    importance = st.slider("How important is it? (1=low stakes, 5=high stakes)", 1, 5, 3)
    difficulty = st.slider("How difficult is the material? (1=easy, 5=hard)", 1, 5, 3)

    if st.button("Add subject"):
        if not name.strip():
            st.warning("Give it a name first.")
        else:
            st.session_state.subjects.append({
                "id": uid(), "name": name.strip(),
                "deadline": deadline.isoformat() if deadline else None,
                "est_minutes_needed": est_minutes, "understanding": understanding,
                "importance": importance, "difficulty": difficulty,
                "color": PALETTE[len(st.session_state.subjects) % len(PALETTE)],
            })
            save_subjects()
            st.rerun()

if st.session_state.save_error:
    st.error("Couldn't save to disk — your subjects will disappear if you close this tab.")

# ---------------------------------------------------------------
# WEEK CONFIG
# ---------------------------------------------------------------
st.header("This week's energy & time")

day_cols = st.columns(7)
for i, day in enumerate(st.session_state.week_config):
    with day_cols[i]:
        label = date.fromisoformat(day["date"]).strftime("%a %m/%d")
        st.caption(label)
        energy = st.selectbox(
            "Energy", ["low", "medium", "high"],
            index=["low", "medium", "high"].index(day["energy"]),
            key=f"energy_{day['date']}", label_visibility="collapsed",
            format_func=lambda k: ENERGY_CONFIG[k]["label"],
        )
        minutes = st.number_input(
            "Minutes", min_value=0, step=5, value=day["minutes"],
            key=f"minutes_{day['date']}", label_visibility="collapsed",
        )
        day["energy"] = energy
        day["minutes"] = minutes

if st.button("Generate week plan", type="primary", disabled=not st.session_state.subjects):
    st.session_state.week_plan = build_week_plan(st.session_state.subjects, st.session_state.week_config)
    st.rerun()

# ---------------------------------------------------------------
# WEEK OVERVIEW + DAY DRILL-DOWN
# ---------------------------------------------------------------
if st.session_state.week_plan:
    st.header("Week overview")
    overview_cols = st.columns(7)
    for i, day in enumerate(st.session_state.week_config):
        plan = st.session_state.week_plan[day["date"]]
        with overview_cols[i]:
            label = date.fromisoformat(day["date"]).strftime("%a %m/%d")
            if st.button(label, key=f"select_{day['date']}", use_container_width=True):
                st.session_state.selected_date = day["date"]
                st.rerun()
            for b in plan["blocks"]:
                if b["type"] == "study":
                    st.caption(f"{b['color']} {b['subject_name']} · {b['minutes']}m")

    st.header(f"Day: {date.fromisoformat(st.session_state.selected_date).strftime('%A, %b %d')}")
    dates = [d["date"] for d in st.session_state.week_config]
    st.session_state.selected_date = st.selectbox(
        "Jump to day", dates, index=dates.index(st.session_state.selected_date),
        format_func=lambda d: date.fromisoformat(d).strftime("%a %m/%d"),
    )

    day_plan = st.session_state.week_plan[st.session_state.selected_date]

    if not day_plan["blocks"]:
        st.write("Nothing scheduled this day.")

    for b in day_plan["blocks"]:
        if b["type"] == "break":
            state = "✅" if b["done"] else "☕"
            st.write(f"{state} Break · {b['minutes']} min")
            continue

        box = st.container(border=True)
        with box:
            cols = st.columns([5, 2])
            with cols[0]:
                strike = "~~" if b["done"] else ""
                st.markdown(f"{strike}**{b['color']} {b['subject_name']}**{strike}")
                st.caption(f"{b['minutes']} min · difficulty {b['difficulty']}/5")
            with cols[1]:
                if b["done"]:
                    st.write("✅ done")
                elif st.session_state.feedback_for == b["id"]:
                    fb_cols = st.columns(3)
                    labels = [("Struggled", -1), ("Okay", 0), ("Nailed it", 1)]
                    for j, (lbl, delta) in enumerate(labels):
                        if fb_cols[j].button(lbl, key=f"fb_{b['id']}_{delta}"):
                            b["done"] = True
                            b["feedback"] = delta
                            if delta != 0:
                                for s in st.session_state.subjects:
                                    if s["id"] == b["subject_id"]:
                                        s["understanding"] = max(1, min(5, s["understanding"] + delta))
                                save_subjects()
                            st.session_state.feedback_for = None
                            st.rerun()
                else:
                    if st.button("Done", key=f"done_{b['id']}"):
                        st.session_state.feedback_for = b["id"]
                        st.rerun()

    st.caption(
        "Marking a block adjusts that subject's understanding rating, but the rest of the week's "
        "plan was already generated — regenerate the week plan after a few updates to reflect it."
    )