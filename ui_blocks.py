import streamlit as st
import datetime
from theme import item_range
from schedule_utils import (
    fmt_american_compact,
    get_day_bounds,
    get_day_date_str,
    is_slot_open,
    slot_range_label,
    to_minutes,
)

NAVY = "#14215C"
BARNARD_BLUE = "#2D45AE"
LIGHT_BLUE = "#9BB1F2"
BLUE_SOFT = "#EEF2FC"
BLUE_BORDER = "#D4DCF5"


def apply_ui_blocks_css() -> None:
    """
    Styles the numbered equal-height checklist cards, the Today pill,
    and turns Tab 2's availability pills into stacked Barnard-blue calendar blocks.
    """
    st.markdown(
        f"""
        <style>
            /* Long horizontal Today View pill */
            .today-pill {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                flex-wrap: wrap;
                gap: 8px 16px;
                background: #FFFFFF;
                border: 1px solid {BLUE_BORDER};
                border-left: 5px solid {BARNARD_BLUE};
                border-radius: 999px;
                padding: 10px 20px;
                margin: 8px 0 14px 0;
                box-shadow: 0 3px 10px rgba(20, 33, 92, 0.07);
                color: {NAVY};
                font-size: 0.94rem;
            }}
            .today-pill .tp-date {{
                font-weight: 700;
                color: {BARNARD_BLUE};
            }}
            .today-pill .tp-staff {{
                font-weight: 600;
                color: {NAVY};
            }}

            /* Equal-height numbered checklist cards (stack on narrow screens) */
            .checklists-grid {{
                display: grid;
                grid-template-columns: repeat(3, minmax(0, 1fr));
                gap: 16px;
                margin-top: 18px;
                align-items: stretch;
            }}
            @media (max-width: 820px) {{
                .checklists-grid {{
                    grid-template-columns: 1fr;
                }}
            }}
            .checklist-card-v2 {{
                display: flex;
                flex-direction: column;
                background: #FFFFFF;
                border: 1px solid {BLUE_BORDER};
                border-radius: 14px;
                overflow: hidden;
                box-shadow: 0 4px 14px rgba(20, 33, 92, 0.07);
                height: 100%;
            }}
            .checklist-card-v2 .cl-header {{
                background: {NAVY};
                color: #FFFFFF;
                padding: 11px 16px;
                font-family: 'Cormorant Garamond', Georgia, serif;
                font-size: 1.25rem;
                font-weight: 700;
                letter-spacing: 0.01em;
                border-bottom: 3px solid {LIGHT_BLUE};
            }}
            .checklist-card-v2 ol {{
                margin: 0;
                padding: 14px 18px 16px 34px;
                color: #1F2937;
                font-size: 0.91rem;
                line-height: 1.55;
                flex: 1;
            }}
            .checklist-card-v2 li {{
                margin-bottom: 6px;
            }}
            .checklist-card-v2 li:last-child {{
                margin-bottom: 0;
            }}

            /* Calendar-style stacked availability blocks (Barnard blue selected state) */
            div[data-testid="stPills"] {{
                width: 100%;
            }}
            div[data-testid="stPills"] > div {{
                display: flex !important;
                flex-direction: column !important;
                gap: 4px !important;
                width: 100% !important;
            }}
            div[data-testid="stPills"] button {{
                width: 100% !important;
                justify-content: center !important;
                border-radius: 6px !important;
                border: 1px solid {BLUE_BORDER} !important;
                background-color: {BLUE_SOFT} !important;
                color: {NAVY} !important;
                font-size: 0.84rem !important;
                font-weight: 600 !important;
                padding: 5px 8px !important;
                margin: 0 !important;
                transition: all 0.12s ease !important;
            }}
            div[data-testid="stPills"] button:hover {{
                border-color: {BARNARD_BLUE} !important;
                background-color: #DCE5FA !important;
            }}
            div[data-testid="stPills"] button[aria-pressed="true"],
            div[data-testid="stPills"] button[kind="pillsActive"] {{
                background-color: {BARNARD_BLUE} !important;
                border-color: {NAVY} !important;
                color: #FFFFFF !important;
                box-shadow: 0 2px 6px rgba(45, 69, 174, 0.25) !important;
            }}
            .avail-day-header {{
                background: {NAVY};
                color: #FFFFFF;
                padding: 8px 10px;
                border-radius: 8px;
                border-bottom: 3px solid {LIGHT_BLUE};
                text-align: center;
                font-weight: 700;
                font-size: 0.92rem;
                margin-bottom: 8px;
            }}
            .avail-shift-group {{
                font-size: 0.72rem;
                font-weight: 700;
                color: {BARNARD_BLUE};
                text-transform: uppercase;
                letter-spacing: 0.04em;
                margin: 8px 0 4px 0;
                padding-top: 4px;
                border-top: 1px dashed {BLUE_BORDER};
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_today_pill(today_label: str, status_text: str) -> None:
    st.markdown(
        f"""
        <div style="
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 8px;
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-left: 4px solid #2D45AE;
            border-radius: 10px;
            padding: 10px 16px;
            margin: 10px 0 14px 0;
            font-size: 0.94rem;
            color: #14215C;
        ">
            <span style="font-weight: 700; letter-spacing: -0.01em;">
                {today_label}
            </span>
            <span style="
                font-weight: 600;
                font-size: 0.86rem;
                color: #2D45AE;
                background: #EEF2FC;
                padding: 4px 10px;
                border-radius: 999px;
            ">
                {status_text}
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_checklists() -> None:
    st.markdown(
        """
        <div class="checklists-grid">
            <div class="checklist-card-v2">
                <div class="cl-header">Opening Checklist</div>
                <ol>
                    <li>Turn on all lights.</li>
                    <li>Open registers.</li>
                    <li>Start music.</li>
                    <li>Print, pack, and take orders to mailroom. (If Brian isn't in)</li>
                </ol>
            </div>
            <div class="checklist-card-v2">
                <div class="cl-header">Closing Checklist</div>
                <ol>
                    <li>Restock and tidy up if necessary.</li>
                    <li>Take out garbage and replace bag.</li>
                    <li>Count cash and close registers.</li>
                    <li>Turn off all lights.</li>
                    <li>If opening tomorrow, take a key home.</li>
                    <li>Lock and close door.</li>
                </ol>
            </div>
            <div class="checklist-card-v2">
                <div class="cl-header">Cleaning Checklist</div>
                <ol>
                    <li>Wipe down all surfaces.</li>
                    <li>Vacuum floors.</li>
                    <li>Organize items by size order.</li>
                    <li>Refold shirts.</li>
                </ol>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

def render_status_badge(label: str, bg: str, fg: str) -> str:
    return f'<span class="status-badge" style="background:{bg}; color:{fg};">{label}</span>'

def _chip_text_color(hex_color: str) -> str:
    """Return navy for light chip backgrounds, white for dark ones."""
    hx = (hex_color or "#2D45AE").lstrip("#")
    if len(hx) == 3:
        hx = "".join(c * 2 for c in hx)
    if len(hx) != 6:
        return "#FFFFFF"
    r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return "#14215C" if luminance > 0.62 else "#FFFFFF"


def render_assignments_html(
    assignments: dict,
    open_days: list[str],
    week_label: str,
    cfg: dict,
    shift_groups: list,
    employee_prefs: dict,
    default_color: str,
    get_day_date_obj_fn,
    ny_tz,
    focus_emp: str | None = None,
    today: datetime.date | None = None,
) -> str:
    today_date = today or datetime.datetime.now(ny_tz).date()

    html = ['<div class="gcal-wrapper"><table class="gcal-table"><thead><tr><th>Shift</th>']
    for day in open_days:
        is_today = get_day_date_obj_fn(week_label, day) == today_date
        th_cls = ' class="today-col"' if is_today else ""
        dot_html = '<span class="today-dot" title="Today"></span>' if is_today else ""
        date_str = get_day_date_str(get_day_date_obj_fn, week_label, day)
        html.append(f'<th{th_cls}>{day}<span class="th-date">{date_str}{dot_html}</span></th>')
    html.append("</tr></thead><tbody>")

    for block_label, b_start_str, b_end_str, _ in shift_groups:
        b_start, b_end = to_minutes(b_start_str), to_minutes(b_end_str)
        html.append(f'<tr><td class="shift-col">{block_label}</td>')
        for day in open_days:
            today_cls = " today-col" if get_day_date_obj_fn(week_label, day) == today_date else ""
            o_min, c_min = get_day_bounds(cfg, day)
            is_first_block = (block_label == shift_groups[0][0])
            is_last_block = (block_label == shift_groups[-1][0])

            eff_start = o_min if (is_first_block and o_min < b_start) else max(b_start, o_min)
            eff_end = c_min if (is_last_block and c_min > b_end) else min(b_end, c_min)

            if eff_start >= eff_end:
                html.append(f'<td class="closed-cell{today_cls}">CLOSED</td>')
                continue

            raw_items = assignments.get((day, block_label), [])
            sub_note = (
                ""
                if (eff_start == b_start and eff_end == b_end)
                else f" ({fmt_american_compact(eff_start)}–{fmt_american_compact(eff_end)})"
            )

            has_any_sub = any(bool(it.get("sub_label")) for it in raw_items)
            is_irregular = (eff_start != b_start or eff_end != b_end)

            chips = []
            for idx, it in enumerate(raw_items):
                emp = it["emp"]
                prefs = employee_prefs.get(emp, {"color": default_color, "emoji": ""})
                bg = prefs["color"]
                fg = _chip_text_color(bg)
                emoji_prefix = f"{prefs['emoji']} " if prefs["emoji"] else ""

                sub_val = it.get("sub_label", "")
                if not sub_val and is_irregular and not has_any_sub and idx == 0:
                    sub_val = f"({fmt_american_compact(eff_start)}–{fmt_american_compact(eff_end)})"
                sub = f" {sub_val}" if sub_val else ""

                clean_tag = " 🧹" if it.get("is_clean") else ""
                glow_cls = " glow-chip" if (focus_emp and focus_emp != "All Staff" and emp == focus_emp) else ""
                chips.append(
                    f'<span class="emp-chip{glow_cls}" style="background-color:{bg}; color:{fg};">'
                    f"{emoji_prefix}{emp}{sub}{clean_tag}</span>"
                )
            spans = []
            for it in raw_items:
                label = str(it.get("sub_label", ""))
                if label and not label.startswith("@"):
                    spans.append(item_range(it, b_start, b_end))
                else:
                    spans.append((eff_start, eff_end))
            points = sorted({eff_start, eff_end,
                             *(t for span in spans for t in span if eff_start < t < eff_end)})
            gaps = []
            for a, b in zip(points, points[1:]):
                if sum(s <= a and e >= b for s, e in spans) < 2:
                    if gaps and gaps[-1][1] == a:
                        gaps[-1][1] = b
                    else:
                        gaps.append([a, b])
            for a, b in gaps:
                when = "" if (a, b) == (b_start, b_end) else f" ({fmt_american_compact(a)}–{fmt_american_compact(b)})"
                chips.append(f'<span class="open-spot-chip">+ Open{when}</span>')

            cell_cls = today_cls.strip()
            html.append(f'<td class="{cell_cls}">{"".join(chips)}</td>')
        html.append("</tr>")
    html.append("</tbody></table></div>")
    return "".join(html)

def render_availability_heatmap_html(
    mgr_week: str,
    cfg: dict,
    employees: list[str],
    mgr_avail: dict,
    num_slots: int,
    barnard_blue: str,
    navy: str,
    get_day_date_obj_fn,
) -> str:
    heat_colors = {0: "#FEF2F2", 1: "#E2E8F8", 2: "#BDCBEF", 3: "#8AA1E2", 4: "#5571CE"}
    hm_html = ['<div class="gcal-wrapper"><table class="gcal-table"><thead><tr><th>Time</th>']
    for d in cfg["open_days"]:
        date_str = get_day_date_str(get_day_date_obj_fn, mgr_week, d)
        hm_html.append(f'<th>{d}<span class="th-date">{date_str}</span></th>')
    hm_html.append("</tr></thead><tbody>")

    for s_idx in range(num_slots):
        hm_html.append(f'<tr><td class="shift-col">{slot_range_label(s_idx)}</td>')
        for d in cfg["open_days"]:
            if not is_slot_open(cfg, d, s_idx):
                hm_html.append('<td class="closed-cell">—</td>')
                continue
            cnt = sum(1 for e in employees if mgr_avail.get((e, d, s_idx), False))
            bg = heat_colors.get(cnt, barnard_blue)
            fg = "#FFFFFF" if cnt >= 4 else ("#9B1C1C" if cnt == 0 else navy)
            hm_html.append(f'<td style="background:{bg}; color:{fg}; font-weight:700;">{cnt}</td>')
        hm_html.append("</tr>")
    hm_html.append("</tbody></table></div>")
    return "".join(hm_html)

