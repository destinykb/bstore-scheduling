from zoneinfo import ZoneInfo
import datetime
import altair as alt
import streamlit as st

import storage
from masthead import masthead
from scheduler import generate_weekly_schedule
from styles import apply_styles
from theme import item_range
from schedule_utils import (
    apply_time_off_to_availability,
    build_empty_availability,
    build_ics_for_employee,
    build_schedule_csv,
    compute_cleaning_history,
    compute_hours_and_warnings,
    df_to_block_assignments,
    find_next_shift,
    fmt_american_ampm,
    fmt_american_compact,
    get_15min_options,
    get_day_bounds,
    get_day_date_str,
    get_open_shift_blocks,
    is_block_within_hours,
    is_slot_open,
    overlap_minutes,
    to_minutes,
    promote_due_pending_partials,
    _partial_cutoff_dt
)
from ui_blocks import (
    render_assignments_html,
    render_availability_heatmap_html,
    render_checklists,
    render_status_badge,
)
from notifications import (
    send_manager_schedule_posted_email,
    send_schedule_posted_emails,
    send_shift_dropped_email,
    send_availability_reminders
)

st.set_page_config(page_title="B-Store Schedule", page_icon="🐻", layout="wide")
apply_styles()

st.markdown(
    """
    <style>
        .gcal-table th {
            font-size: 1.12rem;
            padding: 15px 12px;
        }
        .th-date {
            font-size: 0.92rem;
            margin-top: 3px;
        }
        .gcal-table td.shift-col {
            font-size: 1.05rem;
            font-weight: 700;
            white-space: nowrap;
            padding: 14px 12px;
        }
        .emp-chip.glow-chip {
            box-shadow: 0 0 0 2.5px #FFFFFF, 0 0 12px 2px rgba(45, 69, 174, 0.42);
            transform: scale(1.03);
            font-weight: 700;
            position: relative;
            z-index: 1;
        }
        .viewing-as-banner {
            font-size: 1.08rem;
            font-weight: 700;
            color: #14215C;
            background: #EEF2FC;
            border: 1px solid #C8D5F5;
            border-radius: 10px;
            padding: 10px 16px;
            width: 100%;
            box-sizing: border-box;
            margin-top: 22px;
        }
        .gcal-wrapper {
            overflow-x: auto;
            -webkit-overflow-scrolling: touch;
            border-radius: 10px;
        }
        @media (max-width: 640px) {
            .bstore-checklists {
                font-size: 0.82rem;
                line-height: 1.3;
            }
            .bstore-checklists h3, .bstore-checklists h4 {
                font-size: 0.92rem;
                margin-bottom: 4px;
            }
            .bstore-checklists ul, .bstore-checklists ol {
                padding-left: 16px;
                margin-top: 4px;
                margin-bottom: 6px;
            }
            .bstore-checklists li {
                margin-bottom: 3px;
            }
            /* Keep the top-left "Shift" header pinned above scrolled day headers */
            .gcal-table th:first-child {
                position: sticky;
                left: 0;
                z-index: 4;
                background: #FFFFFF;
                box-shadow: 2px 0 6px -2px rgba(20, 33, 92, 0.10);
            }
            .gcal-table th {
                font-size: 0.85rem;
                padding: 10px 8px;
                white-space: nowrap;
            }
            /* Pin time column above glowing name pills + add subtle edge shadow */
            .gcal-table td.shift-col {
                font-size: 0.78rem;
                padding: 10px 8px;
                position: sticky;
                left: 0;
                background: #FFFFFF;
                z-index: 3;
                box-shadow: 2px 0 6px -2px rgba(20, 33, 92, 0.10);
            }
            /* Prevent day columns from squishing too narrowly on small screens */
            .gcal-table td:not(.shift-col) {
                min-width: 112px;
                padding: 8px 6px;
            }
            .emp-chip {
                font-size: 0.74rem;
                padding: 3px 7px;
                white-space: nowrap;
            }
            /* Slightly tighter glow scale on mobile so pills don't clip cell borders */
            .emp-chip.glow-chip {
                transform: scale(1.01);
            }
            .viewing-as-banner {
                margin-top: 8px;
                font-size: 0.92rem;
                padding: 8px 12px;
            }
            .bs-mast {
                flex-wrap: wrap;
                gap: 8px;
            }
            .bs-meta {
                text-align: left !important;
                width: 100%;
            }
        }  
            /* Faint dashed "+ Open" chip for pickup visibility */
            .open-spot-chip {
                display: inline-block;
                border: 1.5px dashed #94A3B8;
                color: #64748B;
                background: rgba(241, 245, 249, 0.55);
                border-radius: 999px;
                padding: 3px 10px;
                font-size: 0.78rem;
                font-weight: 500;
                margin: 2px 3px 2px 0;
            }

            /* Quiet the expanders so day cards stand out */
            div[data-testid="stExpander"] details {
                border: 1px solid #CBD5E1 !important;
                border-radius: 10px !important;
                background: #FFFFFF;
            }
            div[data-testid="stExpander"] summary {
                color: #334155 !important;
                font-weight: 500 !important;
            }

            /* Destructive styling for Clear Week button */
                .clear-week-wrap button {
                 color: #B91C1C !important;
                border: 1px solid #FCA5A5 !important;
                background: #FEF2F2 !important;
            }
            .clear-week-wrap button:hover:not(:disabled) {
                border-color: #DC2626 !important;
                background: #FEE2E2 !important;
            }
    </style>
    """,
    unsafe_allow_html=True,
)
def get_default_active_week(weeks: list[str], weeks_map: dict, schedules: dict, ny_tz) -> str:
    today = datetime.datetime.now(ny_tz).date()

    # 3. Otherwise, fall back to the most recently published week (or first week in the list)
    if schedules:
        return max(schedules.keys(), key=lambda w: weeks_map.get(w, datetime.date.min))
    # 2. Otherwise, if there's an upcoming week (e.g., before the semester starts), use the first one
    for w in weeks:
        start = weeks_map.get(w)
        if start and start > today:
            return w
    # 1. If today falls inside a week in WEEKS_2027, use that week
    for w in weeks:
        start = weeks_map.get(w)
        if start and start <= today <= start + datetime.timedelta(days=6):
            return w
    return weeks[0]
# ---------------------------------------------------------
# Constants & Defaults
# ---------------------------------------------------------
BARNARD_BLUE = "#2D45AE"
LIGHT_BLUE = "#9BB1F2"
NAVY = "#14215C"

NY_TZ = ZoneInfo("America/New_York")

EMOJI_OPTIONS = ["", "😄", "🐒", "📚", "🫣", "🐻", "💙", "🌟", "🩵", "🎨", "🌸", "🌿", "✨", "🍵", "🧸", "🎵", "😴", "❤️", "🤓", "😛", "😊", "💵", "🌹", "😭", "💸"]

DEFAULT_PREFS = {
    "Alex":   {"color": "#2D45AE", "emoji": ""},
    "Maya":   {"color": "#C05621", "emoji": "🌸"},
    "Jordan": {"color": "#2F855A", "emoji": "🌿"},
    "Priya":  {"color": "#6B46C1", "emoji": "✨"},
    "Sam":    {"color": "#B83280", "emoji": "🎧"},
    "Elena":  {"color": "#0987A0", "emoji": "📚"},
    "Isabelle":  {"color": "#D69E2E", "emoji": "🌟"},
    "Chloe":  {"color": "#C53030", "emoji": "🎨"},
    "Esha": {"color": "#4A5568", "emoji": "🍵"},
}
ALL_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DEFAULT_OPEN_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
DEFAULT_STAFF = ["Alex", "Maya", "Jordan", "Priya", "Sam", "Elena", "Isabelle", "Chloe", "Esha"]

DEFAULT_CLEANING_HISTORY = {
    "Alex": 2, "Maya": 2, "Jordan": 1, "Priya": 1,
    "Sam": 1, "Elena": 1, "Isabelle": 1, "Chloe": 1, "Esha": 0,
}

SLOT_LABELS = [
    "10:00", "10:30", "11:00", "11:30", "12:00", "12:30",
    "13:00", "13:30", "14:00", "14:30", "15:00", "15:30", "16:00"
]
SHIFT_GROUPS = [
    ("10:00 AM–11:30 AM", "10:00", "11:30", [0, 1, 2]),
    ("11:30 AM–1:00 PM",  "11:30", "13:00", [3, 4, 5]),
    ("1:00 PM–2:30 PM",   "13:00", "14:30", [6, 7, 8]),
    ("2:30 PM–4:30 PM",   "14:30", "16:30", [9, 10, 11, 12]),
]
SHIFT_LABELS = [g[0] for g in SHIFT_GROUPS]


MASTER_SLOTS = [f"{h:02d}:{m:02d}" for h in range(8, 20) for m in (0, 30)]


def get_2027_weeks() -> dict[str, datetime.date]:
    d = datetime.date(2027, 1, 4)
    weeks = {}
    while d.year == 2027:
        weeks[f"Week of {d.strftime('%b %-d, %Y')}"] = d
        d += datetime.timedelta(days=7)
    return weeks
WEEKS_2027_MAP = get_2027_weeks()


WEEKS_2027 = list(WEEKS_2027_MAP.keys())


def get_day_date_obj(week_label: str, day_name: str) -> datetime.date:
    monday = WEEKS_2027_MAP.get(week_label, datetime.date(2027, 1, 4))
    return monday + datetime.timedelta(days=ALL_DAYS.index(day_name))

# ---------------------------------------------------------
# App-Specific Helpers
# ---------------------------------------------------------
def set_toast(message: str) -> None:
    st.session_state.pending_toast = message


def safe_save(
    action_fn,
    *args,
    ok_msg: str = "",
    err_prefix: str = "Saved locally, Google Sheets failed",
    **kwargs,
) -> bool:
    try:
        action_fn(*args, **kwargs)
        if ok_msg:
            set_toast(ok_msg)
        return True
    except Exception as e:
        st.warning(f"{err_prefix}: {e}")
        return False


