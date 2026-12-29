"""Left-aligned B-Store masthead with logo and live open/closed chip."""
import base64
from pathlib import Path
import streamlit as st

_logo_path = Path(__file__).parent / "millie.png"
if "LOGO_BASE64" in st.secrets:
    LOGO = st.secrets["LOGO_BASE64"]
elif _logo_path.exists():
    LOGO = base64.b64encode(_logo_path.read_bytes()).decode()
else:
    LOGO = ""

CSS = """<style>
.bs-mast { display: flex; align-items: center; gap: 22px; flex-wrap: wrap;
  padding: 20px 26px; border-radius: 18px; margin-bottom: 12px;
  background: linear-gradient(115deg, #14215C 0%, #2D45AE 100%);
  box-shadow: 0 10px 28px rgba(20,33,92,.22); border-bottom: 4px solid #9CC3E8; }
.bs-arch { width: 72px; height: 90px; border-radius: 36px 36px 10px 10px;
  background: #fff; outline: 1px solid #9CC3E8; outline-offset: 4px;
  display: flex; align-items: center; justify-content: center; }
.bs-arch img { width: 64px; height: 80px; object-fit: contain; }
.bs-title { flex: 1; min-width: 200px; }
.bs-title small { color: #9CC3E8; font-size: .85rem; }
.bs-title div { color: #fff; font: 700 2.2rem/1.15 'Libre Caslon Text', Georgia, serif; }
.bs-meta { text-align: right; color: #DCE6FA; font-size: .9rem; }
.bs-chip { display: inline-block; margin-top: 6px; padding: 4px 12px; border-radius: 99px;
  background: rgba(255,255,255,.14); color: #fff; font-weight: 600; font-size: .8rem; }
.bs-chip::before { content: ""; display: inline-block; width: 8px; height: 8px;
  border-radius: 50%; margin-right: 7px; background: #B8C0D6; }
.bs-chip.open::before { background: #5BE38F; }
</style>
"""

def masthead(week_label, is_open, now_str=""):
    chip = "Open now" if is_open else "Closed now"
    state = "open" if is_open else ""
    now_html = (
        f'<span style="font-size:0.82rem; font-weight:500; opacity:0.85; margin-right:8px;">{now_str}</span>'
        if now_str
        else ""
    )
    st.markdown(
        CSS
        + '<div class="bs-mast">'
        + f'<div class="bs-arch"><img src="data:image/png;base64,{LOGO}" alt="Barnard bear"></div>'
        + '<div class="bs-title"><small>Barnard College Campus Store</small>'
        + '<div>B-Store Schedule</div></div>'
        + f'<div class="bs-meta">{week_label}<br>'
        + f'{now_html}<span class="bs-chip {state}">{chip}</span></div></div>',
        unsafe_allow_html=True,
    )

