"""TV Wall - several live TradingView charts stacked in one scrolling page.

Uses TradingView's free embeddable Advanced Chart widget, so there is no data feed,
API key or password involved. Pages, watchlists, timeframe and chart height live in the
page URL, so bookmark / "Add to Home screen" AFTER you have set things up.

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
# IG:SPX is a best guess for the S&P 500 (NOT verified): if the chart shows an error,
# use Watchlist > Add any TradingView symbol with the exact symbol.
DEFAULT_WATCHLIST = [
    ("IG:NASDAQ", "US Tech 100 Cash (IG)"),
    ("IG:SPTRD", "US 500 Cash (IG)"),
    ("IG:DAX", "Germany Cash 40 (IG)"),
    ("IG:SPOTGOLD", "SPOT GOLD (IG)"),
]
FOREX_MAJORS = [
    ("OANDA:EURUSD", "EUR/USD"),
    ("OANDA:GBPUSD", "GBP/USD"),
    ("OANDA:USDJPY", "USD/JPY"),
    ("OANDA:USDCHF", "USD/CHF"),
    ("OANDA:AUDUSD", "AUD/USD"),
    ("OANDA:USDCAD", "USD/CAD"),
    ("OANDA:NZDUSD", "NZD/USD"),
]
# quick-add buttons: same instruments from other feeds the widget usually allows
INDEX_PRESETS = [
    ("OANDA:NAS100USD", "US Tech 100 (OANDA)"),
    ("OANDA:SPX500USD", "US 500 (OANDA)"),
    ("CAPITALCOM:US100", "US Tech 100 (Capital.com)"),
    ("CAPITALCOM:US500", "US 500 (Capital.com)"),
    ("OANDA:XAUUSD", "Spot Gold (OANDA)"),
    ("OANDA:DE30EUR", "Germany 40 (OANDA)"),
    ("OANDA:UK100GBP", "FTSE 100 (OANDA)"),
    ("OANDA:US30USD", "Wall Street (OANDA)"),
]
FOREX_EXTRAS = [
    ("OANDA:EURGBP", "EUR/GBP"),
    ("OANDA:EURJPY", "EUR/JPY"),
    ("OANDA:GBPJPY", "GBP/JPY"),
    ("OANDA:AUDJPY", "AUD/JPY"),
    ("OANDA:XAUUSD", "Spot Gold (OANDA)"),
]

# page name -> URL parameter, default list, quick-add list
PAGES = {
    "Watchlist": {"param": "s", "default": DEFAULT_WATCHLIST, "presets": INDEX_PRESETS},
    "Forex": {"param": "f", "default": FOREX_MAJORS, "presets": FOREX_EXTRAS},
}
NAMES = dict(DEFAULT_WATCHLIST + FOREX_MAJORS + INDEX_PRESETS + FOREX_EXTRAS)

HEIGHTS = [420, 630, 840, 1050, 1260, 1500]
DEFAULT_HEIGHT = 1260  # 3 x the old default of 420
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
def read_state():
    qp = st.query_params
    page = qp.get("p", "Watchlist")
    if page not in PAGES:
        page = "Watchlist"
    tf = qp.get("tf", "15m")
    if tf not in TIMEFRAMES:
        tf = "15m"
    raw = qp.get(PAGES[page]["param"])
    if raw is None:  # never customised -> defaults. (An empty value means the user cleared the list.)
        wl = list(PAGES[page]["default"])
    else:
        wl = []
        for sym in [x.strip().upper() for x in raw.split(",") if x.strip()]:
            if SYMBOL_OK.match(sym) and sym not in {s for s, _ in wl}:
                wl.append((sym, NAMES.get(sym, sym)))
    try:
        height = int(qp.get("h", DEFAULT_HEIGHT))
    except ValueError:
        height = DEFAULT_HEIGHT
    return page, wl, tf, max(200, min(height, 2000))


def write_state(wl, tf):
    st.query_params[PAGES[page]["param"]] = ",".join(s for s, _ in wl)
    st.query_params["tf"] = tf
    st.query_params["p"] = page


page, watchlist, tf, height = read_state()


# ------------------------------------------------------------------ dialogs
@st.dialog("Watchlist")
def watchlist_dialog():
    wl = list(watchlist)
    st.caption(f"Editing the **{page}** page: {len(wl)} of {MAX_CHARTS} charts, shown in this order.")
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
    sym = st.text_input("Add any TradingView symbol", placeholder="e.g. IG:NASDAQ or OANDA:XAUUSD").strip().upper()
    if sym and not SYMBOL_OK.match(sym):
        st.caption("Symbol can only contain letters, numbers and . : _ - ! &")
    if st.button("＋ Add symbol", disabled=not SYMBOL_OK.match(sym) or len(wl) >= MAX_CHARTS):
        write_state(wl + [(sym, NAMES.get(sym, sym))], tf)
        st.rerun()

    have = {s for s, _ in wl}
    options = [(s, n) for s, n in PAGES[page]["presets"] if s not in have]
    if options:
        st.caption("Quick add:")
        for j, (s, n) in enumerate(options):
            if st.button(f"＋ {n}", key=f"pre{j}", width="stretch", disabled=len(wl) >= MAX_CHARTS):
                write_state(wl + [(s, n)], tf)
                st.rerun()

    st.divider()
    if st.button(f"Reset the {page} page to its default list", width="stretch"):
        write_state(list(PAGES[page]["default"]), tf)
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
    h = st.select_slider("Chart height (px)", options=HEIGHTS, value=min(HEIGHTS, key=lambda v: abs(v - height)))
    if h != height:
        st.query_params["h"] = str(h)
        st.rerun()


# ------------------------------------------------------------------ banner
with st.container(key="banner"):
    choice = st.segmented_control(
        "Page", list(PAGES), default=page, selection_mode="single", label_visibility="collapsed", width="stretch"
    )
    if choice and choice != page:
        st.query_params["p"] = choice
        st.rerun()
    c1, c2 = st.columns(2)
    if c1.button("☰  Watchlist", width="stretch"):
        watchlist_dialog()
    if c2.button(f"⏱  Timeframe · {tf}", width="stretch"):
        timeframe_dialog()


# ------------------------------------------------------------------ charts
def tv_widget(symbol: str, interval: str, h: int) -> str:
    cfg = {
        "autosize": False,  # explicit size: the widget was ignoring the container height before
        "width": "100%",
        "height": str(h),
        "symbol": symbol,
        "interval": interval,
        "timezone": "Europe/London",
        "theme": "dark",
        "style": "1",  # candlesticks
        "locale": "en",
        "backgroundColor": "#0e1117",
        "gridColor": "rgba(255,255,255,0.06)",
        "allow_symbol_change": False,
        "hide_top_toolbar": True,
        "hide_side_toolbar": True,
        "hide_legend": True,  # the instrument name is already shown above each chart
        "hide_volume": True,
        "withdateranges": False,
        "save_image": False,
        "calendar": False,
        "details": False,
        "hotlist": False,
        "support_host": "https://www.tradingview.com",
    }
    payload = json.dumps(cfg).replace("<", "\\u003c")
    # DOCTYPE + 100% sizing: without a doctype the iframe renders in quirks mode and percentage heights break
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  html, body {{ margin:0; padding:0; height:100%; background:#0e1117; overflow:hidden; }}
  .tradingview-widget-container, .tradingview-widget-container__widget {{ height:{h}px; width:100%; }}
  .tradingview-widget-container iframe {{ height:{h}px !important; width:100% !important; }}
</style></head>
<body>
<div class="tradingview-widget-container">
  <div class="tradingview-widget-container__widget"></div>
  <script type="text/javascript"
    src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>
  {payload}
  </script>
</div>
</body></html>"""


if not watchlist:
    st.info(f"The {page} page is empty. Tap **Watchlist** above to add charts.")
for sym, name in watchlist:
    st.markdown(f'<div class="cw-label">{name}</div>', unsafe_allow_html=True)
    st.iframe(tv_widget(sym, TIMEFRAMES[tf], height), height=height)
