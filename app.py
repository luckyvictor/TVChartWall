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

HEIGHTS = [300, 360, 420, 500, 630, 840, 1050, 1260]  # used by "Fixed" size mode
DEFAULT_FIXED = 420
SIZE_MODES = {"Auto": "auto", "1 / screen": "1", "2 / screen": "2", "3 / screen": "3", "Fixed": "fixed"}
LOCK_MODES = {"Scales": "scales", "Whole chart": "all", "Off": "off"}
BANNER_PX = 104  # sticky banner height, reserved when fitting charts to the screen
CHART_OVERHEAD_PX = 46  # label + gap that sit with every chart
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
    # chart size: z = auto | 1 | 2 | 3 (charts per screen) | fixed (uses h = pixels).
    # An old shortcut URL that only has h= keeps its fixed height.
    z = qp.get("z")
    if z not in SIZE_MODES.values():
        z = "fixed" if "h" in qp else "auto"
    try:
        px = int(qp.get("h", DEFAULT_FIXED))
    except ValueError:
        px = DEFAULT_FIXED
    px = max(200, min(px, 2000))
    lock = qp.get("k", "scales")
    if lock not in LOCK_MODES.values():
        lock = "scales"
    return page, wl, tf, z, px, lock


def write_state(wl, tf):
    st.query_params[PAGES[page]["param"]] = ",".join(s for s, _ in wl)
    st.query_params["tf"] = tf
    st.query_params["p"] = page


page, watchlist, tf, size_mode, fixed_px, lock = read_state()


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


@st.dialog("Timeframe & layout")
def timeframe_dialog():
    labels = list(TIMEFRAMES)
    for row in range(0, len(labels), 4):
        cols = st.columns(4)
        for col, lab in zip(cols, labels[row : row + 4]):
            if col.button(lab, key=f"tf{lab}", width="stretch", type="primary" if lab == tf else "secondary"):
                write_state(watchlist, lab)
                st.rerun()

    st.divider()
    cur_size = next(k for k, v in SIZE_MODES.items() if v == size_mode)
    size = st.segmented_control("Chart size", list(SIZE_MODES), default=cur_size, selection_mode="single")
    if size and size != cur_size:
        st.query_params["z"] = SIZE_MODES[size]
        if size == "Fixed":
            st.query_params["h"] = str(fixed_px)
        elif "h" in st.query_params:
            del st.query_params["h"]
        st.rerun()
    if size_mode == "fixed":
        px = st.select_slider("Height (px)", options=HEIGHTS, value=min(HEIGHTS, key=lambda v: abs(v - fixed_px)))
        if px != fixed_px:
            st.query_params["h"] = str(px)
            st.rerun()
    else:
        st.caption("Auto fits the charts to your screen: about 2 per screen on a phone held upright, 1 per screen on a "
                   "laptop or a sideways phone.")

    cur_lock = next(k for k, v in LOCK_MODES.items() if v == lock)
    new_lock = st.segmented_control("Touch lock", list(LOCK_MODES), default=cur_lock, selection_mode="single")
    if new_lock and new_lock != cur_lock:
        st.query_params["k"] = LOCK_MODES[new_lock]
        st.rerun()
    st.caption("Scales: the price and time axes ignore touches, so you cannot nudge the scale by accident. "
               "Whole chart: charts become display-only and the page always scrolls.")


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
    if c2.button(f"⏱  {tf} · Layout", width="stretch"):
        timeframe_dialog()


# ------------------------------------------------------------------ charts
def fluid_css(mode: str) -> str:
    """Screen-relative chart height. Streamlit pins each iframe to a pixel height, so override it."""
    if mode == "fixed":
        return ""
    B, O = BANNER_PX, CHART_OVERHEAD_PX
    if mode == "auto":
        portrait = "max(300px, 55vh)"
        landscape = f"max(320px, calc(100vh - {B}px - {O}px))"
        portrait_d = "max(300px, 55dvh)"
        landscape_d = f"max(320px, calc(100dvh - {B}px - {O}px))"
        rules = (
            f"{{H}} {{ height: {portrait}; height: {portrait_d}; }}\n"
            f"@media (orientation: landscape) {{ {{H}} {{ height: {landscape}; height: {landscape_d}; }} }}"
        )
    else:
        n = int(mode)
        a = f"max(240px, calc((100vh - {B}px) / {n} - {O}px))"
        b = f"max(240px, calc((100dvh - {B}px) / {n} - {O}px))"
        rules = f"{{H}} {{ height: {a}; height: {b}; }}"
    sel = (
        '[data-testid="stElementContainer"]:has(iframe[srcdoc]), '
        '[data-testid="stElementContainer"]:has(iframe[srcdoc]) > *, '
        '[data-testid="stElementContainer"] iframe[srcdoc]'
    )
    css = rules.replace("{H}", sel).replace("{ height:", "{ min-height: 0; flex: 0 0 auto; height:")
    # !important on every height declaration
    css = css.replace(";", " !important;").replace("; }", " }")
    return f"<style>{css}</style>"


def tv_widget(symbol: str, interval: str, lock_mode: str) -> str:
    cfg = {
        "autosize": False,  # explicit pixel size, worked out below from the iframe's own size
        "width": "100%",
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
    # Transparent shields sit on top of the chart so touches never reach the price/time scales.
    shields = {
        "scales": '<div class="shield" style="right:0;top:0;bottom:30px;width:72px"></div>'
        '<div class="shield" style="left:0;right:0;bottom:0;height:30px"></div>',
        "all": '<div class="shield" style="inset:0"></div>',
        "off": "",
    }[lock_mode]
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  html, body {{ margin:0; padding:0; height:100%; background:#0e1117; overflow:hidden; }}
  #mount {{ position:absolute; inset:0; }}
  .shield {{ position:absolute; z-index:5; background:transparent; touch-action:pan-y; }}
</style></head>
<body>
<div id="mount"></div>
{shields}
<script>
(function () {{
  var CFG = {payload};
  var mount = document.getElementById("mount");
  var built = 0, timer = null;
  function build() {{
    var h = Math.max(200, Math.round(window.innerHeight));
    built = h;
    mount.innerHTML = "";
    var box = document.createElement("div");
    box.className = "tradingview-widget-container";
    box.style.cssText = "width:100%;height:" + h + "px";
    var w = document.createElement("div");
    w.className = "tradingview-widget-container__widget";
    w.style.cssText = "width:100%;height:" + h + "px";
    box.appendChild(w);
    var cfg = JSON.parse(JSON.stringify(CFG));
    cfg.height = String(h);
    var s = document.createElement("script");
    s.src = "https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js";
    s.async = true;
    s.innerHTML = JSON.stringify(cfg);
    box.appendChild(s);
    mount.appendChild(box);
  }}
  window.addEventListener("resize", function () {{
    clearTimeout(timer);
    timer = setTimeout(function () {{
      if (Math.abs(Math.round(window.innerHeight) - built) >= 30) build();   // rotate / resize -> refit
    }}, 500);
  }});
  build();
}})();
</script>
</body></html>"""


if not watchlist:
    st.info(f"The {page} page is empty. Tap **Watchlist** above to add charts.")
st.markdown(fluid_css(size_mode), unsafe_allow_html=True)
first_px = fixed_px if size_mode == "fixed" else 420  # CSS replaces this for the fluid modes
for sym, name in watchlist:
    st.markdown(f'<div class="cw-label">{name}</div>', unsafe_allow_html=True)
    st.iframe(tv_widget(sym, TIMEFRAMES[tf], lock), height=first_px)