def get_week_config(week: str) -> dict:
    if week not in st.session_state.week_configs:
        st.session_state.week_configs[week] = {
            "open_days": DEFAULT_OPEN_DAYS.copy(),
            "hours": {d: ("10:00", "16:30") for d in ALL_DAYS},
            "notes": "",
        }
    return st.session_state.week_configs[week]


def get_week_status(week_label: str, open_days: list[str], cfg: dict) -> tuple[str, str, str]:
    sched = st.session_state.schedules.get(week_label)
    if not sched:
        if week_label in st.session_state.draft_schedules:
            return "Draft", "#EEF2FC", "#2D45AE"
        return "No Schedule", "#F1F5F9", "#475569"
    if get_open_shift_blocks(sched["assignments"], open_days, cfg, SHIFT_GROUPS):
        return "Needs cover", "#FEF2F2", "#9B1C1C"
    return "Published", "#E6F4EA", "#137333"


def get_overlapping_time_off(week_label: str) -> list[dict]:
    week_start = WEEKS_2027_MAP.get(week_label)
    if not week_start:
        return []
    week_end = week_start + datetime.timedelta(days=6)
    overlapping = []
    for req in st.session_state.time_off_requests:
        try:
            r_start = datetime.date.fromisoformat(req["start"])
            r_end = datetime.date.fromisoformat(req["end"])
            if r_start <= week_end and r_end >= week_start:
                overlapping.append(req)
        except Exception:
            continue
    return overlapping


def log_self_change(week_label: str, message: str) -> None:
    now_str = datetime.datetime.now(NY_TZ).strftime("%b %-d, %-I:%M %p")
    log_list = st.session_state.self_changes_log.setdefault(week_label, [])
    log_list.append(f"[{now_str}] {message}")
    try:
        storage.save_self_changes(week_label, log_list)
    except Exception:
        pass


def _ics_adapter(emp_name: str, week_label: str, assignments: dict, open_days: list[str]) -> str:
    return build_ics_for_employee(emp_name, week_label, assignments, open_days, SHIFT_GROUPS, get_day_date_obj)


def _date_str_adapter(week_label: str, day_name: str) -> str:
    return get_day_date_str(get_day_date_obj, week_label, day_name)


