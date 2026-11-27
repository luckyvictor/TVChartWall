"""TV Wall - several live TradingView charts stacked in one scrolling page.

Uses TradingView's free embeddable Advanced Chart widget, so there is no data feed,
API key or password involved. Watchlist and timeframe live in the page URL, so
bookmark / "Add to Home screen" AFTER you have set them up.

Run:  streamlit run app.py
"""
import json
import re

import streamlit as st

st.set_page_config(page_title="TV Wall", page_icon="🕯️", layout="centered", initial_sidebar_state="collapsed")

# label -> TradingView interval code
TIMEFRAMES = {"1m": "1", "5m": "5", "15m": "15", "30m": "30", "1H": "60", "4H": "240", "1D": "D", "1W": "W"}

# TradingView symbol -> display name.
# IG:NASDAQ was confirmed as "US Tech 100 Cash" on TradingView.
# IG:SPX is a best guess for the S&P 500 and is NOT verified: if the chart shows an error,
# search "IG US 500" inside the chart (symbol box, top left) or edit it in the Watchlist menu.
DEFAULT_WATCHLIST = [
    ("IG:NASDAQ", "US Tech 100 Cash (IG)"),
    ("IG:SPX", "US 500 / S&P 500 (IG)"),
]
# same instruments from other feeds the widget usually allows - handy if the IG feed is blocked
PRESETS = [
    ("OANDA:NAS100USD", "US Tech 100 (OANDA)"),
    ("OANDA:SPX500USD", "US 500 (OANDA)"),
    ("CAPITALCOM:US100", "US Tech 100 (Capital.com)"),
    ("CAPITALCOM:US500", "US 500 (Capital.com)"),
    ("OANDA:XAUUSD", "Spot Gold (OANDA)"),
    ("OANDA:DE30EUR", "Germany 40 (OANDA)"),
    ("OANDA:UK100GBP", "FTSE 100 (OANDA)"),
    ("OANDA:US30USD", "Wall Street (OANDA)"),
]
MAX_CHARTS = 12
SYMBOL_OK = re.compile(r"^[A-Z0-9_.!&:\-]{1,40}$")  # symbols come from the URL, so keep them inert

st.markdown(
    """
<style>
header[data-testid="stHeader"], footer, #MainMenu {display:none;}
.block-container {padding: 0.4rem 0.5rem 3rem 0.5rem; max-width: 820px;}
.st-key-banner {position: sticky; top: 0; z-index: 999; background: #0e1117; padding: 0.4rem 0 0.3rem 0;
                border-bottom: 1px solid rgba(255,255,255,0.08);}
div[data-testid="stHorizontalBlock"] {flex-wrap: nowrap !important; gap: 0.4rem;}
div[data-testid="stColumn"] {min-width: 0 !important;}
iframe {border: 0; border-radius: 6px;}
.cw-label {color:#9aa0a6; font-size:0.78rem; margin: 0.5rem 0 0.1rem 0.2rem;}
</style>
""",
    unsafe_allow_html=True,
)


# ------------------------------------------------------------------ state (kept in the URL)
def read_state() -> tuple[list[tuple[str, str]], str]:
    qp = st.query_params
    tf = qp.get("tf", "15m")
    if tf not in TIMEFRAMES:
        tf = "15m"
    raw = qp.get("s", "")
    names = dict(DEFAULT_WATCHLIST + PRESETS)
    wl = []
    for sym in [x.strip().upper() for x in raw.split(",") if x.strip()]:
        if SYMBOL_OK.match(sym):
            wl.append((sym, names.get(sym, sym)))
    return (wl or list(DEFAULT_WATCHLIST)), tf


def write_state(wl: list[tuple[str, str]], tf: str) -> None:
    st.query_params["s"] = ",".join(s for s, _ in wl)
    st.query_params["tf"] = tf


watchlist, tf = read_state()
height = int(st.query_params.get("h", 420))


