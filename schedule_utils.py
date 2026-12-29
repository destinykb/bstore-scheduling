import datetime
import pandas as pd
from theme import item_range

def _partial_cutoff_dt(get_day_date_obj_fn, week_label: str, day_name: str, ny_tz) -> datetime.datetime:
    """Return 9:00 PM NY time the night before `day_name`."""
    shift_date = get_day_date_obj_fn(week_label, day_name)
    prev_date = shift_date - datetime.timedelta(days=1)
    return datetime.datetime(prev_date.year, prev_date.month, prev_date.day, 21, 0, tzinfo=ny_tz)


def promote_due_pending_partials(
    schedules: dict,
    get_day_date_obj_fn,
    ny_tz,
) -> list[tuple[str, dict]]:
    """
    Auto-apply any pending partial requests whose 9 PM night-before cutoff has passed.
    Returns a list of (week_label, request_dict) that were promoted so the caller can save to Google Sheets.
    """
    now_ny = datetime.datetime.now(ny_tz)
    promoted = []

    for week_label, sched in schedules.items():
        if not isinstance(sched, dict):
            continue
        pending = sched.get("pending_partials", [])
        if not pending:
            continue

        remaining = []
        assign = sched.setdefault("assignments", {})
        for req in pending:
            day = req["day"]
            shift = req["shift"]
            slot = assign.setdefault((day, shift), [])
            cutoff = _partial_cutoff_dt(get_day_date_obj_fn, week_label, day, ny_tz)

            # Drop request if slot filled up or full-shift taker already claimed it
            if len(slot) >= 2 or any(it["emp"] == req["emp"] for it in slot):
                continue

            if now_ny >= cutoff:
                slot.append({
                    "emp": req["emp"],
                    "sub_label": req["sub_label"],
                    "is_clean": False,
                })
                promoted.append((week_label, req))
            else:
                remaining.append(req)

        sched["pending_partials"] = remaining

    return promoted

def get_day_date_str(get_day_date_obj_fn, week_label: str, day_name: str) -> str:
    return get_day_date_obj_fn(week_label, day_name).strftime("%b %-d")