# ---------------------------------------------------------
# Dialogs
# ---------------------------------------------------------
# ---------------------------------------------------------
# Dialogs
# ---------------------------------------------------------
@st.dialog("Edit name tag")
def edit_name_tag_dialog(emp_name: str):
    prefs = st.session_state.employee_prefs.get(
        emp_name, {"color": BARNARD_BLUE, "emoji": ""}
    )

    col1, col2 = st.columns(2)
    with col1:
        new_color = st.color_picker(
            "Pill color", value=prefs.get("color", BARNARD_BLUE), key="tag_dlg_color"
        )
    with col2:
        cur_emoji = prefs.get("emoji", "")
        e_idx = EMOJI_OPTIONS.index(cur_emoji) if cur_emoji in EMOJI_OPTIONS else 0
        new_emoji = st.selectbox("Emoji", EMOJI_OPTIONS, index=e_idx, key="tag_dlg_emoji")

    # Live preview pill
    preview_text = f"{new_emoji} {emp_name}".strip() if new_emoji else emp_name
    st.markdown(
        f"""
        <div style="margin: 12px 0;">
            <span style="font-size:0.85rem; color:#64748B; margin-right:8px;">Preview:</span>
            <span class="emp-chip" style="background-color:{new_color}; color:#FFFFFF; font-size:0.95rem; padding:5px 12px;">
                {preview_text}
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("Save name tag", type="primary", use_container_width=True, key="tag_dlg_save"):
        st.session_state.employee_prefs[emp_name] = {"color": new_color, "emoji": new_emoji}
        if hasattr(storage, "save_employee_prefs"):
            safe_save(
                storage.save_employee_prefs,
                st.session_state.employee_prefs,
                err_prefix="Saved locally, Google Sheets save failed",
            )
        set_toast(f"Updated name tag for {emp_name}.")
        st.rerun()
@st.dialog("Edit schedule")
def manage_schedule_dialog(week_label: str, cfg: dict, target_sched: dict, target_label: str):
    st.caption(f"Editing **{target_label}** schedule for **{week_label}**")
    e_tab1, e_tab2 = st.tabs(["Manual Shift Changes", "Reassign Cleaning Shift"])

    with e_tab1:
        t_col1, t_col2 = st.columns(2)
        with t_col1:
            t_day = st.selectbox("Day", cfg["open_days"], key="mgr_dlg_day")
            t_emp = st.selectbox("Employee", st.session_state.employees, key="mgr_dlg_emp")
        with t_col2:
            t_shift = st.selectbox("Shift", SHIFT_LABELS, key="mgr_dlg_shift")
            t_action = st.selectbox("Action", ["Add", "Remove"], key="mgr_dlg_action")

        t_sub = ""
        if t_action == "Add":
            t_sub = st.text_input(
                "Custom time label (optional)",
                placeholder="e.g., (9–11:30) or (1–2)",
                key="mgr_dlg_sub",
            ).strip()
            if t_sub and not t_sub.startswith("("):
                t_sub = f"({t_sub})"

        if st.button("Apply Shift Change", type="primary", use_container_width=True, key="mgr_dlg_apply"):
            slot_list = target_sched["assignments"].setdefault((t_day, t_shift), [])
            if t_action == "Add":
                existing = next((it for it in slot_list if it["emp"] == t_emp), None)
                if existing:
                    # Update their sub_label if they're already in the slot
                    existing["sub_label"] = t_sub
                    set_toast(f"Updated {t_emp}'s time label on {t_day} {t_shift}.")
                else:
                    slot_list.append({"emp": t_emp, "sub_label": t_sub, "is_clean": False})
                    set_toast(f"Added {t_emp} {t_sub} to {t_day} {t_shift}.".replace("  ", " "))
            else:
                target_sched["assignments"][(t_day, t_shift)] = [it for it in slot_list if it["emp"] != t_emp]
                set_toast(f"Removed {t_emp} from {t_day} {t_shift}.")
            if target_label == "Published":
                safe_save(storage.save_schedule, week_label, target_sched, err_prefix="Updated locally, Google Sheets save failed")
            st.rerun()

    with e_tab2:
        clean_options = [
            (d, b_label)
            for d in cfg["open_days"]
            for b_label, b_start_s, b_end_s, _ in SHIFT_GROUPS
            if is_block_within_hours(cfg, d, b_start_s, b_end_s) and target_sched["assignments"].get((d, b_label))
        ]
        if not clean_options:
            st.caption("No staffed shift blocks available for cleaning this week.")
        else:
            cur_clean = target_sched.get("clean_key")
            default_idx = clean_options.index(cur_clean) if cur_clean in clean_options else 0
            new_clean_key = st.selectbox(
                "Move cleaning duty to",
                clean_options,
                index=default_idx,
                format_func=lambda x: f"{x[0]} ({_date_str_adapter(week_label, x[0])}) · {x[1]} — {', '.join(it['emp'] for it in target_sched['assignments'].get(x, []))}",
                key="mgr_dlg_clean_sel",
            )
            if st.button("Move Cleaning Shift", type="primary", use_container_width=True, key="mgr_dlg_clean_btn"):
                for slot_items in target_sched["assignments"].values():
                    for it in slot_items:
                        it["is_clean"] = False
                new_cleaners = []
                for it in target_sched["assignments"].get(new_clean_key, []):
                    it["is_clean"] = True
                    new_cleaners.append(it["emp"])
                target_sched["clean_key"] = new_clean_key
                target_sched["cleaners"] = new_cleaners
                target_sched["pending_clean_keys"] = []
                if target_label == "Published":
                    safe_save(storage.save_schedule, week_label, target_sched, err_prefix="Updated locally, Google Sheets save failed")
                set_toast(f"Moved cleaning shift to {new_clean_key[0]} {new_clean_key[1]}.")
                st.rerun()

@st.dialog("Time Off Notice")
def time_off_dialog(emp_name: str):
    to_c1, to_c2 = st.columns(2)
    with to_c1:
        to_start = st.date_input("Start Date", value=datetime.date(2027, 1, 11), key="to_start")
    with to_c2:
        to_end = st.date_input("End Date", value=datetime.date(2027, 1, 12), key="to_end")
    to_note = st.text_input("Note (optional)", placeholder="e.g., vacation, exams", key="to_note")
    if st.button("Submit", type="primary", use_container_width=True, key="to_submit"):
        st.session_state.time_off_requests.append({
            "emp": emp_name,
            "start": str(to_start),
            "end": str(to_end),
            "note": to_note,
        })
        if hasattr(storage, "save_time_off_requests"):
            safe_save(
                storage.save_time_off_requests,
                st.session_state.time_off_requests,
                err_prefix="Logged locally, Google Sheets save failed",
            )
        set_toast(f"Logged time-off request for {emp_name} ({to_start} to {to_end}).")
        st.rerun()

@st.dialog("Manage my shifts")
def manage_shifts_dialog(
    week_label: str,
    cfg: dict,
    assignments: dict,
    default_emp: str | None = None,
    lock_emp: bool = False,
):
    if not st.session_state.employees:
        st.caption("No employees on the roster yet.")
        return

    def _reload_latest_week(wk: str) -> dict:
        try:
            fresh_all = storage.load_all_schedules()
            if fresh_all and wk in fresh_all:
                st.session_state.schedules[wk] = fresh_all[wk]
        except Exception:
            pass
        return st.session_state.schedules.get(wk, {}).get("assignments", {})

    def _emp_week_hours(emp: str, assign: dict, open_days: list[str]) -> float:
        total = 0.0
        for d in open_days:
            for b_label, b_start_s, b_end_s, _ in SHIFT_GROUPS:
                b_start, b_end = to_minutes(b_start_s), to_minutes(b_end_s)
                for it in assign.get((d, b_label), []):
                    if it["emp"] == emp:
                        a, b = item_range(it, b_start, b_end)
                        total += (b - a) / 60.0
        return total

    if lock_emp and default_emp:
        act_emp = default_emp
        st.caption(f"Managing shifts for **{act_emp}**")
    else:
        emp_idx = st.session_state.employees.index(default_emp) if default_emp in st.session_state.employees else 0
        act_emp = st.selectbox("Your name", st.session_state.employees, index=emp_idx, key="dlg_emp")

    d_tab1, d_tab2, d_tab3, d_tab4 = st.tabs(["Drop shifts", "Pick up shifts", "Edit shift time", "Export calendar"])

    with d_tab1:
        def _fmt_my_shift(x):
            d_k, b_k = x
            match = next((it for it in assignments.get(x, []) if it["emp"] == act_emp), {})
            sub = f" {match['sub_label']}" if match.get("sub_label") else ""
            return f"{d_k} ({_date_str_adapter(week_label, d_k)}) {b_k}{sub}"

        my_shifts = [
            (d, b)
            for d in cfg["open_days"]
            for b in SHIFT_LABELS
            if any(it["emp"] == act_emp for it in assignments.get((d, b), []))
        ]
        if not my_shifts:
            st.caption("No shifts assigned this week.")
        else:
            drop_choices = st.multiselect(
                "Select shift(s) to drop",
                my_shifts,
                format_func=_fmt_my_shift,
                key="dlg_drop_choices",
            )
            drop_reason = st.text_input("Reason (optional)", placeholder="e.g., exam, appointment, out of town", key="dlg_drop_reason")
            notify_team = st.checkbox("Notify team by email", value=True, key="dlg_drop_notify")
            confirm_drop = st.checkbox(f"Confirm dropping {len(drop_choices)} selected shift(s)", key="dlg_drop_confirm", disabled=not drop_choices)
            if st.button("Confirm drop", type="primary", disabled=not (drop_choices and confirm_drop), key="dlg_drop_btn"):
                latest_assignments = _reload_latest_week(week_label)
                dropped_labels = []
                dropped_clean_slots = []

                for dc in drop_choices:
                    slot = latest_assignments.get(dc, [])
                    match = next((it for it in slot if it["emp"] == act_emp), None)
                    if not match:
                        continue
                    if match.get("is_clean"):
                        dropped_clean_slots.append(dc)
                    latest_assignments[dc] = [it for it in slot if it["emp"] != act_emp]
                    dropped_labels.append(f"{dc[0]} ({_date_str_adapter(week_label, dc[0])}) {dc[1]}")

                if not dropped_labels:
                    st.warning("Those shifts were already changed by someone else. Refreshing...")
                    st.rerun()

                if dropped_clean_slots:
                    pending = st.session_state.schedules[week_label].setdefault("pending_clean_keys", [])
                    for dc in dropped_clean_slots:
                        if list(dc) not in pending:
                            pending.append(list(dc))

                reason_note = f" (Reason: {drop_reason.strip()})" if drop_reason.strip() else ""
                clean_flag = " [NEEDS CLEANER]" if dropped_clean_slots else ""
                log_self_change(week_label, f"**{act_emp}** dropped **{', '.join(dropped_labels)}**{reason_note}{clean_flag}")
                safe_save(storage.save_schedule, week_label, st.session_state.schedules[week_label], err_prefix="Updated locally, Google Sheets save failed")

                if notify_team and not DEMO_MODE:
                    safe_save(
                        send_shift_dropped_email,
                        dropped_by=act_emp,
                        week_label=week_label,
                        dropped_shifts=dropped_labels,
                        employee_emails=st.session_state.employee_emails,
                        app_url=st.secrets.get("APP_URL", ""),
                        reason=drop_reason,
                        err_prefix="Shift(s) dropped, but email notification failed",
                    )

                set_toast(f"Dropped {len(dropped_labels)} shift(s) for {act_emp}.")
                st.rerun()

                # --- Pending partial requests for this employee ---
            my_pending = [
                (idx, r)
                for idx, r in enumerate(st.session_state.schedules.get(week_label, {}).get("pending_partials", []))
                if r["emp"] == act_emp
            ]
            if my_pending:
                st.divider()
                st.markdown("**Pending partial shift requests**")
                for idx, req in my_pending:
                    c_txt, c_btn = st.columns([3.2, 1.0])
                    with c_txt:
                        cutoff_dt = _partial_cutoff_dt(get_day_date_obj, week_label, req["day"], NY_TZ)
                        st.caption(
                            f"**{req['day']} ({_date_str_adapter(week_label, req['day'])}) {req['shift']} {req['sub_label']}** "
                            f"— auto-confirms {cutoff_dt.strftime('%a, %b %-d at 9:00 PM')}"
                        )
                    with c_btn:
                        if st.button("Cancel", key=f"cancel_pp_{week_label}_{idx}", use_container_width=True):
                            sched_obj = st.session_state.schedules[week_label]
                            sched_obj["pending_partials"] = [
                                r for i, r in enumerate(sched_obj.get("pending_partials", [])) if i != idx
                            ]
                            log_self_change(
                                week_label,
                                f"**{act_emp}** canceled pending partial request for **{req['day']} {req['shift']} {req['sub_label']}**",
                            )
                            safe_save(
                                storage.save_schedule,
                                week_label,
                                sched_obj,
                                err_prefix="Canceled locally, Google Sheets save failed",
                            )
                            set_toast(f"Canceled pending request for {req['day']} {req['shift']}.")
                            st.rerun()

    with d_tab2:
        def _has_open_gap(slot: list[dict]) -> bool:
            """True if the block has fewer than 2 people OR someone is only working a partial sub_label."""
            if len(slot) < 2:
                return True
            return any(bool(it.get("sub_label")) and not str(it.get("sub_label", "")).startswith("@") for it in slot)

        available_to_claim = [
            (d, b_label)
            for d in cfg["open_days"]
            for b_label, b_start_s, b_end_s, _ in SHIFT_GROUPS
            if is_block_within_hours(cfg, d, b_start_s, b_end_s)
            and _has_open_gap(assignments.get((d, b_label), []))
            and not any(it["emp"] == act_emp for it in assignments.get((d, b_label), []))
        ]
        if not available_to_claim:
            st.caption("No open shifts available right now.")
        else:
            def _fmt_open_shift(x):
                d_k, b_k = x
                base = f"{d_k} ({_date_str_adapter(week_label, d_k)}) {b_k}"
                slot = assignments.get(x, [])
                partials = [
                    it for it in slot
                    if it.get("sub_label") and not str(it.get("sub_label", "")).startswith("@")
                ]
                if not partials:
                    return base

                b_start_s, b_end_s = next((s, e) for lbl, s, e, _ in SHIFT_GROUPS if lbl == b_k)
                b_start, b_end = to_minutes(b_start_s), to_minutes(b_end_s)
                # Find the remaining uncovered gap around the partial shift
                p_start, p_end = item_range(partials[0], b_start, b_end)
                if p_start > b_start and p_end >= b_end:
                    gap = f"{fmt_american_compact(b_start)}–{fmt_american_compact(p_start)}"
                    return f"{d_k} ({_date_str_adapter(week_label, d_k)}) {gap} (Partial Shift)"
                if p_end < b_end and p_start <= b_start:
                    gap = f"{fmt_american_compact(p_end)}–{fmt_american_compact(b_end)}"
                    return f"{d_k} ({_date_str_adapter(week_label, d_k)}) {gap} (Partial Shift)"
                return f"{base} (gap open)"

            claim_choices = st.multiselect(
                "Select open shift(s) to pick up",
                available_to_claim,
                format_func=_fmt_open_shift,
                key="dlg_claim_choices",
            )
            partial_overrides: dict[tuple[str, str], tuple[int, int]] = {}
            if len(claim_choices) == 1:
                cc = claim_choices[0]
                d_c, b_c = cc
                b_start_s, b_end_s = next((s, e) for lbl, s, e, _ in SHIFT_GROUPS if lbl == b_c)
                o_min, c_min = get_day_bounds(cfg, d_c)
                is_first = (b_c == SHIFT_GROUPS[0][0])
                is_last = (b_c == SHIFT_GROUPS[-1][0])
                eff_s = o_min if (is_first and o_min < to_minutes(b_start_s)) else max(to_minutes(b_start_s), o_min)
                eff_e = c_min if (is_last and c_min > to_minutes(b_end_s)) else min(to_minutes(b_end_s), c_min)

                step_opts = list(range(eff_s, eff_e + 1, 15))
                take_partial = st.toggle(
                    "Pick up only part of this shift",
                    value=False,
                    key="dlg_claim_partial_toggle",
                )
                if take_partial and len(step_opts) >= 3:
                    p_c1, p_c2 = st.columns(2)
                    with p_c1:
                        p_start = st.selectbox("From", step_opts[:-1], format_func=fmt_american_ampm, key="dlg_p_start")
                    valid_ends = [t for t in step_opts if t > p_start]
                    with p_c2:
                        p_end = st.selectbox("Until", valid_ends, index=len(valid_ends) - 1,
                                             format_func=fmt_american_ampm, key="dlg_p_end")
                    partial_overrides[cc] = (p_start, p_end)
            cur_hrs = _emp_week_hours(act_emp, assignments, cfg["open_days"])
            add_hrs = sum(
                (partial_overrides[cc][1] - partial_overrides[cc][0]) / 60.0
                if cc in partial_overrides
                else (to_minutes(b_end_s) - to_minutes(b_start_s)) / 60.0
                for cc in claim_choices
                for b_label, b_start_s, b_end_s, _ in SHIFT_GROUPS
                if b_label == cc[1]
            )
            projected_hrs = cur_hrs + add_hrs
            over_limit = projected_hrs > 15.0
            if over_limit:
                st.error(f"Picking these up would put you at **{projected_hrs:.1f} hrs** (over the 15-hr weekly limit).")

            cur_slot = assignments.get(claim_choices[0], []) if len(claim_choices) == 1 else []
            is_partial_on_empty = False
            if len(claim_choices) == 1 and claim_choices[0] in partial_overrides:
                cc_only = claim_choices[0]
                cutoff_dt = _partial_cutoff_dt(get_day_date_obj, week_label, cc_only[0], NY_TZ)
                now_ny_dlg = datetime.datetime.now(NY_TZ)
                has_existing_partial = any(bool(it.get("sub_label")) for it in cur_slot)
                if not has_existing_partial and len(cur_slot) == 0 and now_ny_dlg < cutoff_dt:
                    is_partial_on_empty = True
                    st.info(
                        f"Because this full shift is currently open, your partial request will stay **pending until "
                        f"{cutoff_dt.strftime('%a, %b %-d at 9:00 PM')}**. If no one claims the full shift by then, "
                        f"it will be confirmed automatically."
                    )

            btn_label = "Submit pending partial request" if is_partial_on_empty else "Confirm pickup"
            confirm_claim = st.checkbox(
                f"Confirm {'submitting request for' if is_partial_on_empty else 'picking up'} {len(claim_choices)} selected shift(s)",
                key="dlg_claim_confirm_v2",
                disabled=not claim_choices or over_limit,
            )
            if st.button(
                    btn_label,
                    type="primary",
                    disabled=not (claim_choices and confirm_claim) or over_limit,
                    key="dlg_claim_btn",
            ):
                latest_assignments = _reload_latest_week(week_label)
                latest_hrs = _emp_week_hours(act_emp, latest_assignments, cfg["open_days"])
                pending_clean = st.session_state.schedules[week_label].setdefault("pending_clean_keys", [])
                pending_partials = st.session_state.schedules[week_label].setdefault("pending_partials", [])
                clean_key_val = st.session_state.schedules[week_label].get("clean_key")
                picked_labels = []
                requested_labels = []
                skipped = []

                for cc in claim_choices:
                    slot = latest_assignments.setdefault(cc, [])
                    if not _has_open_gap(slot) or any(it["emp"] == act_emp for it in slot):
                        skipped.append(f"{cc[0]} {cc[1]}")
                        continue
                    if cc in partial_overrides:
                        ps, pe = partial_overrides[cc]
                        blk_hrs = (pe - ps) / 60.0
                        sub_lbl = f"({fmt_american_compact(ps)}–{fmt_american_compact(pe)})"
                    else:
                        blk_hrs = next(
                            (to_minutes(b_end_s) - to_minutes(b_start_s)) / 60.0
                            for b_label, b_start_s, b_end_s, _ in SHIFT_GROUPS
                            if b_label == cc[1]
                        )
                        sub_lbl = ""

                    if latest_hrs + blk_hrs > 15.0:
                        skipped.append(f"{cc[0]} {cc[1]} (over 15 hrs)")
                        continue

                    # Full open shift + partial pickup before 9 PM night before → pending request
                    if cc in partial_overrides and is_partial_on_empty:
                        pending_partials.append({
                            "emp": act_emp,
                            "day": cc[0],
                            "shift": cc[1],
                            "sub_label": sub_lbl,
                            "created_at": datetime.datetime.now(NY_TZ).isoformat(),
                        })
                        requested_labels.append(
                            f"{cc[0]} ({_date_str_adapter(week_label, cc[0])}) {cc[1]} {sub_lbl}")
                        continue

                    # Instant pickup (full shift OR filling a gap OR after 9 PM cutoff)
                    needs_clean = list(cc) in pending_clean or (
                            clean_key_val is not None and cc == tuple(clean_key_val))
                    slot.append({"emp": act_emp, "sub_label": sub_lbl, "is_clean": needs_clean})
                    latest_hrs += blk_hrs

                    # If someone took the FULL shift, clear any pending partial requests for that slot
                    if not sub_lbl:
                        st.session_state.schedules[week_label]["pending_partials"] = [
                            r for r in pending_partials if not (r["day"] == cc[0] and r["shift"] == cc[1])
                        ]

                    if needs_clean and list(cc) in pending_clean:
                        pending_clean.remove(list(cc))
                    clean_note = " (cleaning)" if needs_clean else ""
                    partial_tag = f" {sub_lbl} [Partial]" if sub_lbl else ""
                    picked_labels.append(
                        f"{cc[0]} ({_date_str_adapter(week_label, cc[0])}) {cc[1]}{partial_tag}{clean_note}"
                    )

                if skipped:
                    st.warning(f"Skipped unavailable shift(s): {', '.join(skipped)}")
                if not picked_labels and not requested_labels:
                    st.rerun()

                if picked_labels:
                    log_self_change(week_label, f"**{act_emp}** picked up **{', '.join(picked_labels)}**")
                if requested_labels:
                    log_self_change(week_label,
                                    f"**{act_emp}** requested partial shift (pending until 9 PM night before): **{', '.join(requested_labels)}**")

                safe_save(storage.save_schedule, week_label, st.session_state.schedules[week_label],
                          err_prefix="Updated locally, Google Sheets save failed")
                set_toast(
                    "Pending partial request submitted." if requested_labels and not picked_labels else f"Picked up {len(picked_labels)} shift(s) for {act_emp}.")
                st.rerun()
    with d_tab3:
        my_shifts = [
            (d, b)
            for d in cfg["open_days"]
            for b in SHIFT_LABELS
            if any(it["emp"] == act_emp for it in assignments.get((d, b), []))
        ]
        if not my_shifts:
            st.caption("No shifts assigned this week.")
        else:
            sel_shift = st.selectbox(
                "Select shift to update",
                my_shifts,
                format_func=_fmt_my_shift,
                key="dlg_edit_time_shift",
            )
            mode = st.radio(
                "What changed?",
                ["Log late arrival (@ time)", "Adjust shift time range"],
                horizontal=True,
                key="dlg_edit_time_mode",
            )
            d_e, b_e = sel_shift
            b_start_s, b_end_s = next((s, e) for lbl, s, e, _ in SHIFT_GROUPS if lbl == b_e)
            o_min, c_min = get_day_bounds(cfg, d_e)
            is_first = (b_e == SHIFT_GROUPS[0][0])
            is_last = (b_e == SHIFT_GROUPS[-1][0])
            eff_s = o_min if (is_first and o_min < to_minutes(b_start_s)) else max(to_minutes(b_start_s), o_min)
            eff_e = c_min if (is_last and c_min > to_minutes(b_end_s)) else min(to_minutes(b_end_s), c_min)
            step_opts = list(range(eff_s, eff_e + 1, 15))

            if mode == "Log late arrival (@ time)":
                late_opts = list(range(eff_s, eff_e + 1, 5))
                late_min = st.selectbox(
                    "Actual arrival time",
                    late_opts,
                    format_func=fmt_american_ampm,
                    key="dlg_late_dropdown",
                )
                new_sub = f"@{fmt_american_compact(late_min)}"
                st.caption(f"Will show on the schedule as: **{act_emp} {new_sub}**")
            else:
                ec1, ec2 = st.columns(2)
                with ec1:
                    new_s = st.selectbox("From", step_opts[:-1], format_func=fmt_american_ampm, key="dlg_edit_s")
                valid_ends = [t for t in step_opts if t > new_s]
                with ec2:
                    new_e = st.selectbox("Until", valid_ends, index=len(valid_ends) - 1, format_func=fmt_american_ampm,
                                         key="dlg_edit_e")
                new_sub = f"({fmt_american_compact(new_s)}–{fmt_american_compact(new_e)})"
                st.caption(f"Will show on the schedule as: **{act_emp} {new_sub}**")

            if st.button("Save time update", type="primary", use_container_width=True, key="dlg_edit_time_btn"):
                latest_assignments = _reload_latest_week(week_label)
                slot = latest_assignments.get(sel_shift, [])
                match = next((it for it in slot if it["emp"] == act_emp), None)
                if not match:
                    st.warning("Could not find that shift. Refreshing...")
                    st.rerun()
                old_sub = match.get("sub_label", "")
                match["sub_label"] = new_sub
                log_self_change(
                    week_label,
                    f"**{act_emp}** updated time on **{d_e} {b_e}** from `{old_sub or 'full shift'}` to **`{new_sub}`**",
                )
                safe_save(
                    storage.save_schedule,
                    week_label,
                    st.session_state.schedules[week_label],
                    err_prefix="Updated locally, Google Sheets save failed",
                )
                set_toast(f"Updated {d_e} {b_e} to {new_sub}.")
                st.rerun()
    with d_tab4:
        st.caption("Download an `.ics` file to import this week's shifts into Google or Apple Calendar.")
        ics_data = _ics_adapter(act_emp, week_label, assignments, cfg["open_days"])
        st.download_button(
            label="Download My Shifts (.ics)",
            data=ics_data,
            file_name=f"bstore_{act_emp.lower()}_{week_label.replace(' ', '_').replace(',', '')}.ics",
            mime="text/calendar",
            use_container_width=True,
        )

# ---------------------------------------------------------
# Session State & Google Sheets Load
# ---------------------------------------------------------
DEFAULTS = {
    "employees": DEFAULT_STAFF.copy(),
    "employee_emails": {},
    "availability": {},
    "availability_ranges": {},
    "submitted_by_week": {},
    "schedules": {},
    "draft_schedules": {},
    "week_configs": {},
    "cleaning_history": {},
    "active_week": get_default_active_week(WEEKS_2027, WEEKS_2027_MAP, st.session_state.get("schedules", {}), NY_TZ),
    "time_off_requests": [],
    "self_changes_log": {},
    "avail_copy_ver": 0,
    "pending_toast": None,
}
for k, v in DEFAULTS.items():
    st.session_state.setdefault(k, v)
st.session_state.setdefault(
    "employee_prefs",
    {emp: DEFAULT_PREFS.get(emp, {"color": BARNARD_BLUE, "emoji": ""}).copy() for emp in st.session_state.employees},
)

if "db_loaded" not in st.session_state:
    try:
        if hasattr(storage, "load_all_availability_ranges"):
            st.session_state.availability_ranges = storage.load_all_availability_ranges()
        if hasattr(storage, "load_employees"):
            loaded_emps = storage.load_employees()
            if loaded_emps:
                st.session_state.employees = loaded_emps
        if hasattr(storage, "load_employee_emails"):
            st.session_state.employee_emails = storage.load_employee_emails()
        avail, subs = storage.load_all_availability()
        if avail:
            st.session_state.availability = avail
        if subs:
            st.session_state.submitted_by_week = subs
        loaded_scheds = storage.load_all_schedules()
        if isinstance(loaded_scheds, dict):
            st.session_state.schedules = {
                k: v for k, v in loaded_scheds.items()
                if isinstance(v, dict) and isinstance(v.get("assignments"), dict)
            }
        loaded_cfgs = storage.load_all_week_configs()
        if loaded_cfgs:
            st.session_state.week_configs = loaded_cfgs
        loaded_prefs = storage.load_employee_prefs()
        if loaded_prefs:
            st.session_state.employee_prefs = loaded_prefs
        if hasattr(storage, "load_time_off_requests"):
            st.session_state.time_off_requests = storage.load_time_off_requests()
        if hasattr(storage, "load_all_self_changes"):
            st.session_state.self_changes_log = storage.load_all_self_changes()
    except Exception as e:
        st.warning(f"Could not connect to Google Sheets ({e}). Using local session state.")
    st.session_state.cleaning_history = compute_cleaning_history(
        st.session_state.schedules, st.session_state.employees
    )
    st.session_state.db_loaded = True
    promoted_partials = promote_due_pending_partials(
        st.session_state.schedules, get_day_date_obj, NY_TZ
    )
    for wk_lbl, req in promoted_partials:
        log_self_change(
            wk_lbl,
            f"**{req['emp']}**'s pending partial for **{req['day']} {req['shift']} {req['sub_label']}** was auto-confirmed at 9 PM cutoff.",
        )
        safe_save(storage.save_schedule, wk_lbl, st.session_state.schedules[wk_lbl],
                  err_prefix="Auto-confirmed locally, Google Sheets save failed")
    st.session_state.active_week = get_default_active_week(
        WEEKS_2027, WEEKS_2027_MAP, st.session_state.schedules, NY_TZ
    )

if st.session_state.pending_toast:
    st.toast(st.session_state.pending_toast)
    st.session_state.pending_toast = None


# ---------------------------------------------------------
# Store Open Check & Authentication Gate
# ---------------------------------------------------------
now = datetime.datetime.now(NY_TZ)
week = st.session_state.active_week
cfg = get_week_config(week)
mins = now.hour * 60 + now.minute
now_str = now.strftime("%a, %b %-d · %-I:%M %p")

is_open = any(
    get_day_date_obj(week, d) == now.date()
    and get_day_bounds(cfg, d)[0] <= mins < get_day_bounds(cfg, d)[1]
    for d in cfg["open_days"]
)

_raw_demo = st.secrets.get("DEMO_MODE", True)
DEMO_MODE = _raw_demo if isinstance(_raw_demo, bool) else str(_raw_demo).strip().lower() == "true"
MANAGER_EMAILS = [e.strip().lower() for e in st.secrets.get("MANAGER_EMAILS", [])]

current_user_email = None
current_user_name = None
is_manager = False

if not DEMO_MODE:
    if not st.user.is_logged_in:
        masthead(week, is_open, now_str=now_str)
        st.markdown("### Sign in to B-Store Schedule")
        st.caption("Use your Google account to view shifts, update availability, or manage the store.")
        if st.button("Sign in with Google", type="primary"):
            st.login()
        st.stop()

    current_user_email = (st.user.email or "").strip().lower()
    is_manager = current_user_email in MANAGER_EMAILS
    email_to_name = {v.strip().lower(): k for k, v in st.session_state.employee_emails.items() if v}
    current_user_name = email_to_name.get(current_user_email)

    if not is_manager and not current_user_name:
        masthead(week, is_open, now_str=now_str)
        st.error(f"Signed in as **{current_user_email}**, which isn't on the B-Store roster yet.")
        st.caption("Ask a manager to add your email in **Manager → Store settings**.")
        if st.button("Sign out"):
            st.logout()
        st.stop()

masthead(week, is_open, now_str=now_str)

if not DEMO_MODE:
    u_c1, u_c2 = st.columns([4, 1])
    with u_c1:
        st.caption(f"Signed in as **{'Manager' if is_manager else current_user_name}** ({current_user_email})")
    with u_c2:
        if st.button("Sign out", use_container_width=True):
            st.logout()

lock_to_self = (not DEMO_MODE) and (not is_manager) and bool(current_user_name)

tab1, tab2, tab3, tab4, tab5 = st.tabs(["Schedule", "Availability", "Archive", "Manager", "How to Use"])

# ---------------------------------------------------------
# TAB 1: Schedule
# ---------------------------------------------------------
with tab1:
    active_week = st.session_state.active_week
    cfg = get_week_config(active_week)
    sched_data = st.session_state.schedules.get(active_week)
    assignments = sched_data["assignments"] if sched_data else {}
    now_ny = datetime.datetime.now(NY_TZ)

    c_focus, c_manage = st.columns([4.2, 1.2])
    with c_focus:
        if lock_to_self:
            focus_emp = current_user_name
            st.markdown(f"<div class='viewing-as-banner'>Viewing as: {focus_emp}</div>", unsafe_allow_html=True)
        else:
            focus_emp = st.selectbox("Viewing as", ["All Staff"] + st.session_state.employees, key="t1_focus_emp")
    with c_manage:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        if st.button("Manage my shifts", type="primary", use_container_width=True, disabled=not bool(sched_data)):
            manage_shifts_dialog(
                active_week,
                cfg,
                assignments,
                default_emp=None if focus_emp == "All Staff" else focus_emp,
                lock_emp=lock_to_self,
            )

    if sched_data and focus_emp != "All Staff":
        ns = find_next_shift(focus_emp, now_ny, active_week, assignments, cfg["open_days"], SHIFT_GROUPS, get_day_date_obj, NY_TZ)
        if ns:
            eyebrow = "On shift right now" if ns["is_now"] else "Your next shift"
            with_str = f"with {' & '.join(ns['coworkers'])}" if ns["coworkers"] else "solo"
            clean_note = " · Cleaning shift" if ns["is_clean"] else ""
            st.markdown(
                f"""
                <div class="next-shift-hero">
                    <div class="ns-eyebrow">{eyebrow}</div>
                    <div class="ns-main">{ns['day']}, {ns['date_str']} · {ns['range_str']}</div>
                    <div class="ns-sub">{with_str} · {ns['when_str']}{clean_note}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="next-shift-hero"><div class="ns-eyebrow">Your next shift</div>'
                '<div class="ns-main">No upcoming shifts remaining this week</div></div>',
                unsafe_allow_html=True,
            )

    if sched_data:
        st.markdown(
            render_assignments_html(
                assignments, cfg["open_days"], active_week, cfg, SHIFT_GROUPS,
                st.session_state.employee_prefs, BARNARD_BLUE, get_day_date_obj, NY_TZ, focus_emp=focus_emp,
            ),
            unsafe_allow_html=True,
        )
    else:
        st.write("No schedule has been published for this week yet.")

    if cfg.get("notes"):
        st.info(f'**Weekly Notes:** {cfg["notes"]}')

    render_checklists()