# ------------------------------------------------------------------ dialogs
@st.dialog("Watchlist")
def watchlist_dialog():
    wl = list(watchlist)
    st.caption(f"{len(wl)} of {MAX_CHARTS} charts. They appear in this order.")
    for i, (sym, name) in enumerate(wl):
        c1, c2, c3, c4 = st.columns([6, 1, 1, 1], vertical_alignment="center")
        c1.write(f"{name}  \n`{sym}`")
        if c2.button("▲", key=f"up{i}", disabled=i == 0):
            wl[i - 1], wl[i] = wl[i], wl[i - 1]
            write_state(wl, tf)
            st.rerun()
        if c3.button("▼", key=f"dn{i}", disabled=i == len(wl) - 1):
            wl[i + 1], wl[i] = wl[i], wl[i + 1]
            write_state(wl, tf)
            st.rerun()
        if c4.button("✕", key=f"rm{i}"):
            write_state(wl[:i] + wl[i + 1 :], tf)
            st.rerun()

    st.divider()
    sym = st.text_input("Add any TradingView symbol", placeholder="e.g. IG:NASDAQ or OANDA:XAUUSD")
    sym = sym.strip().upper()
    if sym and not SYMBOL_OK.match(sym):
        st.caption("Symbol can only contain letters, numbers and . : _ - ! &")
    if st.button("＋ Add symbol", disabled=not SYMBOL_OK.match(sym) or len(wl) >= MAX_CHARTS):
        write_state(wl + [(sym, sym)], tf)
        st.rerun()

    st.caption("Quick add (other feeds, in case an IG symbol will not load):")
    have = {s for s, _ in wl}
    for j, (s, n) in enumerate(PRESETS):
        if s in have:
            continue
        if st.button(f"＋ {n}", key=f"pre{j}", width="stretch", disabled=len(wl) >= MAX_CHARTS):
            write_state(wl + [(s, n)], tf)
            st.rerun()


@st.dialog("Timeframe")
def timeframe_dialog():
    labels = list(TIMEFRAMES)
    for row in range(0, len(labels), 4):
        cols = st.columns(4)
        for col, lab in zip(cols, labels[row : row + 4]):
            if col.button(lab, key=f"tf{lab}", width="stretch", type="primary" if lab == tf else "secondary"):
                write_state(watchlist, lab)
                st.rerun()
    h = st.select_slider("Chart height (px)", options=[300, 360, 420, 500, 600], value=min(
        [300, 360, 420, 500, 600], key=lambda v: abs(v - height)))
    if h != height:
        st.query_params["h"] = str(h)
        st.rerun()


# ------------------------------------------------------------------ banner
with st.container(key="banner"):
    c1, c2 = st.columns(2)
    if c1.button("☰  Watchlist", width="stretch"):
        watchlist_dialog()
    if c2.button(f"⏱  Timeframe · {tf}", width="stretch"):
        timeframe_dialog()


# ------------------------------------------------------------------ charts
def tv_widget(symbol: str, interval: str, h: int) -> str:
    cfg = {
        "autosize": True,
        "symbol": symbol,
        "interval": interval,
        "timezone": "Europe/London",
        "theme": "dark",
        "style": "1",  # candlesticks
        "locale": "en",
        "backgroundColor": "#0e1117",
        "gridColor": "rgba(255,255,255,0.06)",
        "allow_symbol_change": True,
        "hide_top_toolbar": True,
        "hide_side_toolbar": True,
        "hide_legend": False,
        "hide_volume": True,
        "withdateranges": False,
        "save_image": False,
        "calendar": False,
        "details": False,
        "hotlist": False,
        "support_host": "https://www.tradingview.com",
    }
    return f"""
<html><body style="margin:0;background:#0e1117">
<div class="tradingview-widget-container" style="height:{h}px;width:100%">
  <div class="tradingview-widget-container__widget" style="height:100%;width:100%"></div>
  <script type="text/javascript"
    src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>
  {json.dumps(cfg).replace('<', '\\u003c')}
  </script>
</div></body></html>"""


if not watchlist:
    st.info("Your watchlist is empty. Tap **Watchlist** above to add charts.")
for sym, name in watchlist:
    st.markdown(f'<div class="cw-label">{name}</div>', unsafe_allow_html=True)
    st.iframe(tv_widget(sym, TIMEFRAMES[tf], height), height=height)
