import re
import streamlit as st

NAVY = "#14215C"
BARNARD_BLUE = "#2D45AE"
LIGHT_BLUE = "#9BB1F2"
BLUE_SOFT = "#EEF2FC"
BLUE_BORDER = "#D4DCF5"


def _to_minutes(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def _fmt_compact(mins: int) -> str:
    h24, m = divmod(mins, 60)
    h12 = h24 % 12 or 12
    return f"{h12}" if m == 0 else f"{h12}:{m:02d}"


def item_range(item: dict, b_start: int, b_end: int) -> tuple[int, int]:
    """
    Returns (start_min, end_min) for an assignment item inside a shift block.
    Handles partial shifts formatted like '(11:30–12:30)' or '(1–2)'.
    """
    sub = (item.get("sub_label") or "").strip("() ").strip()
    if not sub or "–" not in sub:
        return b_start, b_end

    def _parse_12h(s: str, ref_start: int) -> int:
        s = s.strip()
        if ":" in s:
            h, m = map(int, s.split(":"))
        else:
            h, m = int(s), 0
        # Map 12-hour clock onto store hours (8 AM – 8 PM)
        if 1 <= h <= 7:
            h += 12
        mins = h * 60 + m
        if mins < ref_start - 120:
            mins += 12 * 60
        return mins

    try:
        s_str, e_str = sub.split("–")
        s_min = _parse_12h(s_str, b_start)
        e_min = _parse_12h(e_str, s_min)
        return max(s_min, b_start), min(e_min, b_end)
    except Exception:
        return b_start, b_end


def _merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda x: x[0])
    merged = [ordered[0]]
    for s, e in ordered[1:]:
        ps, pe = merged[-1]
        if s <= pe:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return merged