# ---------------------------------------------------------
# TAB 2: Availability
# ---------------------------------------------------------
with tab2:
    if not st.session_state.employees:
        st.info("No employees have been added yet. Ask a manager to add staff in **Manager → Store settings**.")
    else:
        col1, col2, to_col, spacer, pcol1, pcol2, pcol3 = st.columns([1.3, 1.4, 0.9, 0.8, 0.45, 0.65, 1.0])
        with col1:
            if lock_to_self:
                emp_name = current_user_name
                st.markdown(
                    f"<div style='font-size:0.875rem; color:#475569; margin-bottom:4px;'>Your Name</div>"
                    f"<div style='font-weight:600; color:{NAVY}; padding:6px 0;'>{emp_name}</div>",
                    unsafe_allow_html=True,
                )
            else:
                emp_name = st.selectbox("Your Name", st.session_state.employees)
        with col2:
            selected_week = st.selectbox("Select Week", WEEKS_2027,
                                         index=WEEKS_2027.index(st.session_state.active_week))
        with to_col:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            with to_col2:
                if st.button("Time Off Notice", use_container_width=True, key="open_time_off"):
                    time_off_dialog(emp_name)  # keep the variable name your file already uses

                if st.button("Edit name tag", use_container_width=True, key="open_edit_name_tag"):
                    edit_name_tag_dialog(emp_name)  # match that exact same variable name

        if selected_week not in st.session_state.availability:
            st.session_state.availability[selected_week] = build_empty_availability(
                st.session_state.employees, ALL_DAYS, len(SLOT_LABELS)
            )

        current_avail = st.session_state.availability[selected_week]
        cfg = get_week_config(selected_week)
        open_days = cfg["open_days"]
        cur_w_idx = WEEKS_2027.index(selected_week)

        copy_col1, copy_col2, copy_col3 = st.columns([2.2, 1.2, 1.0])
        with copy_col1:
            st.caption("Enter all of your open windows for the week. Make sure to save after making any changes.")
        with copy_col2:
            if cur_w_idx > 0:
                prev_week = WEEKS_2027[cur_w_idx - 1]
                if st.button(f"Copy from {prev_week.replace('Week of ', '')}", use_container_width=True):
                    prev_avail = st.session_state.availability.get(prev_week, {})
                    for d in ALL_DAYS:
                        for s_i in range(len(SLOT_LABELS)):
                            current_avail[(emp_name, d, s_i)] = prev_avail.get((emp_name, d, s_i), False)
                    prev_ranges = st.session_state.availability_ranges.get(prev_week, {}).get(emp_name, {})
                    st.session_state.availability_ranges.setdefault(selected_week, {})[emp_name] = {d: list(w) for d, w
                                                                                                    in
                                                                                                    prev_ranges.items()}
                    st.session_state.avail_copy_ver += 1
                    set_toast(f"Copied {emp_name}'s availability from {prev_week}.")
                    st.rerun()
        with copy_col3:
            save_clicked_top = st.button("Save Changes", type="primary", use_container_width=True, key="save_avail_top")

        week_ranges = st.session_state.availability_ranges.setdefault(selected_week, {})
        emp_ranges = week_ranges.setdefault(emp_name, {})
        day_cols = st.columns(len(open_days))
        new_emp_ranges: dict[str, list[tuple[int, int]]] = {}

        for d_idx, day in enumerate(open_days):
            date_str = _date_str_adapter(selected_week, day)
            time_opts = get_15min_options(cfg, day)
            saved_day = emp_ranges.get(day, [])
            v_suffix = f"{emp_name}_{selected_week}_{day}_v{st.session_state.avail_copy_ver}"

            with day_cols[d_idx]:
                with st.container(border=True):
                    st.markdown(f"<div class='avail-day-header'>{day} · {date_str}</div>", unsafe_allow_html=True)
                    if len(time_opts) < 2:
                        st.caption("Closed")
                        new_emp_ranges[day] = []
                        continue

                    cnt_key = f"win_cnt_{v_suffix}"
                    if cnt_key not in st.session_state:
                        st.session_state[cnt_key] = max(1, min(len(saved_day), 4)) if saved_day else 1

                    is_avail = st.toggle("Available", value=bool(saved_day), key=f"rng_on_{v_suffix}")
                    day_windows: list[tuple[int, int]] = []

                    if is_avail:
                        num_windows = st.session_state[cnt_key]
                        for w_i in range(num_windows):
                            if num_windows > 1:
                                st.markdown(f"<div class='avail-shift-group'>Slot {w_i + 1}</div>", unsafe_allow_html=True)
                            def_s = saved_day[w_i][0] if w_i < len(saved_day) and saved_day[w_i][0] in time_opts[:-1] else time_opts[0]
                            def_e = saved_day[w_i][1] if w_i < len(saved_day) and saved_day[w_i][1] in time_opts else time_opts[-1]
                            s_val = st.selectbox("From", time_opts[:-1], index=time_opts[:-1].index(def_s), format_func=fmt_american_ampm, key=f"rng_s_{w_i}_{v_suffix}")
                            valid_e = [t for t in time_opts if t > s_val]
                            e_val = st.selectbox("Until", valid_e, index=valid_e.index(def_e) if def_e in valid_e else len(valid_e) - 1, format_func=fmt_american_ampm, key=f"rng_e_{w_i}_{v_suffix}")
                            day_windows.append((s_val, e_val))

                        if num_windows < 4 and st.button("+ Add Slot", key=f"add_w_{v_suffix}", use_container_width=True):
                            st.session_state[cnt_key] += 1
                            st.rerun()
                        if num_windows > 1 and st.button("Remove", key=f"rem_w_{v_suffix}", use_container_width=True):
                            st.session_state[cnt_key] -= 1
                            st.rerun()

                    new_emp_ranges[day] = day_windows

        if len(open_days) > 1:
            with st.expander("Apply to other days", expanded=False):
                ap_c1, ap_c2, ap_c3 = st.columns([1.2, 2.6, 1.2])
                with ap_c1:
                    src_day = st.selectbox("Copy from", open_days, key=f"ap_src_{emp_name}_{selected_week}")
                with ap_c2:
                    other_days = [d for d in open_days if d != src_day]
                    target_days = st.multiselect("Apply to", other_days, default=other_days, key=f"ap_tgt_{emp_name}_{selected_week}")
                with ap_c3:
                    st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                    if st.button("Apply", key=f"ap_btn_{emp_name}_{selected_week}", use_container_width=True, disabled=not target_days):
                        src_windows = list(new_emp_ranges.get(src_day, []))
                        for td in target_days:
                            td_opts = get_15min_options(cfg, td)
                            if len(td_opts) < 2:
                                emp_ranges[td] = []
                                continue
                            td_min, td_max = td_opts[0], td_opts[-1]
                            emp_ranges[td] = [(max(s_m, td_min), min(e_m, td_max)) for s_m, e_m in src_windows if max(s_m, td_min) < min(e_m, td_max)]
                        for d_k, w_list in new_emp_ranges.items():
                            if d_k not in target_days:
                                emp_ranges[d_k] = list(w_list)
                        st.session_state.avail_copy_ver += 1
                        set_toast(f"Applied {src_day}'s availability to {', '.join(target_days)}.")
                        st.rerun()

        total_avail_hrs = sum((e_m - s_m) / 60.0 for windows in new_emp_ranges.values() for s_m, e_m in windows)
        last_week_hrs = 0.0
        if cur_w_idx > 0:
            prev_wk = WEEKS_2027[cur_w_idx - 1]
            prev_sched = st.session_state.schedules.get(prev_wk)
            if prev_sched:
                prev_cfg = get_week_config(prev_wk)
                for d in prev_cfg["open_days"]:
                    for b_label, b_start_s, b_end_s, _ in SHIFT_GROUPS:
                        b_start, b_end = to_minutes(b_start_s), to_minutes(b_end_s)
                        for it in prev_sched["assignments"].get((d, b_label), []):
                            if it["emp"] == emp_name:
                                a, b = item_range(it, b_start, b_end)
                                last_week_hrs += (b - a) / 60.0

        def _fmt_hrs(val: float) -> str:
            return f"{val:.2f}".rstrip("0").rstrip(".") + " hrs"

        kpi1, kpi2 = st.columns(2)
        kpi1.metric("Hours Available This Week", _fmt_hrs(total_avail_hrs))
        kpi2.metric("Hours Assigned Last Week", _fmt_hrs(last_week_hrs) if cur_w_idx > 0 else "—")

        if save_clicked_top:
            emp_ranges.update(new_emp_ranges)
            emp_slots = {}
            for day in open_days:
                windows = new_emp_ranges[day]
                for s_idx in range(len(SLOT_LABELS)):
                    s_start = 10 * 60 + s_idx * 30
                    covered = is_slot_open(cfg, day, s_idx) and overlap_minutes(windows, s_start, s_start + 30) >= 15
                    current_avail[(emp_name, day, s_idx)] = covered
                    emp_slots[f"{day}_{s_idx}"] = covered

            st.session_state.submitted_by_week.setdefault(selected_week, set()).add(emp_name)
            try:
                storage.save_availability(selected_week, emp_name, emp_slots)
                if hasattr(storage, "save_availability_ranges"):
                    storage.save_availability_ranges(selected_week, week_ranges)
                storage.save_employee_pref(emp_name, {"color": chosen_color, "emoji": chosen_emoji})
                set_toast(f"Saved availability for {emp_name} ({selected_week}).")
                st.rerun()
            except Exception as e:
                st.warning(f"Saved locally for this session, Google Sheets failed: {e}")

