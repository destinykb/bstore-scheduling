import json
import gspread
import streamlit as st
from google.oauth2.service_account import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


@st.cache_resource
def get_spreadsheet():
    creds = Credentials.from_service_account_info(
        st.secrets["gcp_service_account"], scopes=SCOPES
    )
    client = gspread.authorize(creds)
    return client.open(st.secrets["GSHEET_NAME"])


def _read_kv_tab(tab_name: str) -> dict:
    """Reads a 2-column (key, json_value) tab into a Python dict."""
    ws = get_spreadsheet().worksheet(tab_name)
    rows = ws.get_all_values()
    data = {}
    for row in rows[1:]:  # Skip header row
        if len(row) >= 2 and row[0]:
            try:
                data[row[0]] = json.loads(row[1])
            except json.JSONDecodeError:
                continue
    return data


def _write_kv_row(tab_name: str, key: str, value_obj) -> None:
    """Updates an existing key row or appends a new one."""
    if str(st.secrets.get("DEMO_MODE", False)).strip().lower() == "true":
        return
    ws = get_spreadsheet().worksheet(tab_name)
    payload = json.dumps(value_obj)
    keys = ws.col_values(1)
    if not keys:
        ws.append_row(["key", "value_json"])
        ws.append_row([key, payload])
        return
    if key in keys:
        row_idx = keys.index(key) + 1
        ws.update_cell(row_idx, 2, payload)
    else:
        ws.append_row([key, payload])


# --- Availability (keyed by week_label) ---
def save_availability(week_label: str, emp_name: str, emp_slots: dict[str, bool]) -> None:
    """emp_slots: {'Mon_0': True, 'Mon_1': False, ...}"""
    all_weeks = _read_kv_tab("availability")
    week_data = all_weeks.get(week_label, {})
    week_data[emp_name] = emp_slots
    _write_kv_row("availability", week_label, week_data)


def load_all_availability() -> tuple[dict, dict]:
    """Returns (availability_by_week, submitted_by_week)."""
    raw = _read_kv_tab("availability")
    avail_out = {}
    submitted_out = {}
    for week_label, emp_map in raw.items():
        week_dict = {}
        submitted_out[week_label] = set(emp_map.keys())
        for emp_name, slots_map in emp_map.items():
            for day_slot_key, val in slots_map.items():
                day, s_idx_str = day_slot_key.split("_")
                week_dict[(emp_name, day, int(s_idx_str))] = bool(val)
        avail_out[week_label] = week_dict
    return avail_out, submitted_out


# --- Schedules (keyed by week_label) ---
def save_schedule(week_label: str, sched_data: dict) -> None:
    if not sched_data or not isinstance(sched_data.get("assignments"), dict):
        delete_schedule(week_label)
        return

    # Normalize pending_clean_keys to JSON-safe lists
    p_clean = [
        list(k) if isinstance(k, (list, tuple)) else k
        for k in sched_data.get("pending_clean_keys", [])
    ]
    serializable = {
        "assignments": {f"{d}|{b}": items for (d, b), items in sched_data["assignments"].items()},
        "clean_key": list(sched_data["clean_key"]) if sched_data.get("clean_key") else None,
        "cleaners": sched_data.get("cleaners", []),
        "open_slots": sched_data.get("open_slots", []),
        "pending_clean_keys": p_clean,
        "pending_partials": sched_data.get("pending_partials", []),
    }
    _write_kv_row("schedules", week_label, serializable)


def load_all_schedules() -> dict:
    raw = _read_kv_tab("schedules")
    out = {}
    for week_label, data in raw.items():
        if not isinstance(data, dict) or not isinstance(data.get("assignments"), dict):
            continue
        assignments = {}
        for k, items in data.get("assignments", {}).items():
            d, b = k.split("|", 1)
            assignments[(d, b)] = items
        ck = data.get("clean_key")
        p_clean = [
            tuple(x) if isinstance(x, list) and len(x) == 2 else x
            for x in data.get("pending_clean_keys", [])
        ]
        out[week_label] = {
            "assignments": assignments,
            "clean_key": tuple(ck) if ck else None,
            "cleaners": data.get("cleaners", []),
            "open_slots": data.get("open_slots", []),
            "pending_clean_keys": p_clean,
            "pending_partials": data.get("pending_partials", []),
        }
    return out