def to_minutes(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def fmt_american_ampm(mins: int) -> str:
    h24, m = divmod(mins, 60)
    suffix = "AM" if h24 < 12 else "PM"
    h12 = h24 % 12 or 12
    return f"{h12}:{m:02d} {suffix}"


def fmt_american_compact(mins: int) -> str:
    h24, m = divmod(mins, 60)
    h12 = h24 % 12 or 12
    return f"{h12}" if m == 0 else f"{h12}:{m:02d}"


def slot_range_label(s_idx: int) -> str:
    start_m = 10 * 60 + s_idx * 30
    return f"{fmt_american_compact(start_m)}–{fmt_american_compact(start_m + 30)}"


def build_empty_availability(employees: list[str], all_days: list[str], num_slots: int) -> dict:
    return {(emp, day, s): False for emp in employees for day in all_days for s in range(num_slots)}


def get_day_bounds(cfg: dict, day: str) -> tuple[int, int]:
    o_str, c_str = cfg.get("hours", {}).get(day, ("10:00", "16:30"))
    return to_minutes(o_str), to_minutes(c_str)


def get_15min_options(cfg: dict, day: str) -> list[int]:
    o_min, c_min = get_day_bounds(cfg, day)
    return list(range(o_min, c_min + 1, 15))


def overlap_minutes(intervals: list[tuple[int, int]], start_m: int, end_m: int) -> int:
    return sum(max(0, min(e, end_m) - max(s, start_m)) for s, e in intervals)


def is_slot_open(cfg: dict, day: str, s_idx: int) -> bool:
    s_start = 10 * 60 + s_idx * 30
    o_min, c_min = get_day_bounds(cfg, day)
    return s_start >= o_min and (s_start + 30) <= c_min


def get_open_slot_indices_for_day(cfg: dict, day: str, num_slots: int) -> list[int]:
    return [i for i in range(num_slots) if is_slot_open(cfg, day, i)]


def is_block_within_hours(cfg: dict, day: str, b_start_str: str, b_end_str: str) -> bool:
    o_min, c_min = get_day_bounds(cfg, day)
    return max(to_minutes(b_start_str), o_min) < min(to_minutes(b_end_str), c_min)


def get_open_shift_blocks(assignments: dict, open_days: list[str], cfg: dict, shift_groups: list) -> list[str]:
    return [
        f"{d} {b_label}"
        for d in open_days
        for b_label, b_start_s, b_end_s, _ in shift_groups
        if is_block_within_hours(cfg, d, b_start_s, b_end_s) and not assignments.get((d, b_label))
    ]


def find_next_shift(
    emp_name: str,
    now_ny: datetime.datetime,
    week_label: str,
    assignments: dict,
    open_days: list[str],
    shift_groups: list,
    get_day_date_obj_fn,
    ny_tz,
) -> dict | None:
    for d in open_days:
        d_obj = get_day_date_obj_fn(week_label, d)
        for b_label, b_start_s, b_end_s, _ in shift_groups:
            b_start, b_end = to_minutes(b_start_s), to_minutes(b_end_s)
            block_items = assignments.get((d, b_label), [])
            for it in block_items:
                if it["emp"] != emp_name:
                    continue
                a, b = item_range(it, b_start, b_end)
                start_dt = datetime.datetime.combine(d_obj, datetime.time(a // 60, a % 60), tzinfo=ny_tz)
                end_dt = datetime.datetime.combine(d_obj, datetime.time(b // 60, b % 60), tzinfo=ny_tz)
                if end_dt > now_ny:
                    days_away = (d_obj - now_ny.date()).days
                    if start_dt <= now_ny < end_dt:
                        when_str = "right now"
                    elif days_away <= 0:
                        when_str = "today"
                    elif days_away == 1:
                        when_str = "tomorrow"
                    else:
                        when_str = f"in {days_away} days"
                    return {
                        "day": d,
                        "date_str": d_obj.strftime("%b %-d"),
                        "range_str": f"{fmt_american_compact(a)}–{fmt_american_compact(b)}",
                        "is_now": start_dt <= now_ny < end_dt,
                        "is_clean": bool(it.get("is_clean")),
                        "coworkers": [other["emp"] for other in block_items if other["emp"] != emp_name],
                        "when_str": when_str,
                    }
    return None


def df_to_block_assignments(
    schedule_df: pd.DataFrame,
    open_days: list[str],
    clean_shift: str | None,
    shift_groups: list,
) -> tuple[dict, tuple | None]:
    clean_day = clean_shift.split(" ", 1)[0] if clean_shift else None
    clean_range = clean_shift.split(" ", 1)[1] if clean_shift and " " in clean_shift else ""
    assignments = {(d, b[0]): [] for d in open_days for b in shift_groups}
    clean_key = None

    for block_label, b_start_str, b_end_str, _ in shift_groups:
        b_start, b_end = to_minutes(b_start_str), to_minutes(b_end_str)
        for day in open_days:
            if day not in schedule_df.columns:
                continue
            if day == clean_day and clean_range == f"{b_start_str}–{b_end_str}":
                clean_key = (day, block_label)
            for _, emp_row in schedule_df.iterrows():
                cell_val = str(emp_row[day])
                if cell_val == "Off":
                    continue
                is_clean_row = "[CLEAN]" in cell_val
                clean_val = cell_val.replace(" [CLEAN]", "")
                emp_name = emp_row["Employee"]
                for part in clean_val.split(", "):
                    if "–" not in part:
                        continue
                    p_start_s, p_end_s = part.split("–")
                    ov_start = max(to_minutes(p_start_s), b_start)
                    ov_end = min(to_minutes(p_end_s), b_end)
                    if ov_start < ov_end:
                        sub_label = (
                            ""
                            if (ov_start == b_start and ov_end == b_end)
                            else f"({fmt_american_compact(ov_start)}–{fmt_american_compact(ov_end)})"
                        )
                        assignments[(day, block_label)].append({
                            "emp": emp_name,
                            "sub_label": sub_label,
                            "is_clean": bool(is_clean_row and (day, block_label) == clean_key),
                        })
    return assignments, clean_key


def build_ics_for_employee(
    emp_name: str,
    week_label: str,
    assignments: dict,
    open_days: list[str],
    shift_groups: list,
    get_day_date_obj_fn,
) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//B-Store Schedule//EN", "CALSCALE:GREGORIAN"]
    for day in open_days:
        d_obj = get_day_date_obj_fn(week_label, day)
        for block_label, b_start_str, b_end_str, _ in shift_groups:
            for it in assignments.get((day, block_label), []):
                if it["emp"] != emp_name:
                    continue
                a, b = item_range(it, to_minutes(b_start_str), to_minutes(b_end_str))
                s_h, s_m = divmod(a, 60)
                e_h, e_m = divmod(b, 60)
                title = "B-Store Shift (Cleaning)" if it.get("is_clean") else "B-Store Shift"
                lines.extend([
                    "BEGIN:VEVENT",
                    f"DTSTART:{d_obj.strftime('%Y%m%d')}T{s_h:02d}{s_m:02d}00",
                    f"DTEND:{d_obj.strftime('%Y%m%d')}T{e_h:02d}{e_m:02d}00",
                    f"SUMMARY:{title}",
                    f"DESCRIPTION:Barnard Store shift {block_label}",
                    "END:VEVENT",
                ])
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)


def build_schedule_csv(
    assignments: dict,
    open_days: list[str],
    week_label: str,
    cfg: dict,
    shift_groups: list,
    get_day_date_obj_fn,
) -> str:
    rows = []
    for block_label, b_start_s, b_end_s, _ in shift_groups:
        row = {"Shift": block_label}
        for d in open_days:
            col_name = f"{d} ({get_day_date_str(get_day_date_obj_fn, week_label, d)})"
            if not is_block_within_hours(cfg, d, b_start_s, b_end_s):
                row[col_name] = "CLOSED"
                continue
            items = assignments.get((d, block_label), [])
            if not items:
                row[col_name] = "OPEN"
            else:
                row[col_name] = " / ".join(
                    f"{it['emp']}{' ' + it['sub_label'] if it.get('sub_label') else ''}{' [Clean]' if it.get('is_clean') else ''}"
                    for it in items
                )
        rows.append(row)
    return pd.DataFrame(rows).to_csv(index=False)


def compute_hours_and_warnings(
    target_sched: dict,
    open_days: list[str],
    week_label: str,
    cfg: dict,
    employees: list[str],
    availability: dict,
    shift_groups: list,
    num_slots: int,
):
    assigned_hrs = {e: 0.0 for e in employees}
    signed_up_hrs = {e: 0.0 for e in employees}
    clean_turns = {e: 0 for e in employees}
    avail = availability.get(week_label, {})
    warnings = []

    open_blocks = get_open_shift_blocks(target_sched["assignments"], open_days, cfg, shift_groups)
    if open_blocks:
        warnings.append(f"**{len(open_blocks)} uncovered shift block(s):** {', '.join(open_blocks)}")

    for d in open_days:
        for s_idx in get_open_slot_indices_for_day(cfg, d, num_slots):
            for emp in employees:
                if avail.get((emp, d, s_idx), False):
                    signed_up_hrs[emp] += 0.5

    for d in open_days:
        o_min, c_min = get_day_bounds(cfg, d)
        for b_label, b_start_s, b_end_s, slot_indices in shift_groups:
            b_start, b_end = to_minutes(b_start_s), to_minutes(b_end_s)
            if max(b_start, o_min) >= min(b_end, c_min):
                continue
            valid_slots = [s_i for s_i in slot_indices if is_slot_open(cfg, d, s_i)]
            for it in target_sched["assignments"].get((d, b_label), []):
                emp = it["emp"]
                a, b = item_range(it, b_start, b_end)
                assigned_hrs[emp] = assigned_hrs.get(emp, 0.0) + ((b - a) / 60.0)
                if it.get("is_clean"):
                    clean_turns[emp] = clean_turns.get(emp, 0) + 1
                if avail and valid_slots and not all(avail.get((emp, d, s_i), False) for s_i in valid_slots):
                    warnings.append(f"**Availability conflict:** {emp} on {d} {b_label}")

    for emp, total_h in assigned_hrs.items():
        if total_h > 15.0:
            warnings.append(f"**Over 15-hr student limit:** {emp} is scheduled for {total_h:.1f} hrs")

    rows = [
        {"Employee": e, "Category": cat, "Hours": round(hrs, 2), "Cleaning Shifts": clean_turns[e]}
        for e in employees
        for cat, hrs in (("Signed Up", signed_up_hrs[e]), ("Assigned", assigned_hrs[e]))
    ]
    return pd.DataFrame(rows), warnings

def find_next_shift(
    emp_name: str,
    now_ny: datetime.datetime,
    week_label: str,
    assignments: dict,
    open_days: list[str],
    shift_groups: list,
    get_day_date_obj_fn,
    ny_tz,
) -> dict | None:
    upcoming = []
    for d in open_days:
        d_obj = get_day_date_obj_fn(week_label, d)
        day_blocks = []
        for b_label, b_start_s, b_end_s, _ in shift_groups:
            b_start, b_end = to_minutes(b_start_s), to_minutes(b_end_s)
            block_items = assignments.get((d, b_label), [])
            for it in block_items:
                if it["emp"] != emp_name:
                    continue
                a, b = item_range(it, b_start, b_end)
                day_blocks.append({
                    "a": a,
                    "b": b,
                    "is_clean": bool(it.get("is_clean")),
                    "coworkers": [other["emp"] for other in block_items if other["emp"] != emp_name],
                })
        day_blocks.sort(key=lambda x: x["a"])

        merged = []
        for blk in day_blocks:
            if merged and blk["a"] <= merged[-1]["b"]:
                merged[-1]["b"] = max(merged[-1]["b"], blk["b"])
                merged[-1]["is_clean"] = merged[-1]["is_clean"] or blk["is_clean"]
                for cw in blk["coworkers"]:
                    if cw not in merged[-1]["coworkers"]:
                        merged[-1]["coworkers"].append(cw)
            else:
                merged.append(dict(blk))

        for m in merged:
            start_dt = datetime.datetime.combine(d_obj, datetime.time(m["a"] // 60, m["a"] % 60), tzinfo=ny_tz)
            end_dt = datetime.datetime.combine(d_obj, datetime.time(m["b"] // 60, m["b"] % 60), tzinfo=ny_tz)
            if end_dt > now_ny:
                days_away = (d_obj - now_ny.date()).days
                if start_dt <= now_ny < end_dt:
                    when_str = "right now"
                elif days_away <= 0:
                    when_str = "today"
                elif days_away == 1:
                    when_str = "tomorrow"
                else:
                    when_str = f"in {days_away} days"
                upcoming.append({
                    "day": d,
                    "date_str": d_obj.strftime("%b %-d"),
                    "range_str": f"{fmt_american_compact(m['a'])}–{fmt_american_compact(m['b'])}",
                    "is_now": start_dt <= now_ny < end_dt,
                    "is_clean": m["is_clean"],
                    "coworkers": m["coworkers"],
                    "when_str": when_str,
                })
    return upcoming[0] if upcoming else None

def apply_time_off_to_availability(
    avail: dict,
    week_label: str,
    open_days: list[str],
    time_off_requests: list[dict],
    num_slots: int,
    get_day_date_obj_fn,
) -> dict:
    filtered = dict(avail)
    for req in time_off_requests:
        try:
            r_start = datetime.date.fromisoformat(req["start"])
            r_end = datetime.date.fromisoformat(req["end"])
        except Exception:
            continue
        emp = req["emp"]
        for d in open_days:
            d_obj = get_day_date_obj_fn(week_label, d)
            if r_start <= d_obj <= r_end:
                for s_idx in range(num_slots):
                    filtered[(emp, d, s_idx)] = False
    return filtered

def compute_cleaning_history(schedules: dict, employees: list[str]) -> dict[str, int]:
    counts = {e: 0 for e in employees}
    for sched in schedules.values():
        for items in sched.get("assignments", {}).values():
            for it in items:
                if it.get("is_clean"):
                    counts[it["emp"]] = counts.get(it["emp"], 0) + 1
    return counts