# ---------------------------------------------------------
# TAB 3: Archive
# ---------------------------------------------------------
with tab3:
    st.subheader("Past Schedules")
    today_date = datetime.datetime.now(NY_TZ).date()
    past_weeks = [
        w for w in st.session_state.schedules.keys()
        if get_week_config(w)["open_days"]
        and max(get_day_date_obj(w, d) for d in get_week_config(w)["open_days"]) < today_date
    ]
    past_weeks.sort(key=lambda w: WEEKS_2027_MAP.get(w, datetime.date.min), reverse=True)

    if not past_weeks:
        st.write("No finished schedules yet.")
    else:
        chosen_week = st.selectbox("Select a Week to View", past_weeks)
        past_data = st.session_state.schedules[chosen_week]
        past_cfg = get_week_config(chosen_week)
        st.markdown(
            render_assignments_html(
                past_data["assignments"], past_cfg["open_days"], chosen_week, past_cfg,
                SHIFT_GROUPS, st.session_state.employee_prefs, BARNARD_BLUE, get_day_date_obj, NY_TZ,
            ),
            unsafe_allow_html=True,
        )
        csv_data = build_schedule_csv(past_data["assignments"], past_cfg["open_days"], chosen_week, past_cfg, SHIFT_GROUPS, get_day_date_obj)
        st.download_button(
            label="Download Schedule CSV",
            data=csv_data,
            file_name=f"bstore_{chosen_week.replace(' ', '_').replace(',', '')}.csv",
            mime="text/csv",
        )

