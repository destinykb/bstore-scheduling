import streamlit as st


def apply_styles() -> None:
    st.markdown(
        """
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@600;700&family=DM+Sans:wght@400;500;600;700&display=swap');

            :root {
                --navy: #14215C;
                --blue: #2D45AE;
                --blue-dark: #1E3080;
                --blue-light: #9BB1F2;
                --blue-soft: #EEF2FC;
                --blue-ice: #F6F8FE;
                --blue-today: #F0F4FF;
                --border: #D4DCF5;
                --border-light: #E6EBF5;
                --text: #14215C;
                --muted: #64748B;
                --surface: #FFFFFF;
                --danger: #9B1C1C;
                --danger-border: #FCA5A5;
                --danger-bg: #FEF2F2;
                --radius-sm: 8px;
                --radius-md: 12px;
                --radius-lg: 14px;
            }

            html, body, [class*="css"] {
                font-family: 'DM Sans', -apple-system, BlinkMacSystemFont, sans-serif;
                color: var(--text);
            }
            .stApp {
                background-color: var(--blue-ice);
            }
            .block-container {
                padding-top: 1.25rem;
                padding-bottom: 2.5rem;
                max-width: 1180px;
            }

            /* Masthead */
            .bstore-masthead {
                background: linear-gradient(135deg, var(--navy) 0%, var(--blue) 100%);
                color: #FFFFFF;
                border-bottom: 4px solid var(--blue-light);
                border-radius: var(--radius-lg);
                padding: 20px 24px 18px 24px;
                text-align: center;
                margin-bottom: 1rem;
                box-shadow: 0 6px 20px rgba(20, 33, 92, 0.14);
            }
            .bstore-masthead h1 {
                margin: 0;
                font-family: 'Cormorant Garamond', Georgia, serif;
                font-size: 2.85rem;
                font-weight: 700;
                line-height: 1.12;
                color: #FFFFFF;
            }
            .bstore-masthead p {
                margin: 4px 0 0 0;
                font-size: 0.95rem;
                color: #DCE6FF;
                font-weight: 500;
                letter-spacing: 0.02em;
            }

            /* Full-width tabs */
            div[data-baseweb="tab-list"] {
                display: flex;
                width: 100%;
                gap: 0;
                border-bottom: 2px solid var(--border);
            }
            div[data-baseweb="tab-list"] button[data-baseweb="tab"] {
                flex: 1 1 0%;
                justify-content: center;
                font-weight: 600;
                color: #4A5568;
                padding: 10px 6px;
            }
            div[data-baseweb="tab-list"] button[data-baseweb="tab"][aria-selected="true"] {
                color: var(--blue);
                border-bottom-color: var(--blue);
            }

            /* Primary buttons */
            div.stButton > button[kind="primary"] {
                background-color: var(--blue);
                border-color: var(--blue);
                color: #FFFFFF;
                border-radius: 10px;
                font-weight: 600;
            }
            div.stButton > button[kind="primary"]:hover {
                background-color: var(--blue-dark);
                border-color: var(--blue-dark);
            }

            /* Hero Next Shift Card */
            .next-shift-hero {
                background: var(--surface);
                border: 1px solid var(--border);
                border-left: 5px solid var(--blue);
                border-radius: var(--radius-md);
                padding: 16px 20px;
                margin: 4px 0 12px 0;
                box-shadow: 0 3px 12px rgba(20, 33, 92, 0.05);
            }
            .next-shift-hero .ns-eyebrow {
                font-size: 0.74rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.06em;
                color: var(--blue);
                margin-bottom: 4px;
            }
            .next-shift-hero .ns-main {
                font-size: 1.35rem;
                font-weight: 700;
                color: var(--navy);
                line-height: 1.2;
            }
            .next-shift-hero .ns-sub {
                font-size: 0.88rem;
                color: #475569;
                margin-top: 3px;
            }

            /* Today horizontal pill */
            .today-pill {
                display: flex;
                align-items: center;
                justify-content: space-between;
                flex-wrap: wrap;
                gap: 8px 16px;
                background: var(--surface);
                border: 1px solid var(--border);
                border-left: 4px solid var(--blue);
                border-radius: 999px;
                padding: 9px 18px;
                margin: 6px 0 14px 0;
                box-shadow: 0 2px 8px rgba(20, 33, 92, 0.05);
                font-size: 0.92rem;
            }
            .today-pill .tp-date {
                font-weight: 700;
                color: var(--blue);
            }
            .today-pill .tp-staff {
                font-weight: 600;
                color: var(--navy);
            }

            /* Schedule Table (scrollable on phones) */
            .gcal-wrapper {
                border-radius: var(--radius-lg);
                overflow-x: auto;
                -webkit-overflow-scrolling: touch;
                box-shadow: 0 4px 16px rgba(45, 69, 174, 0.06);
                border: 1px solid var(--border);
                margin-top: 0.5rem;
                background-color: var(--surface);
            }
            .gcal-table {
                width: 100%;
                min-width: 680px;
                border-collapse: collapse;
            }
            .gcal-table th {
                background-color: var(--surface);
                color: var(--navy);
                padding: 13px 12px;
                text-align: center;
                font-weight: 700;
                font-size: 0.94rem;
                border-bottom: 2px solid var(--blue);
                border-right: 1px solid var(--border-light);
            }
            .gcal-table th:first-child {
                text-align: center;
                width: 140px;
                padding-left: 12px;
            }
            .gcal-table th:last-child {
                border-right: none;
            }
            .gcal-table th.today-col {
                background-color: var(--blue-today);
                color: var(--blue);
            }
            .th-date {
                display: block;
                font-size: 0.78rem;
                font-weight: 500;
                color: var(--muted);
                margin-top: 2px;
            }
            .today-dot {
                display: inline-block;
                width: 7px;
                height: 7px;
                border-radius: 50%;
                background-color: var(--blue);
                margin-left: 5px;
                vertical-align: middle;
            }
            .gcal-table td {
                padding: 10px 8px;
                vertical-align: top;
                border-top: 1px solid var(--border-light);
                border-right: 1px solid var(--border-light);
                font-size: 0.9rem;
                min-width: 120px;
                background-color: var(--surface);
                text-align: center;
            }
            .gcal-table td:last-child {
                border-right: none;
            }
            .gcal-table td.today-col {
                background-color: var(--blue-today);
            }
            .gcal-table td.shift-col {
                background-color: var(--blue-soft);
                color: var(--navy);
                font-weight: 700;
                text-align: center;
                padding: 12px 10px;
                white-space: nowrap;
                vertical-align: middle;
                font-size: 0.86rem;
            }
            .gcal-table td.open-cell {
                vertical-align: middle;
            }
            .open-badge {
                display: inline-block;
                padding: 6px 14px;
                border: 1.5px dashed var(--danger-border);
                border-radius: var(--radius-sm);
                color: var(--danger);
                background-color: var(--danger-bg);
                font-size: 0.78rem;
                font-weight: 700;
                letter-spacing: 0.05em;
            }
            .gcal-table td.closed-cell {
                background-color: #F8FAFC;
                color: #94A3B8;
                font-weight: 600;
                text-align: center;
                vertical-align: middle;
                font-size: 0.8rem;
                letter-spacing: 0.05em;
            }

            /* Solid fully colored name pills */
            .emp-chip {
                display: inline-block;
                padding: 6px 13px;
                margin: 3px 2px;
                border-radius: 14px;
                color: #FFFFFF;
                font-weight: 600;
                font-size: 0.9rem;
                line-height: 1.25;
                text-align: center;
                box-shadow: 0 2px 4px rgba(0, 0, 0, 0.12);
                border: none;
            }
            .emp-chip.preview-chip {
                padding: 6px 15px;
            }
            .emp-chip.dimmed {
                opacity: 0.28;
            }

            /* Checklists */
            .checklists-grid {
                display: grid;
                grid-template-columns: repeat(3, minmax(0, 1fr));
                gap: 16px;
                margin-top: 18px;
                align-items: stretch;
            }
            @media (max-width: 820px) {
                .checklists-grid {
                    grid-template-columns: 1fr;
                }
            }
            .checklist-card-v2 {
                display: flex;
                flex-direction: column;
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius-lg);
                overflow: hidden;
                box-shadow: 0 3px 12px rgba(20, 33, 92, 0.05);
                height: 100%;
            }
            .checklist-card-v2 .cl-header {
                background: var(--navy);
                color: #FFFFFF;
                padding: 11px 16px;
                font-family: 'Cormorant Garamond', Georgia, serif;
                font-size: 1.22rem;
                font-weight: 700;
                text-align: center;
                border-bottom: 3px solid var(--blue-light);
            }
            .checklist-card-v2 ol {
                margin: 0;
                padding: 14px 18px 16px 34px;
                color: #1F2937;
                font-size: 0.9rem;
                line-height: 1.55;
                flex: 1;
            }
            .checklist-card-v2 li {
                margin-bottom: 6px;
            }
            .checklist-card-v2 li:last-child {
                margin-bottom: 0;
            }

            /* Availability stacked calendar pills */
            div[data-testid="stPills"] {
                width: 100%;
            }
            div[data-testid="stPills"] > div {
                display: flex;
                flex-direction: column;
                gap: 4px;
                width: 100%;
            }
            div[data-testid="stPills"] button {
                width: 100%;
                justify-content: center;
                border-radius: 6px;
                border: 1px solid var(--border);
                background-color: var(--blue-soft);
                color: var(--navy);
                font-size: 0.84rem;
                font-weight: 600;
                padding: 5px 8px;
                margin: 0;
            }
            div[data-testid="stPills"] button:hover {
                border-color: var(--blue);
                background-color: #DCE5FA;
            }
            div[data-testid="stPills"] button[aria-pressed="true"],
            div[data-testid="stPills"] button[kind="pillsActive"] {
                background-color: var(--blue);
                border-color: var(--navy);
                color: #FFFFFF;
            }
            .avail-day-header {
                background: var(--navy);
                color: #FFFFFF;
                padding: 8px 10px;
                border-radius: var(--radius-sm);
                border-bottom: 3px solid var(--blue-light);
                text-align: center;
                font-weight: 700;
                font-size: 0.92rem;
                margin-bottom: 8px;
            }
            .avail-shift-group {
                font-size: 0.72rem;
                font-weight: 700;
                color: var(--blue);
                text-transform: uppercase;
                letter-spacing: 0.03em;
                text-align: center;
                margin: 8px 0 4px 0;
                padding-top: 5px;
                border-top: 1px dashed var(--border);
            }

            /* Make the Request Time Off expander stand out */
            div[data-testid="stExpander"] summary {
                background-color: var(--blue-soft);
                border: 1.5px solid var(--blue);
                border-radius: var(--radius-sm);
                color: var(--navy);
                font-weight: 700;
            }
            div[data-testid="stExpander"] summary:hover {
                background-color: #DCE5FA;
            }

            /* Status badges */
            .status-badge {
                display: inline-block;
                padding: 4px 12px;
                border-radius: 999px;
                font-weight: 700;
                font-size: 0.78rem;
                letter-spacing: 0.02em;
            }

            /* Metric card container polish */
            div[data-testid="stMetric"] {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius-md);
                padding: 14px 16px;
                box-shadow: 0 2px 8px rgba(20, 33, 92, 0.04);
            }
        </style>
        """,
        unsafe_allow_html=True,
    )