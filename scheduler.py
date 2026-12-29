from ortools.sat.python import cp_model
import pandas as pd

SHIFT_GROUPS = [
    ("10:00 AM–11:30 AM", "10:00", "11:30", [0, 1, 2]),
    ("11:30 AM–1:00 PM",  "11:30", "13:00", [3, 4, 5]),
    ("1:00 PM–2:30 PM",   "13:00", "14:30", [6, 7, 8]),
    ("2:30 PM–4:30 PM",   "14:30", "16:30", [9, 10, 11, 12]),
]


def _to_minutes(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def _fmt_hhmm(mins: int) -> str:
    h, m = divmod(mins, 60)
    return f"{h:02d}:{m:02d}"


def _slot_coverage_for_block(availability: dict, emp: str, day: str, slot_indices: list[int]) -> list[int]:
    return [i for i in slot_indices if availability.get((emp, day, i), False)]


def _longest_contiguous_run(slots: list[int]) -> tuple[int, int] | None:
    """Given sorted available slot indices (e.g. [0, 1, 3, 4, 5]), return (start, end) of longest unbroken run."""
    if not slots:
        return None
    runs = []
    start = prev = slots[0]
    for s in slots[1:]:
        if s == prev + 1:
            prev = s
        else:
            runs.append((start, prev))
            start = prev = s
    runs.append((start, prev))
    return max(runs, key=lambda r: r[1] - r[0])


def _total_available_hours(availability: dict, emp: str, open_days: list[str]) -> float:
    slots = sum(
        1
        for d in open_days
        for s_i in range(13)
        if availability.get((emp, d, s_i), False)
    )
    return slots * 0.5


def generate_weekly_schedule(
    employees: list[str],
    open_days: list[str],
    availability: dict,
    cleaning_history: dict,
    preferred_cleaning_block: tuple[str, str] | None = None,
    max_hours_per_week: float = 15.0,
    time_off_dates: dict[str, set[str]] | None = None,
):
    if not employees or not open_days:
        return None, None, [], []

    time_off_dates = time_off_dates or {}
    model = cp_model.CpModel()
    max_mins = int(max_hours_per_week * 60)

    # Filter out days marked as time off when computing total availability
    def _is_slot_open(e: str, d: str, s_i: int) -> bool:
        if d in time_off_dates.get(e, set()):
            return False
        return bool(availability.get((e, d, s_i), False))

    total_avail_hrs = {
        e: sum(1 for d in open_days for s_i in range(13) if _is_slot_open(e, d, s_i)) * 0.5
        for e in employees
    }

    x = {}
    block_meta = {}
    for d in open_days:
        for b_label, b_start_s, b_end_s, slot_indices in SHIFT_GROUPS:
            b_start, b_end = _to_minutes(b_start_s), _to_minutes(b_end_s)
            block_meta[(d, b_label)] = (b_start, b_end, slot_indices)

            for e in employees:
                covered = [i for i in slot_indices if _is_slot_open(e, d, i)]
                if not covered:
                    continue
                is_full = len(covered) == len(slot_indices)
                if is_full:
                    p_start, p_end = b_start, b_end
                    used_slots = slot_indices
                else:
                    run = _longest_contiguous_run(sorted(covered))
                    if run is None:
                        continue
                    s_idx, e_idx = run
                    p_start = 10 * 60 + s_idx * 30
                    p_end = 10 * 60 + (e_idx + 1) * 30
                    used_slots = list(range(s_idx, e_idx + 1))

                var = model.NewBoolVar(f"x_{e}_{d}_{b_label}")
                x[(e, d, b_label)] = (var, p_start, p_end, used_slots, is_full)

    # Hard constraint 1: at most 2 employees per block
    for d in open_days:
        for b_label, _, _, _ in SHIFT_GROUPS:
            block_vars = [x[(e, d, b_label)][0] for e in employees if (e, d, b_label) in x]
            if block_vars:
                model.Add(sum(block_vars) <= 2)

    # Hard constraint 2: at most max_hours_per_week per employee
    emp_mins = {}
    for e in employees:
        terms = [
            x[(e, d, b_label)][0] * (x[(e, d, b_label)][2] - x[(e, d, b_label)][1])
            for d in open_days
            for b_label, _, _, _ in SHIFT_GROUPS
            if (e, d, b_label) in x
        ]
        total_var = model.NewIntVar(0, max_mins, f"mins_{e}")
        if terms:
            model.Add(total_var == sum(terms))
        else:
            model.Add(total_var == 0)
        emp_mins[e] = total_var

    # Fairness ONLY among employees who actually have availability > 0
    eligible_emp_mins = [emp_mins[e] for e in employees if total_avail_hrs[e] > 0]
    if len(eligible_emp_mins) >= 2:
        max_e = model.NewIntVar(0, max_mins, "max_emp_mins")
        min_e = model.NewIntVar(0, max_mins, "min_emp_mins")
        model.AddMaxEquality(max_e, eligible_emp_mins)
        model.AddMinEquality(min_e, eligible_emp_mins)
        spread_penalty = max_e - min_e
    else:
        spread_penalty = 0

    # Anti-stacking penalty: discourage > 1 block for the same person on the same day
    extra_day_penalties = []
    for e in employees:
        for d in open_days:
            day_vars = [x[(e, d, b_label)][0] for b_label, _, _, _ in SHIFT_GROUPS if (e, d, b_label) in x]
            if len(day_vars) > 1:
                extra = model.NewIntVar(0, len(day_vars) - 1, f"extra_{e}_{d}")
                model.Add(extra >= sum(day_vars) - 1)
                extra_day_penalties.append(extra)
    # Consecutive-shift preference: penalize split shifts (gaps between two blocks on the same day)
    split_day_penalties = []
    block_labels = [b_label for b_label, _, _, _ in SHIFT_GROUPS]
    for e in employees:
        for d in open_days:
            # Check every pair of non-adjacent blocks (i < j with at least one block between them)
            for i in range(len(block_labels)):
                for j in range(i + 2, len(block_labels)):
                    ki = (e, d, block_labels[i])
                    kj = (e, d, block_labels[j])
                    if ki not in x or kj not in x:
                        continue
                    # Is there any block strictly between i and j that the employee IS working?
                    mid_vars = [
                        x[(e, d, block_labels[m])][0]
                        for m in range(i + 1, j)
                        if (e, d, block_labels[m]) in x
                    ]
                    # gap_var == 1 if working block i AND block j, with a gap (unworked block) between them
                    gap_var = model.NewBoolVar(f"gap_{e}_{d}_{i}_{j}")
                    model.Add(gap_var >= x[ki][0] + x[kj][0] - 1 - sum(mid_vars))
                    split_day_penalties.append(gap_var)

    # Weighted objective
    obj_terms = []
    for (e, d, b_label), (var, p_start, p_end, used_slots, is_full) in x.items():
        slot_score = len(used_slots) * 1000
        full_bonus = 250 if is_full else 0
        low_avail_bonus = 80 if 0 < total_avail_hrs[e] <= 6.0 else 0
        obj_terms.append(var * (slot_score + full_bonus + low_avail_bonus))

    model.Maximize(
        sum(obj_terms)
        - spread_penalty
        - sum(extra_day_penalties) * 150
        - sum(split_day_penalties) * 200
    )

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5.0
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, None, [], []

    # Extract solved assignments
    emp_day_ranges = {e: {d: [] for d in open_days} for e in employees}
    block_assignments: dict[tuple[str, str], list[tuple[str, int, int]]] = {}
    open_slots: list[str] = []

    for d in open_days:
        for b_label, _, _, slot_indices in SHIFT_GROUPS:
            b_start, b_end, _ = block_meta[(d, b_label)]
            chosen: list[tuple[str, int, int]] = []
            for e in employees:
                key = (e, d, b_label)
                if key in x and solver.Value(x[key][0]) == 1:
                    _, p_start, p_end, _, _ = x[key]
                    chosen.append((e, p_start, p_end))
                    emp_day_ranges[e][d].append((p_start, p_end))
            block_assignments[(d, b_label)] = chosen

            # Flag block as open if ANY 30-min sub-slot has fewer than 2 workers
            has_gap = False
            for t in range(b_start, b_end, 30):
                covering = sum(1 for _, ps, pe in chosen if ps <= t and pe >= t + 30)
                if covering < 2:
                    has_gap = True
                    break
            if has_gap:
                open_slots.append(f"{d} {b_label}")

    # Pick cleaning shift (prefer Tue/Thu/Fri closing 2:30–4:30 if 2 people are on)
    clean_shift_str = None
    cleaners: list[str] = []
    if preferred_cleaning_block:
        cand_blocks = [preferred_cleaning_block]
    else:
        cand_blocks = [
            (d, b_label)
            for b_label in ["2:30 PM–4:30 PM", "1:00 PM–2:30 PM"]
            for d in open_days
            if len(block_assignments.get((d, b_label), [])) >= 2
        ]
    if cand_blocks:
        cd, cb = min(
            cand_blocks,
            key=lambda k: (
                max((cleaning_history.get(e, 0) for e, _, _ in block_assignments.get(k, [])), default=0),
                sum(cleaning_history.get(e, 0) for e, _, _ in block_assignments.get(k, [])),
            ),
        )
        for g_label, g_s, g_e, _ in SHIFT_GROUPS:
            if g_label == cb:
                clean_shift_str = f"{cd} {g_s}–{g_e}"
                break
        cleaners = [e for e, _, _ in block_assignments.get((cd, cb), [])]

    # Build output DataFrame expected by df_to_block_assignments() in app.py
    rows = []
    for e in employees:
        row = {"Employee": e}
        for d in open_days:
            segs = sorted(emp_day_ranges[e][d])
            if not segs:
                row[d] = "Off"
            else:
                text = ", ".join(f"{_fmt_hhmm(s)}–{_fmt_hhmm(en)}" for s, en in segs)
                if clean_shift_str and e in cleaners and clean_shift_str.startswith(d + " "):
                    text += " [CLEAN]"
                row[d] = text
        rows.append(row)

    return pd.DataFrame(rows), clean_shift_str, cleaners, open_slots


def format_slots_to_ranges(slot_indices: list[int]) -> str:
    """Turns [0, 1, 2, 6, 7] into '10:00–11:30, 13:00–14:30'."""
    if not slot_indices:
        return "Off"
    ranges = []
    start = prev = slot_indices[0]
    for idx in slot_indices[1:]:
        if idx == prev + 1:
            prev = idx
        else:
            ranges.append((start, prev))
            start = prev = idx
    ranges.append((start, prev))

    def to_time(i):
        total_min = 10 * 60 + i * 30
        return f"{total_min // 60}:{total_min % 60:02d}"

    return ", ".join(f"{to_time(s)}–{to_time(e + 1)}" for s, e in ranges)


def pick_fairest_cleaning_block(assignments: dict, cleaning_history: dict[str, int]):
    candidates = [
        (key, [it["emp"] for it in items])
        for key, items in assignments.items()
        if items
    ]
    if not candidates:
        return None, []

    candidates.sort(
        key=lambda x: (
            max(cleaning_history.get(e, 0) for e in x[1]),
            sum(cleaning_history.get(e, 0) for e in x[1]),
        )
    )
    return candidates[0]