# ---------------------------------------------------------
# TAB 4: Manager Panel
# ---------------------------------------------------------
with tab4:
    st.subheader("Manager Panel")
    expected_pw = st.secrets.get("MANAGER_PASSWORD", "")
    password = expected_pw if is_manager else st.text_input("Enter Password", type="password", placeholder="Enter manager password")

    if not expected_pw and not is_manager:
        st.error("MANAGER_PASSWORD is missing from `.streamlit/secrets.toml`.")
    elif not is_manager and password != expected_pw:
        st.caption("Enter the manager password to review briefings, build schedules, and update store settings.")
    else:
        m_c1, m_c2 = st.columns([2.2, 1.0])
        with m_c1:
            mgr_week = st.selectbox(
                "Select Week",
                WEEKS_2027,
                index=WEEKS_2027.index(st.session_state.active_week),
                key="mgr_week_select",
            )
        cfg = get_week_config(mgr_week)
        with m_c2:
            mst_label, mst_bg, mst_fg = get_week_status(mgr_week, cfg["open_days"], cfg)
            st.markdown(
                f"<div style='margin-top:30px; text-align:right;'>{render_status_badge(mst_label, mst_bg, mst_fg)}</div>",
                unsafe_allow_html=True,
            )

        mtab_overview, mtab_build, mtab_settings = st.tabs(["Overview", "Build schedule", "Store settings"])

        # --- Overview ---
        with mtab_overview:
            raw_submitted = st.session_state.submitted_by_week.get(mgr_week, set())
            submitted = {e for e in st.session_state.employees if e in raw_submitted}
            missing = [e for e in st.session_state.employees if e not in submitted]
            active_or_draft = st.session_state.schedules.get(mgr_week) or st.session_state.draft_schedules.get(mgr_week)
            open_blocks = get_open_shift_blocks(active_or_draft["assignments"], cfg["open_days"], cfg, SHIFT_GROUPS) if active_or_draft else []
            week_changes = st.session_state.self_changes_log.get(mgr_week, [])
            overlapping_to = get_overlapping_time_off(mgr_week)

            mc1, mc2, mc3, mc4 = st.columns(4)
            mc1.metric("Availability Submitted", f"{len(submitted)} / {len(st.session_state.employees)}")
            mc2.metric("Open Shifts", len(open_blocks) if active_or_draft else "—")
            mc3.metric("Time Off Notices", len(overlapping_to))
            mc4.metric("Shift Changes", len(week_changes))

            pending_clean = (active_or_draft or {}).get("pending_clean_keys", [])
            if pending_clean:
                flagged = ", ".join(f"{k[0]} {k[1]}" for k in pending_clean)
                st.warning(f"**Cleaning shift needs reassignment:** {flagged} — reassign in **Build schedule → Edit Shifts**.")
            pending_partials = (active_or_draft or {}).get("pending_partials", [])
            if pending_partials:
                pp_lines = ", ".join(f"{r['emp']} — {r['day']} {r['shift']} {r['sub_label']}" for r in pending_partials)
                st.info(f"**Pending partial requests (auto-confirm 9 PM night before):** {pp_lines}")

            d1, d2 = st.columns(2)
            with d1:
                with st.expander("Submission & Coverage Details", expanded=bool(missing or open_blocks)):
                    st.write(f"**Missing availability:** {', '.join(missing)}" if missing else "All staff have submitted availability for this week.")
                    if not active_or_draft:
                        st.write("No schedule generated yet.")
                    elif open_blocks:
                        st.write(f"**Uncovered blocks:** {', '.join(open_blocks)}")
                    else:
                        st.write("All open shift blocks are covered.")
            with d2:
                with st.expander("Time-Off Notices & Self-Made Changes", expanded=bool(overlapping_to or week_changes)):
                    if overlapping_to:
                        for r in overlapping_to:
                            note_str = f" ({r['note']})" if r.get("note") else ""
                            st.write(f"• **{r['emp']}**: {r['start']} to {r['end']}{note_str}")
                    else:
                        st.write("No overlapping time-off requests.")
                    if week_changes:
                        with st.expander(f"Self-Made Changes ({len(week_changes)})", expanded=False):
                            for entry in reversed(week_changes):
                                st.markdown(f"• {entry}")
                    else:
                        st.caption("No self-made shift changes logged for this week.")
            # --- Availability Reminders ---
            submitted_set = st.session_state.submitted_by_week.get(mgr_week, set())
            missing_emps = [e for e in st.session_state.employees if e not in submitted_set]

            if missing_emps:
                rem_c1, rem_c2 = st.columns([2.2, 1.0])
                with rem_c1:
                    st.caption(f"Missing availability for **{mgr_week}**: {', '.join(missing_emps)}")
                with rem_c2:
                    if st.button("Send Availability Reminders", use_container_width=True,
                        key="mgr_send_reminders_btn"):
                        try:
                            sent, skipped = send_availability_reminders(
                                mgr_week, missing_emps, st.session_state.employee_emails
                            )
                            if sent:
                                st.success(f"Sent reminder(s) to: {', '.join(sent)}")
                            if skipped:
                                st.warning(f"No email on file for: {', '.join(skipped)}")
                        except Exception as e:
                            st.error(f"Could not send reminders: {e}")
            else:
                st.caption(f"✓ Everyone has submitted availability for **{mgr_week}**.")
            st.markdown("##### Availability Chart")
            st.markdown(
                render_availability_heatmap_html(
                    mgr_week, cfg, st.session_state.employees, st.session_state.availability.get(mgr_week, {}),
                    len(SLOT_LABELS), BARNARD_BLUE, NAVY, get_day_date_obj,
                ),
                unsafe_allow_html=True,
            )

            # --- Build schedule ---
            with mtab_build:
                target_label = (
                    "Draft"
                    if mgr_week in st.session_state.draft_schedules
                    else ("Published" if mgr_week in st.session_state.schedules else None)
                )
                target_sched = (
                        st.session_state.draft_schedules.get(mgr_week)
                        or st.session_state.schedules.get(mgr_week)
                )

                gen_col1, gen_col2, gen_col3, gen_col4 = st.columns([1.2, 1.2, 1.0, 1.1])
                with gen_col1:
                    if st.button("Auto-Schedule", type="primary", use_container_width=True):
                        st.session_state.cleaning_history = compute_cleaning_history(
                            st.session_state.schedules, st.session_state.employees
                        )
                        avail_with_time_off = apply_time_off_to_availability(
                            st.session_state.availability.get(mgr_week, {}),
                            mgr_week,
                            cfg["open_days"],
                            st.session_state.time_off_requests,
                            len(SLOT_LABELS),
                            get_day_date_obj,
                        )
                        df, clean_shift, cleaners, open_slots = generate_weekly_schedule(
                            employees=st.session_state.employees,
                            open_days=cfg["open_days"],
                            availability=avail_with_time_off,
                            cleaning_history=st.session_state.cleaning_history,
                            preferred_cleaning_block=None,
                        )
                        if df is None:
                            st.error("No valid schedule could be generated with the current rules.")
                        else:
                            assignments, clean_key = df_to_block_assignments(
                                df, cfg["open_days"], clean_shift, SHIFT_GROUPS
                            )
                            st.session_state.draft_schedules[mgr_week] = {
                                "assignments": assignments,
                                "clean_key": clean_key,
                                "cleaners": cleaners,
                                "open_slots": open_slots,
                                "pending_clean_keys": [],
                                "pending_partials": [],
                            }
                            set_toast("Draft generated. Review below before publishing.")
                            st.rerun()

                with gen_col2:
                    if mgr_week in st.session_state.draft_schedules:
                        if st.button("Publish & Notify", type="primary", use_container_width=True):
                            draft = st.session_state.draft_schedules.pop(mgr_week)
                            st.session_state.schedules[mgr_week] = draft
                            st.session_state.active_week = mgr_week
                            st.session_state.cleaning_history = compute_cleaning_history(
                                st.session_state.schedules, st.session_state.employees
                            )
                            safe_save(
                                storage.save_schedule,
                                mgr_week,
                                st.session_state.schedules[mgr_week],
                                err_prefix="Published locally, Google Sheets save failed",
                            )
                            if hasattr(storage, "save_cleaning_history"):
                                safe_save(
                                    storage.save_cleaning_history,
                                    st.session_state.cleaning_history,
                                    err_prefix="Published, but cleaning history save failed",
                                )

                            if not DEMO_MODE:
                                app_url = st.secrets.get("APP_URL", "")
                                week_notes = cfg.get("notes", "")
                                open_blocks = get_open_shift_blocks(
                                    st.session_state.schedules[mgr_week]["assignments"],
                                    cfg["open_days"],
                                    cfg,
                                    SHIFT_GROUPS,
                                )
                                safe_save(
                                    send_schedule_posted_emails,
                                    week_label=mgr_week,
                                    assignments=st.session_state.schedules[mgr_week]["assignments"],
                                    open_days=cfg["open_days"],
                                    shift_groups=SHIFT_GROUPS,
                                    employee_emails=st.session_state.employee_emails,
                                    get_day_date_str=_date_str_adapter,
                                    item_range_fn=item_range,
                                    to_minutes_fn=to_minutes,
                                    fmt_compact_fn=fmt_american_compact,
                                    build_ics_fn=_ics_adapter,
                                    app_url=app_url,
                                    weekly_notes=week_notes,
                                    err_prefix="Published, but employee email notifications failed",
                                )
                                safe_save(
                                    send_manager_schedule_posted_email,
                                    week_label=mgr_week,
                                    assignments=st.session_state.schedules[mgr_week]["assignments"],
                                    open_days=cfg["open_days"],
                                    shift_groups=SHIFT_GROUPS,
                                    manager_emails=MANAGER_EMAILS,
                                    get_day_date_str=_date_str_adapter,
                                    open_shift_blocks=open_blocks,
                                    weekly_notes=week_notes,
                                    app_url=app_url,
                                    err_prefix="Published, but manager summary email failed",
                                )

                            set_toast(f"Published {mgr_week}.")
                            st.rerun()
                    elif mgr_week in st.session_state.schedules:
                        if st.button("Update Schedule", type="primary", use_container_width=True):
                            safe_save(
                                storage.save_schedule,
                                mgr_week,
                                st.session_state.schedules[mgr_week],
                                ok_msg=f"Updated published schedule for {mgr_week} (no emails sent).",
                                err_prefix="Updated locally, Google Sheets save failed",
                            )
                            st.rerun()

                with gen_col3:
                    if target_sched and st.button("Edit Shifts", use_container_width=True):
                        manage_schedule_dialog(mgr_week, cfg, target_sched, target_label)

                with gen_col4:
                    if mgr_week in st.session_state.draft_schedules:
                        if st.button("Delete Draft", use_container_width=True):
                            st.session_state.draft_schedules.pop(mgr_week, None)
                            set_toast(f"Deleted draft for {mgr_week}.")
                            st.rerun()
                    elif mgr_week in st.session_state.schedules:
                        confirm_clear = st.checkbox("Confirm clear", key=f"confirm_clear_{mgr_week}")
                        st.markdown('<div class="clear-week-wrap">', unsafe_allow_html=True)
                        if st.button("Clear Week", use_container_width=True, disabled=not confirm_clear):
                            try:
                                storage.delete_schedule(mgr_week)
                                st.session_state.schedules.pop(mgr_week, None)
                                st.session_state.cleaning_history = compute_cleaning_history(
                                    st.session_state.schedules, st.session_state.employees
                                )
                                if hasattr(storage, "save_cleaning_history"):
                                    safe_save(
                                        storage.save_cleaning_history,
                                        st.session_state.cleaning_history,
                                        err_prefix="Cleared schedule, but cleaning history save failed",
                                    )
                                set_toast(f"Cleared schedule for {mgr_week}.")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Could not clear {mgr_week} from Google Sheets: {e}")
                        st.markdown("</div>", unsafe_allow_html=True)

                # --- Preview & Analytics ---
                if target_sched:
                    st.markdown(f"##### Preview ({target_label})")
                    st.markdown(
                        render_assignments_html(
                            target_sched["assignments"],
                            cfg["open_days"],
                            mgr_week,
                            cfg,
                            SHIFT_GROUPS,
                            st.session_state.employee_prefs,
                            BARNARD_BLUE,
                            get_day_date_obj,
                            NY_TZ,
                        ),
                        unsafe_allow_html=True,
                    )

                    chart_df, pre_warnings = compute_hours_and_warnings(
                        target_sched,
                        cfg["open_days"],
                        mgr_week,
                        cfg,
                        st.session_state.employees,
                        st.session_state.availability,
                        SHIFT_GROUPS,
                        len(SLOT_LABELS),
                    )
                    blockers = [w for w in pre_warnings if "Over 15-hr" in w or "uncovered" in w]
                    notices = [w for w in pre_warnings if w not in blockers]

                    if blockers:
                        st.error(f"**{len(blockers)} issue(s) to review before publishing**")
                        for w in blockers:
                            st.write(f"• {w}")
                    elif notices:
                        with st.expander(f"{len(notices)} minor notice(s) — click to review", expanded=False):
                            for w in notices:
                                st.write(f"• {w}")
                    elif target_label == "Draft":
                        st.caption("✓ Ready to publish!")

                    grouped_chart = (
                        alt.Chart(chart_df)
                        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                        .encode(
                            x=alt.X(
                                "Employee:N",
                                title="Employee",
                                sort=st.session_state.employees,
                                axis=alt.Axis(labelAngle=0),
                            ),
                            xOffset=alt.XOffset("Category:N"),
                            y=alt.Y("Hours:Q", title="Hours"),
                            color=alt.Color(
                                "Category:N",
                                scale=alt.Scale(
                                    domain=["Signed Up", "Assigned"],
                                    range=[LIGHT_BLUE, BARNARD_BLUE],
                                ),
                                legend=alt.Legend(orient="top", title=None),
                            ),
                            tooltip=[
                                alt.Tooltip("Employee:N", title="Employee"),
                                alt.Tooltip("Category:N", title="Type"),
                                alt.Tooltip("Hours:Q", title="Hours", format=".1f"),
                                alt.Tooltip("Cleaning Shifts:Q", title="Cleaning Shifts"),
                            ],
                        )
                        .properties(height=300)
                    )
                    st.altair_chart(grouped_chart, use_container_width=True)
                else:
                    st.info(f"No schedule for **{mgr_week}** yet. Click **Auto-Schedule** above to generate a draft.")
        # --- Store settings ---
        with mtab_settings:
            st.markdown("##### Store Days & Hours")
            updated_days = st.multiselect("Open Days this Week", ALL_DAYS, default=cfg["open_days"])
            updated_hours = cfg.get("hours", {d: ("10:00", "16:30") for d in ALL_DAYS}).copy()
            if updated_days:
                st.caption("Adjust store hours for selected week.")
                cols = st.columns(min(len(updated_days), 4))
                for i, day in enumerate(updated_days):
                    cur_open, cur_close = updated_hours.get(day, ("10:00", "16:30"))
                    with cols[i % len(cols)]:
                        st.markdown(f"**{day} · {_date_str_adapter(mgr_week, day)}**")
                        o_time = st.selectbox(f"{day} Open", MASTER_SLOTS, index=MASTER_SLOTS.index(cur_open) if cur_open in MASTER_SLOTS else 4, key=f"open_{mgr_week}_{day}")
                        c_time = st.selectbox(f"{day} Close", MASTER_SLOTS, index=MASTER_SLOTS.index(cur_close) if cur_close in MASTER_SLOTS else 17, key=f"close_{mgr_week}_{day}")
                        updated_hours[day] = (o_time, c_time)

            updated_notes = st.text_area("Weekly Notes (shown on Schedule tab)", value=cfg["notes"])

            if st.button("Save Week Settings", type="primary"):
                live_cfg = {"open_days": updated_days, "hours": updated_hours, "notes": updated_notes}
                st.session_state.week_configs[mgr_week] = live_cfg
                st.session_state.active_week = mgr_week
                safe_save(storage.save_week_config, mgr_week, live_cfg, ok_msg=f"Saved settings for {mgr_week}.", err_prefix="Updated locally, Google Sheets save failed")
                st.rerun()

            st.divider()
            st.markdown("##### Manage Staff Roster")
            rc1, rc2 = st.columns(2)
            with rc1:
                new_emp_name = st.text_input("Add employee", placeholder="Enter employee name", key="mgr_add_emp_input")
                new_emp_email = st.text_input("Google email (for sign-in)", placeholder="employee@barnard.edu", key="mgr_add_emp_email")
                if st.button("Add to roster", use_container_width=True):
                    cleaned = new_emp_name.strip()
                    cleaned_email = new_emp_email.strip().lower()
                    if not cleaned:
                        st.warning("Enter a name first.")
                    elif cleaned in st.session_state.employees:
                        st.warning(f"{cleaned} is already on the roster.")
                    else:
                        st.session_state.employees.append(cleaned)
                        st.session_state.employee_prefs.setdefault(cleaned, {"color": BARNARD_BLUE, "emoji": ""})
                        st.session_state.cleaning_history.setdefault(cleaned, 0)
                        if cleaned_email:
                            st.session_state.employee_emails[cleaned] = cleaned_email
                        if hasattr(storage, "save_employees"):
                            safe_save(storage.save_employees, st.session_state.employees, err_prefix="Added locally, Google Sheets save failed")
                        if cleaned_email and hasattr(storage, "save_employee_emails"):
                            safe_save(storage.save_employee_emails, st.session_state.employee_emails, err_prefix="Added locally, email save failed")
                        set_toast(f"Added {cleaned} to the roster.")
                        st.rerun()
            with rc2:
                if st.session_state.employees:
                    rem_emp = st.selectbox("Remove employee", st.session_state.employees, key="mgr_rem_emp_select")
                    confirm_rem = st.checkbox(f"Confirm removing {rem_emp}", key=f"confirm_rem_{rem_emp}")
                    if st.button("Remove from roster", use_container_width=True, disabled=not confirm_rem):
                        st.session_state.employees = [e for e in st.session_state.employees if e != rem_emp]
                        st.session_state.employee_emails.pop(rem_emp, None)
                        for w_lbl in st.session_state.submitted_by_week:
                            st.session_state.submitted_by_week[w_lbl].discard(rem_emp)
                        if hasattr(storage, "save_employees"):
                            safe_save(storage.save_employees, st.session_state.employees, err_prefix="Removed locally, Google Sheets save failed")
                        if hasattr(storage, "save_employee_emails"):
                            safe_save(storage.save_employee_emails, st.session_state.employee_emails, err_prefix="Removed locally, email save failed")
                        set_toast(f"Removed {rem_emp} from the roster.")
                        st.rerun()
                else:
                    st.caption("Roster is currently empty.")

            st.caption(f"**Current roster ({len(st.session_state.employees)}):** {', '.join(st.session_state.employees) if st.session_state.employees else 'None'}")