def apply_theme() -> None:
    st.markdown(
        f"""
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@600;700&family=DM+Sans:wght@400;500;600;700&display=swap');

            .stApp {{
                background-color: #F6F8FE;
            }}
            h1, h2, h3, .bstore-masthead h1 {{
                font-family: 'Cormorant Garamond', Georgia, serif !important;
                color: {NAVY};
            }}
            /* Full-width tabs */
            div[data-baseweb="tab-list"] {{
                display: flex !important;
                width: 100% !important;
                gap: 0 !important;
                border-bottom: 2px solid {BLUE_BORDER};
            }}
            div[data-baseweb="tab-list"] button[data-baseweb="tab"] {{
                flex: 1 1 0% !important;
                justify-content: center !important;
                font-weight: 600 !important;
                color: #4A5568 !important;
                padding: 10px 6px !important;
            }}
            div[data-baseweb="tab-list"] button[data-baseweb="tab"][aria-selected="true"] {{
                color: {BARNARD_BLUE} !important;
                border-bottom: 3px solid {BARNARD_BLUE} !important;
            }}
            /* Navy masthead with light-blue stripe */
            .bstore-masthead {{
                background: linear-gradient(135deg, {NAVY} 0%, {BARNARD_BLUE} 100%);
                color: #ffffff;
                border-bottom: 5px solid {LIGHT_BLUE};
                border-radius: 14px;
                padding: 20px 24px 18px 24px;
                text-align: center;
                margin-bottom: 1rem;
                box-shadow: 0 6px 20px rgba(20, 33, 92, 0.16);
            }}
            .bstore-masthead h1 {{
                margin: 0;
                font-size: 2.35rem;
                font-weight: 700;
                letter-spacing: 0.01em;
                color: #ffffff !important;
            }}
            .bstore-masthead p {{
                margin: 4px 0 0 0;
                font-family: 'DM Sans', sans-serif;
                font-size: 0.96rem;
                color: #DCE6FF;
                font-weight: 500;
                letter-spacing: 0.03em;
            }}
            /* Coverage summary bar */
            .coverage-bar {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                background: #ffffff;
                border: 1px solid {BLUE_BORDER};
                border-left: 4px solid {BARNARD_BLUE};
                border-radius: 10px;
                padding: 8px 14px;
                margin-bottom: 8px;
                font-size: 0.9rem;
                color: {NAVY};
            }}
            .coverage-gap {{
                color: #9b1c1c;
                background: #fde8e8;
                border: 1px solid #f8b4b4;
                border-radius: 8px;
                font-size: 0.78rem;
                font-weight: 600;
                padding: 2px 7px;
                margin-top: 4px;
                display: inline-block;
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def header(week_label: str) -> None:
    st.markdown(
        f"""
        <div class="bstore-masthead">
            <h1>🐻 B-Store Schedule 🐻</h1>
            <p>{week_label}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

def render_schedule(
    assignments: dict,
    days_with_dates: list[tuple[str, str]],
    shift_groups: list[tuple[str, str, str, list[int]]],
    employee_prefs: dict,
    focus_emp: str | None = None,
) -> str:
    total_blocks = len(days_with_dates) * len(shift_groups)
    fully_covered = 0

    body_rows = []
    for block_label, b_start_str, b_end_str, _ in shift_groups:
        b_start = _to_minutes(b_start_str)
        b_end = _to_minutes(b_end_str)
        row_cells = [f'<td class="shift-col">{block_label}</td>']

        for day, _date_str in days_with_dates:
            raw_items = assignments.get((day, block_label), [])
            if not raw_items:
                row_cells.append('<td class="open-cell">OPEN</td>')
                continue

            # Merge repeat entries for the same employee in this block
            by_emp: dict[str, dict] = {}
            all_intervals: list[tuple[int, int]] = []
            for it in raw_items:
                emp = it["emp"]
                s_min, e_min = item_range(it, b_start, b_end)
                all_intervals.append((s_min, e_min))
                entry = by_emp.setdefault(emp, {"intervals": [], "is_clean": False})
                entry["intervals"].append((s_min, e_min))
                if it.get("is_clean"):
                    entry["is_clean"] = True

            # Compute uncovered gaps inside this block
            merged_all = _merge_intervals(all_intervals)
            gaps: list[tuple[int, int]] = []
            cursor = b_start
            for s, e in merged_all:
                if s > cursor:
                    gaps.append((cursor, s))
                cursor = max(cursor, e)
            if cursor < b_end:
                gaps.append((cursor, b_end))

            if not gaps:
                fully_covered += 1

            pills = []
            for emp, data in by_emp.items():
                prefs = employee_prefs.get(emp, {"color": BARNARD_BLUE, "emoji": ""})
                emoji_prefix = f"{prefs['emoji']} " if prefs["emoji"] else ""
                merged_emp = _merge_intervals(data["intervals"])

                # Show sub-range only if it doesn't span the full block
                if merged_emp == [(b_start, b_end)]:
                    sub_text = ""
                else:
                    sub_text = " (" + ", ".join(
                        f"{_fmt_compact(s)}–{_fmt_compact(e)}" for s, e in merged_emp
                    ) + ")"

                clean_icon = " 🧹" if data["is_clean"] else ""
                label = f"{emoji_prefix}{emp}{sub_text}{clean_icon}"
                c = prefs["color"]
                other = focus_emp not in (None, "All Staff") and emp != focus_emp
                style = (f"background:#fff; border:2px solid {c}; color:#14215C;" if other
                         else f"background:{c}; color:{ink(c)};")
                pills.append(f'<span class="emp-pill" style="{style}">{label}</span>')

            gap_html = "".join(
                f'<br><span class="coverage-gap">Open {_fmt_compact(gs)}–{_fmt_compact(ge)}</span>'
                for gs, ge in gaps
            )
            row_cells.append(f"<td>{'<br>'.join(pills)}{gap_html}</td>")

        body_rows.append(f"<tr>{''.join(row_cells)}</tr>")

    header_cells = ["<th>Shift</th>"] + [
        f'<th>{day}<span class="th-date">{date_str}</span></th>'
        for day, date_str in days_with_dates
    ]

    return (
            '<div class="gcal-wrapper"><table class="gcal-table">'
            + f'<thead><tr>{"".join(header_cells)}</tr></thead>'
            + f'<tbody>{"".join(body_rows)}</tbody>'
            + '</table></div>'
    )