# --- Week Configs & Employee Prefs ---
def save_week_config(week_label: str, cfg: dict) -> None:
    _write_kv_row("configs", week_label, cfg)


def load_all_week_configs() -> dict:
    return _read_kv_tab("configs")


def save_employee_pref(emp_name: str, pref: dict) -> None:
    _write_kv_row("prefs", emp_name, pref)


def load_employee_prefs() -> dict:
    return _read_kv_tab("prefs")

# --- Time-Off Requests (keyed by "all") ---
def save_time_off_requests(requests_list: list[dict]) -> None:
    _write_kv_row("time_off", "all", requests_list)


def load_time_off_requests() -> list[dict]:
    raw = _read_kv_tab("time_off")
    return raw.get("all", [])


# --- Self-Made Shift Change Log (keyed by week_label) ---
def save_self_changes(week_label: str, log_list: list[str]) -> None:
    _write_kv_row("changes", week_label, log_list)


def load_all_self_changes() -> dict[str, list[str]]:
    return _read_kv_tab("changes")

def save_employees(employees_list: list[str]) -> None:
    _write_kv_row("employees", "roster", employees_list)


def load_employees() -> list[str]:
    return _read_kv_tab("employees").get("roster", [])

# --- Exact 15-min Availability Ranges (keyed by week_label) ---
def save_availability_ranges(week_label: str, week_ranges: dict) -> None:
    """Read-fresh & merge so concurrent saves never wipe another employee's ranges."""
    all_weeks = _read_kv_tab("availability_ranges")
    existing = all_weeks.get(week_label, {})
    if not isinstance(existing, dict):
        existing = {}
    existing.update(week_ranges)
    _write_kv_row("availability_ranges", week_label, existing)


def load_all_availability_ranges() -> dict:
    """
    Loads all weeks and converts [start_min, end_min] lists back into (start_min, end_min) tuples.
    """
    raw = _read_kv_tab("availability_ranges")
    parsed = {}
    for week_label, week_data in raw.items():
        if not isinstance(week_data, dict):
            continue
        parsed[week_label] = {
            emp: {
                day: [tuple(pair) for pair in windows]
                for day, windows in emp_days.items()
            }
            for emp, emp_days in week_data.items()
        }
    return parsed

# --- Employee Email Mapping (for Google Sign-In) ---
def save_employee_emails(email_map: dict[str, str]) -> None:
    """Saves {employee_name: email_address} in the employees tab."""
    _write_kv_row("employees", "emails", email_map)


def load_employee_emails() -> dict[str, str]:
    """Loads {employee_name: email_address}."""
    raw = _read_kv_tab("employees").get("emails", {})
    return raw if isinstance(raw, dict) else {}

def delete_schedule(week_label: str) -> None:
    """Physically delete the row for week_label from the schedules worksheet."""
    ws = get_spreadsheet().worksheet("schedules")
    keys = ws.col_values(1)
    # Delete bottom-to-top (skipping header row 1) so row indices don't shift
    for idx in range(len(keys) - 1, 0, -1):
        if keys[idx] == week_label:
            ws.delete_rows(idx + 1)

# --- Cleaning History (stored in existing 'employees' tab) ---
def save_cleaning_history(history: dict[str, int]) -> None:
    _write_kv_row("employees", "cleaning_history", history)


def load_cleaning_history() -> dict[str, int]:
    raw = _read_kv_tab("employees").get("cleaning_history", {})
    return {k: int(v) for k, v in raw.items()} if isinstance(raw, dict) else {}