# ---------------------------------------------------------
# TAB 5: How to Use
# ---------------------------------------------------------
EMP_FAQS = [
    ("How do I check my shifts and who I'm working with?", "Pick your name under **Viewing as** on the Schedule tab. Your shifts will glow on the calendar, and the **Your next shift** card at the top shows who you're working with and how many days away it is."),
    ("How do I drop or pick up a shift?", "Click **Manage my shifts** on the Schedule tab. You can select one or more shifts to drop (with an optional reason and email toggle) or claim open shifts in one click."),
    ("How do I enter or copy my availability?", "Open the **Availability** tab, toggle **Available** on each day you can work, and use **From / Until** dropdowns. Use **+ Add Slot** for split windows, **Apply to other days** to repeat a day's times, or **Copy from [previous week]** to reuse last week. Click **Save Changes** when done."),
    ("How do I add my shifts to Google or Apple Calendar?", "Whenever a schedule is published, you'll receive an email with a personalized `.ics` attachment. You can also download it anytime under **Manage my shifts → Export calendar**."),
    ("How do I request time off?", "Open the **Time Off Notice** box near the top of the **Availability** tab, pick your dates and an optional note, and click **Submit**."),
]

MGR_FAQS = [
    ("How do I review availability before scheduling?", "Use the **Select Week** dropdown on the **Manager** tab to pick a week, then check the **Overview** cards for submitted counts, open shifts, time-off notices, and the coverage heatmap."),
    ("How do Auto-Schedule and Publish & Notify work?", "In **Build schedule**, click **Auto-Schedule** to create a draft. Review any warnings and the hours chart, make manual tweaks via **Edit Shifts**, then click **Publish & Notify** to post the schedule and email everyone automatically."),
    ("What if I want to update, redo, or delete a schedule?", "Click **Update Schedule** on a published week to save post-publish tweaks silently (no emails sent). Use **Delete Draft** to discard a draft, or **Clear Week** to wipe a published week and start fresh."),
    ("How do I change store hours, notes, or the staff roster?", "Go to **Manager → Store settings** to adjust open days/hours, post weekly notes, and add or remove employees (with their Google sign-in emails)."),
]

with tab5:
    st.subheader("How to Use & FAQ")
    col_emp, col_mgr = st.columns(2)
    for col, title, items in [(col_emp, "For Employees", EMP_FAQS), (col_mgr, "For Managers", MGR_FAQS)]:
        with col:
            st.markdown(f"#### {title}")
            for q, a in items:
                with st.expander(q):
                    st.write(a)