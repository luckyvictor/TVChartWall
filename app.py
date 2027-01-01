"""TV Wall - several live TradingView charts stacked in one scrolling page, plus an EMA screener.

Pages
  Watchlist / Forex : TradingView charts (free embeddable Advanced Chart widget, no API key).
  Screener          : scans a US large-cap list (yfinance data) for EMA10 above EMA90 on 15m or 1H,
                      shows a summary table, then a wall of TradingView charts for the matches.
  Pin Bar           : same layout, scans closed 1H candles for pin bars (lower wick at least X% of the whole candle).

Pages, watchlists, timeframe and chart height live in the page URL, so bookmark /
"Add to Home screen" AFTER you have set things up.

Stock lists are read from  data/stocks_min_cap_{100b,50b,25b}.json  in your GitHub repo.
Optional Streamlit secrets (.streamlit/secrets.toml or the Cloud "Secrets" box):
    GITHUB_REPO   = "yourname/yourrepo"
    GITHUB_TOKEN  = "ghp_..."        # only needed for a private repo
    GITHUB_BRANCH = "main"           # optional, default "main"
If no repo is configured (or GitHub is unreachable) the app falls back to the copy of the
data/ folder that sits next to app.py.

requirements.txt:  streamlit, yfinance, pandas, requests

Run:  streamlit run app.py
"""
import html
import json
import os
import re
from datetime import datetime

import pandas as pd
import requests
import streamlit as st
import yfinance as yf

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

# chart page name -> URL parameter, default list, quick-add list
PAGES = {
    "Watchlist": {"param": "s", "default": DEFAULT_WATCHLIST, "presets": INDEX_PRESETS},
    "Forex": {"param": "f", "default": FOREX_MAJORS, "presets": FOREX_EXTRAS},
}
SCREENER = "Screener"
PINBAR = "Pin Bar"
ALL_PAGES = list(PAGES) + [SCREENER, PINBAR]
NAMES = dict(DEFAULT_WATCHLIST + FOREX_MAJORS + INDEX_PRESETS + FOREX_EXTRAS)

HEIGHTS = [300, 360, 420, 500, 630, 840, 1050, 1260]  # used by "Fixed" size mode
DEFAULT_FIXED = 420
SIZE_MODES = {"Auto": "auto", "1 / screen": "1", "2 / screen": "2", "3 / screen": "3", "Fixed": "fixed"}
LOCK_MODES = {"Scales": "scales", "Whole chart": "all", "Off": "off"}
EMA_LENGTHS = (90, 200)
EMA_COLOR = "#39FF14"  # neon lime, stands out on the dark background
EMA_LINE_WIDTH = 2  # TradingView's default is 1
_K = "moving average exponential.plot."
# EMA look, selectable in Layout > "EMA style" (the free widget's override handling is finicky, so each part can be
# tried on its own). "Default" = TradingView's plain blue line.
EMA_STYLES = {
    "Default": {},
    "Colour": {_K + "color": EMA_COLOR},
    "Width": {_K + "linewidth": EMA_LINE_WIDTH},
    "Colour + width": {_K + "color": EMA_COLOR, _K + "linewidth": EMA_LINE_WIDTH},
    "Colour (rgba)": {_K + "color": "rgba(57, 255, 20, 1)"},
}
COLUMN_MODES = {"1": 1, "2": 2, "3": 3, "4": 4}  # charts side by side: 1 phone, 2 iPad, 3 MacBook
# widest the page may grow for each column count
WALL_MAX_WIDTH = {1: "820px", 2: "1400px", 3: "100%", 4: "100%"}
BANNER_PX = 104  # sticky banner height, reserved when fitting charts to the screen
CHART_OVERHEAD_PX = 46  # label + gap that sit with every chart
MAX_CHARTS = 12
SYMBOL_OK = re.compile(r"^[A-Z0-9_.!&:\-]{1,40}$")  # symbols come from the URL, so keep them inert

# ------------------------------------------------------------------ screener configuration
GITHUB_DATA_DIR = "data"
LISTS = {
    "100b": {"label": "≥ $100B", "file": "stocks_min_cap_100b.json"},
    "50b": {"label": "≥ $50B", "file": "stocks_min_cap_50b.json"},
    "25b": {"label": "≥ $25B", "file": "stocks_min_cap_25b.json"},
}
DEFAULT_LIST = "100b"
# label -> (yfinance interval, yfinance period, minutes per bar, TradingView interval)
# periods are long enough to warm up an EMA90 and stay inside yfinance's intraday limits
SCAN_TFS = {
    "15min": {"yf_interval": "15m", "period": "1mo", "minutes": 15, "tv": "15"},
    "1H": {"yf_interval": "60m", "period": "3mo", "minutes": 60, "tv": "60"},
}
DEFAULT_SCAN_TF = "15min"
MIN_BARS = 120  # EMA90 needs a warm-up
BATCH_SIZE = 50
MAX_SCREENER_CHARTS = 50
TV_EXCHANGE = {"NASDAQ": "NASDAQ", "NYSE": "NYSE", "NYSE American": "AMEX", "AMEX": "AMEX", "NYSE ARCA": "AMEX"}
SCAN_MODES = {"trend": "EMA10 above EMA90", "cross": "Fresh cross up"}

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
    if page not in ALL_PAGES:
        page = "Watchlist"
    tf = qp.get("tf", "15m")
    if tf not in TIMEFRAMES:
        tf = "15m"
    wl = []
    if page in PAGES:
        raw = qp.get(PAGES[page]["param"])
        if raw is None:  # never customised -> defaults. (An empty value means the user cleared the list.)
            wl = list(PAGES[page]["default"])
        else:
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
    try:
        cols = int(qp.get("c", 1))
    except ValueError:
        cols = 1
    cols = cols if cols in COLUMN_MODES.values() else 1
    # EMA 90/200 overlay: on by default for every page; "e=0" in the URL switches it off
    e = qp.get("e")
    emas = e != "0"
    es = qp.get("es", "Default")
    es = es if es in EMA_STYLES else "Default"
    return page, wl, tf, z, px, lock, cols, emas, es


def write_state(wl, tf):
    st.query_params[PAGES[page]["param"]] = ",".join(s for s, _ in wl)
    st.query_params["tf"] = tf
    st.query_params["p"] = page


page, watchlist, tf, size_mode, fixed_px, lock, n_cols, show_emas, ema_style = read_state()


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
def timeframe_dialog(show_tf: bool = True):
    if show_tf:
        labels = list(TIMEFRAMES)
        for row in range(0, len(labels), 4):
            cols = st.columns(4)
            for col, lab in zip(cols, labels[row : row + 4]):
                if col.button(lab, key=f"tf{lab}", width="stretch", type="primary" if lab == tf else "secondary"):
                    write_state(watchlist, lab)
                    st.rerun()
        st.divider()
    else:
        st.caption("On the Screener page the chart timeframe follows the scan timeframe.")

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

    cur_cols = next(k for k, v in COLUMN_MODES.items() if v == n_cols)
    new_cols = st.segmented_control("Columns", list(COLUMN_MODES), default=cur_cols, selection_mode="single")
    if new_cols and new_cols != cur_cols:
        st.query_params["c"] = new_cols
        st.rerun()
    st.caption("Charts side by side, filled left to right then row by row. Try 1 on a phone, 2 on an iPad, "
               "3 on a MacBook. With 2 or more columns, Auto height fits two rows per screen.")

    new_emas = st.toggle("Show EMA 90 / 200 on the charts", value=show_emas)
    if new_emas != show_emas:
        st.query_params["e"] = "1" if new_emas else "0"
        st.rerun()
    if show_emas:
        new_style = st.segmented_control("EMA style", list(EMA_STYLES), default=ema_style, selection_mode="single")
        if new_style and new_style != ema_style:
            st.query_params["es"] = new_style
            st.rerun()
        st.caption("Default = TradingView's plain blue line. Colour = neon lime, Width = thicker line. "
                   "If the lines disappear with a style, pick another.")
    st.caption("On by default for every page. Applies to all charts.")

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
        "Page", ALL_PAGES, default=page, selection_mode="single", label_visibility="collapsed", width="stretch"
    )
    if choice and choice != page:
        st.query_params["p"] = choice
        st.rerun()
    if page in (SCREENER, PINBAR):
        if st.button("⚙  Layout", width="stretch"):
            timeframe_dialog(show_tf=False)
    else:
        c1, c2 = st.columns(2)
        if c1.button("☰  Watchlist", width="stretch"):
            watchlist_dialog()
        if c2.button(f"⏱  {tf} · Layout", width="stretch"):
            timeframe_dialog(show_tf=True)


# ------------------------------------------------------------------ charts
def fluid_css(mode: str, cols: int = 1) -> str:
    """Screen-relative chart height. Streamlit pins each iframe to a pixel height, so override it."""
    if mode == "fixed":
        return ""
    B, O = BANNER_PX, CHART_OVERHEAD_PX
    if mode == "auto" and cols > 1:  # side by side: two rows of charts per screen, either orientation
        h = f"max(260px, calc((100vh - {B}px) / 2 - {O}px))"
        hd = f"max(260px, calc((100dvh - {B}px) / 2 - {O}px))"
        rules = f"{{H}} {{ height: {h}; height: {hd}; }}"
    elif mode == "auto":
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




def tv_widget(symbol: str, interval: str, lock_mode: str, emas: bool = False, ema_style: str = "Default") -> str:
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
    if emas:  # TradingView's built-in exponential moving average, one instance per length
        cfg["studies"] = [{"id": "MAExp@tv-basicstudies", "inputs": {"length": n}} for n in EMA_LENGTHS]
        if EMA_STYLES.get(ema_style):  # applies to every EMA instance on the chart
            cfg["studies_overrides"] = dict(EMA_STYLES[ema_style])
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


def render_wall(items, interval_code: str):
    """Stack one TradingView chart per (tv_symbol, label) item."""
    st.markdown(
        f"<style>.block-container {{ max-width: {WALL_MAX_WIDTH[n_cols]} !important; }}</style>" + fluid_css(size_mode, n_cols),
        unsafe_allow_html=True,
    )
    first_px = fixed_px if size_mode == "fixed" else 420  # CSS replaces this for the fluid modes
    items = list(items)
    for start in range(0, len(items), n_cols):  # row by row, left to right
        row = items[start : start + n_cols]
        slots = [st.container()] if n_cols == 1 else st.columns(n_cols)
        for slot, (sym, label) in zip(slots, row):
            with slot:
                st.markdown(f'<div class="cw-label">{html.escape(label)}</div>', unsafe_allow_html=True)
                st.iframe(tv_widget(sym, interval_code, lock, show_emas, ema_style), height=first_px)


# ------------------------------------------------------------------ screener: data
def _secret(name, default=None):
    try:
        val = st.secrets.get(name)
    except Exception:
        val = None
    return val or os.environ.get(name) or default


def _read_local(fname: str):
    base = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(base, GITHUB_DATA_DIR, fname), os.path.join(GITHUB_DATA_DIR, fname)):
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    return None


def _read_github(fname: str):
    repo = _secret("GITHUB_REPO")
    if not repo:
        return None
    headers = {"Accept": "application/vnd.github.raw+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = _secret("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"https://api.github.com/repos/{repo}/contents/{GITHUB_DATA_DIR}/{fname}"
    try:
        r = requests.get(url, headers=headers, params={"ref": _secret("GITHUB_BRANCH", "main")}, timeout=20)
        if r.status_code == 200:
            return r.text
    except Exception:
        pass
    return None


@st.cache_data(ttl=3600, show_spinner=False)
def load_universe(fname: str):
    """GitHub first (freshest), local copy of data/ as the fallback. Returns (DataFrame, meta, source)."""
    for source, reader in (("GitHub", _read_github), ("local data/ folder", _read_local)):
        text = reader(fname)
        if not text:
            continue
        try:
            payload = json.loads(text)
            return pd.DataFrame(payload["rows"]), payload.get("meta", {}), source
        except Exception:
            continue
    raise FileNotFoundError(fname)


# ------------------------------------------------------------------ screener: scan
def strip_forming_candle(sub: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Drop the last bar if it has not closed yet (US cash session ends 16:00 New York)."""
    sub = sub.dropna(subset=["Close"])
    if sub.empty:
        return sub
    idx = sub.index
    if idx.tz is None:
        sub = sub.copy()
        sub.index = idx.tz_localize("UTC")
    now = pd.Timestamp.now(tz="America/New_York")
    while len(sub):  # a bar counts only once its end time has passed; drop any trailing bar that has not closed
        start = sub.index[-1].tz_convert("America/New_York")
        end = min(start + pd.Timedelta(minutes=minutes), start.normalize() + pd.Timedelta(hours=16))
        if end <= now:
            break
        sub = sub.iloc[:-1]
    return sub


def _extract(data, ticker: str, single: bool):
    if data is None or data.empty:
        return None
    if isinstance(data.columns, pd.MultiIndex):
        return data[ticker] if ticker in data.columns.get_level_values(0) else None
    return data if single else None


def scan_ema(universe: pd.DataFrame, tf_label: str, progress_cb=None) -> pd.DataFrame:
    """Compute EMA10 / EMA90 state for every ticker. Filtering happens afterwards, so the UI can switch
    between 'trend' and 'fresh cross' without downloading again."""
    cfg = SCAN_TFS[tf_label]
    meta = {}
    for _, r in universe.iterrows():
        sym = str(r["symbol"]).strip()
        meta[sym.replace(".", "-")] = r  # yfinance spells BRK.B as BRK-B
    tickers = list(meta)
    batches = [tickers[i : i + BATCH_SIZE] for i in range(0, len(tickers), BATCH_SIZE)]
    rows, missing = [], 0
    for bi, batch in enumerate(batches):
        try:
            data = yf.download(
                tickers=" ".join(batch),
                period=cfg["period"],
                interval=cfg["yf_interval"],
                group_by="ticker",
                threads=True,
                progress=False,
                auto_adjust=False,
            )
        except Exception:
            data = None
        for t in batch:
            try:
                sub = _extract(data, t, len(batch) == 1)
                if sub is None:
                    missing += 1
                    continue
                sub = strip_forming_candle(sub, cfg["minutes"])
                closes = sub["Close"].dropna().astype(float)
                if len(closes) < MIN_BARS:
                    missing += 1
                    continue
                ema10 = closes.ewm(span=10, adjust=False).mean()
                ema90 = closes.ewm(span=90, adjust=False).mean()
                diff = (ema10 - ema90).to_numpy()
                n = len(diff)
                above = bool(diff[-1] > 0)
                k = 0  # consecutive closed bars with EMA10 above EMA90, counting back from the latest
                if above:
                    for v in diff[::-1]:
                        if v > 0:
                            k += 1
                        else:
                            break
                crossed_in_data = above and k < n
                cross_time = None
                if crossed_in_data:
                    cross_time = closes.index[n - k].tz_convert("Europe/London").strftime("%d %b %H:%M")
                m = meta[t]
                rows.append({
                    "symbol": str(m["symbol"]).strip(),
                    "name": m.get("name", ""),
                    "exchange": m.get("exchange", ""),
                    "mcap_b": float(m.get("market_cap_b", float("nan"))),
                    "close": round(float(closes.iloc[-1]), 2),
                    "ema10": round(float(ema10.iloc[-1]), 2),
                    "ema90": round(float(ema90.iloc[-1]), 2),
                    "spread_pct": round(float((ema10.iloc[-1] - ema90.iloc[-1]) / ema90.iloc[-1] * 100), 2),
                    "above": above,
                    "bars_since_cross": (k - 1) if crossed_in_data else None,
                    "cross_time": cross_time,
                    "last_bar": closes.index[-1].tz_convert("Europe/London").strftime("%d %b %H:%M"),
                })
            except Exception:
                missing += 1
                continue
        if progress_cb:
            progress_cb((bi + 1) / len(batches))
    df = pd.DataFrame(rows)
    df.attrs["missing"] = missing
    return df


# ------------------------------------------------------------------ screener: page
def render_screener():
    qp = st.query_params
    list_keys = list(LISTS)
    cur_list = qp.get("sl", DEFAULT_LIST)
    cur_list = cur_list if cur_list in LISTS else DEFAULT_LIST
    cur_tf = qp.get("stf", DEFAULT_SCAN_TF)
    cur_tf = cur_tf if cur_tf in SCAN_TFS else DEFAULT_SCAN_TF

    list_key = st.radio(
        "Stock list (minimum market cap)", list_keys, index=list_keys.index(cur_list),
        format_func=lambda k: LISTS[k]["label"], horizontal=True,
    )
    tf_label = st.radio("Timeframe", list(SCAN_TFS), index=list(SCAN_TFS).index(cur_tf), horizontal=True)
    mode = st.radio("Condition", list(SCAN_MODES), format_func=SCAN_MODES.get, horizontal=True)
    recent = 5
    if mode == "cross":
        recent = int(st.number_input("Crossed up within the last N closed candles", 1, 100, 5))
    st.query_params["sl"] = list_key
    st.query_params["stf"] = tf_label

    if st.button("🔍  Run scan", type="primary", width="stretch"):
        try:
            universe, umeta, source = load_universe(LISTS[list_key]["file"])
        except Exception:
            st.error(
                f"Could not load `{GITHUB_DATA_DIR}/{LISTS[list_key]['file']}`. Put the data folder next to app.py, "
                "or set GITHUB_REPO (and GITHUB_TOKEN for a private repo) in the Streamlit secrets."
            )
            return
        bar = st.progress(0.0, text=f"Scanning {len(universe)} stocks on {tf_label}...")
        df = scan_ema(universe, tf_label, progress_cb=lambda p: bar.progress(p, text=f"Scanning... {int(p * 100)}%"))
        bar.empty()
        st.session_state["scan"] = {
            "list": list_key, "tf": tf_label, "df": df, "n": len(universe), "source": source,
            "built_at": umeta.get("built_at", ""), "at": datetime.now().strftime("%H:%M:%S"),
        }

    scan = st.session_state.get("scan")
    if not scan:
        st.caption("Pick a list and timeframe, then press **Run scan**. Data: Yahoo Finance via yfinance; "
                   "only closed candles are used.")
        return

    if scan["list"] != list_key or scan["tf"] != tf_label:
        st.warning(f"Showing results for {LISTS[scan['list']]['label']} on {scan['tf']}. Press Run scan to update.")
    st.caption(
        f"Scanned {scan['n']} stocks ({LISTS[scan['list']]['label']}, {scan['tf']}) at {scan['at']}. "
        f"List source: {scan['source']}"
        + (f", built {scan['built_at'][:10]}" if scan["built_at"] else "")
        + f". No usable data for {scan['df'].attrs.get('missing', 0)}."
    )

    df = scan["df"]
    if df.empty:
        st.error("No data came back from Yahoo Finance. Try again in a minute.")
        return
    res = df[df["above"]]
    if mode == "cross":
        res = res[res["bars_since_cross"].notna() & (res["bars_since_cross"] < recent)]
    # freshest cross first (0 = latest candle); stocks with no cross inside the data go last; ties by market cap.
    # The table and the chart wall both follow this order.
    res = res.assign(bars_since_cross=pd.to_numeric(res["bars_since_cross"], errors="coerce"))
    res = res.sort_values(["bars_since_cross", "mcap_b"], ascending=[True, False], na_position="last").reset_index(drop=True)

    st.subheader(f"{len(res)} matches" if len(res) != 1 else "1 match")
    if res.empty:
        st.info("Nothing matches right now.")
        return

    view = res.rename(columns={
        "symbol": "Symbol", "name": "Name", "exchange": "Exchange", "mcap_b": "Mkt cap ($B)", "close": "Close",
        "ema10": "EMA10", "ema90": "EMA90", "spread_pct": "Spread %", "bars_since_cross": "Bars since cross",
        "cross_time": "Cross at (UK)", "last_bar": "Last bar (UK)",
    }).drop(columns=["above"])
    st.dataframe(
        view, hide_index=True, width="stretch",
        column_config={
            "Mkt cap ($B)": st.column_config.NumberColumn(format="%.1f"),
            "Spread %": st.column_config.NumberColumn(format="%.2f"),
            "Bars since cross": st.column_config.NumberColumn(format="%d"),
        },
    )
    st.caption("Bars since cross: 0 = EMA10 crossed above EMA90 on the latest closed candle; blank = already above "
               "at the start of the downloaded history.")
    st.download_button("Download CSV", view.to_csv(index=False), file_name="ema_screen.csv", mime="text/csv")

    st.divider()
    cA, cB = st.columns([1, 1], vertical_alignment="center")
    show = cA.toggle("Show charts", value=True)
    n_show = int(cB.number_input("Max charts", 1, MAX_SCREENER_CHARTS, min(12, MAX_SCREENER_CHARTS)))
    if not show:
        return
    items = []
    for _, r in res.head(n_show).iterrows():
        tv_sym = r["symbol"].replace("-", ".")
        exch = TV_EXCHANGE.get(str(r["exchange"]))
        b = r["bars_since_cross"]
        if pd.isna(b):
            fresh = "above since start of data"
        elif int(b) == 0:
            fresh = f"crossed on latest candle ({r['cross_time']})"
        else:
            fresh = f"crossed {int(b)} candles ago ({r['cross_time']})"
        items.append((f"{exch}:{tv_sym}" if exch else tv_sym, f"{r['symbol']} · {r['name']} · {fresh}"))
    if len(res) > n_show:
        st.caption(f"Charts for the first {n_show} of {len(res)} matches, in table order.")
    render_wall(items, SCAN_TFS[scan["tf"]]["tv"])  # chart timeframe follows the scan timeframe


# ------------------------------------------------------------------ pin bar screener (1H)
PIN_STORE = 20  # closed candles kept per stock, so the "look back N candles" box needs no rescan
PIN_TF = "1H"


def scan_pinbar(universe: pd.DataFrame, progress_cb=None) -> pd.DataFrame:
    """One row per stock per recent closed 1H candle, with body / wick sizes. Filtering happens afterwards,
    so the wick %, look-back and green-only settings can change without downloading again."""
    cfg = SCAN_TFS[PIN_TF]
    meta = {str(r["symbol"]).strip().replace(".", "-"): r for _, r in universe.iterrows()}
    tickers = list(meta)
    batches = [tickers[i : i + BATCH_SIZE] for i in range(0, len(tickers), BATCH_SIZE)]
    rows, missing = [], 0
    for bi, batch in enumerate(batches):
        try:
            data = yf.download(
                tickers=" ".join(batch), period="1mo", interval=cfg["yf_interval"], group_by="ticker",
                threads=True, progress=False, auto_adjust=False,
            )
        except Exception:
            data = None
        for t in batch:
            try:
                sub = _extract(data, t, len(batch) == 1)
                if sub is None:
                    missing += 1
                    continue
                sub = strip_forming_candle(sub, cfg["minutes"])
                sub = sub.dropna(subset=["Open", "High", "Low", "Close"]).tail(PIN_STORE)
                if len(sub) < 5:
                    missing += 1
                    continue
                m = meta[t]
                n = len(sub)
                for k, (ts, c) in enumerate(sub.iterrows()):
                    o, h, l, cl = float(c["Open"]), float(c["High"]), float(c["Low"]), float(c["Close"])
                    rows.append({
                        "symbol": str(m["symbol"]).strip(),
                        "name": m.get("name", ""),
                        "exchange": m.get("exchange", ""),
                        "mcap_b": float(m.get("market_cap_b", float("nan"))),
                        "bars_ago": n - 1 - k,
                        "candle_time": ts.tz_convert("Europe/London").strftime("%d %b %H:%M"),
                        "open": o, "high": h, "low": l, "close": cl,
                        "body": abs(cl - o),
                        "lower_wick": min(o, cl) - l,
                        "upper_wick": h - max(o, cl),
                    })
            except Exception:
                missing += 1
                continue
        if progress_cb:
            progress_cb((bi + 1) / len(batches))
    df = pd.DataFrame(rows)
    df.attrs["missing"] = missing
    return df


def render_pinbar():
    qp = st.query_params
    list_keys = list(LISTS)
    cur_list = qp.get("sl", DEFAULT_LIST)
    cur_list = cur_list if cur_list in LISTS else DEFAULT_LIST

    list_key = st.radio(
        "Stock list (minimum market cap)", list_keys, index=list_keys.index(cur_list),
        format_func=lambda k: LISTS[k]["label"], horizontal=True,
    )
    st.radio("Timeframe", [PIN_TF], horizontal=True)  # fixed at 1H for this screener
    wick_pct = float(st.number_input(
        "Min lower wick, as % of the entire candle (high to low)", min_value=1.0, max_value=99.0,
        value=60.0, step=5.0,
        help="Lower wick = lower of open/close minus the low. 60 = the lower wick is at least 60% of the "
             "full high-to-low range, so the rest of the candle (body + upper wick) is at most 40%.",
    ))
    lookback = int(st.number_input("Pin bar within the last N closed candles", 1, PIN_STORE, 1))
    st.query_params["sl"] = list_key

    if st.button("🔍  Run scan", type="primary", width="stretch"):
        try:
            universe, umeta, source = load_universe(LISTS[list_key]["file"])
        except Exception:
            st.error(
                f"Could not load `{GITHUB_DATA_DIR}/{LISTS[list_key]['file']}`. Put the data folder next to app.py, "
                "or set GITHUB_REPO (and GITHUB_TOKEN for a private repo) in the Streamlit secrets."
            )
            return
        bar = st.progress(0.0, text=f"Scanning {len(universe)} stocks on {PIN_TF}...")
        df = scan_pinbar(universe, progress_cb=lambda p: bar.progress(p, text=f"Scanning... {int(p * 100)}%"))
        bar.empty()
        st.session_state["scan_pin"] = {
            "list": list_key, "df": df, "n": len(universe), "source": source,
            "built_at": umeta.get("built_at", ""), "at": datetime.now().strftime("%H:%M:%S"),
        }

    scan = st.session_state.get("scan_pin")
    if not scan:
        st.caption("Pick a list, then press **Run scan**. Finds pin bars (green or red) on closed 1H candles where the "
                   "lower wick is at least the chosen % of the whole candle. Data: Yahoo Finance via yfinance.")
        return

    if scan["list"] != list_key:
        st.warning(f"Showing results for {LISTS[scan['list']]['label']}. Press Run scan to update.")
    st.caption(
        f"Scanned {scan['n']} stocks ({LISTS[scan['list']]['label']}, {PIN_TF}) at {scan['at']}. "
        f"List source: {scan['source']}"
        + (f", built {scan['built_at'][:10]}" if scan["built_at"] else "")
        + f". No usable data for {scan['df'].attrs.get('missing', 0)}."
    )

    df = scan["df"]
    if df.empty:
        st.error("No data came back from Yahoo Finance. Try again in a minute.")
        return

    # Green or red candle alike: the lower wick must be at least wick_pct % of the entire candle (high - low).
    ratio = wick_pct / 100.0
    df = df.assign(rng=df["high"] - df["low"])
    ok = (df["bars_ago"] < lookback) & (df["rng"] > 0) & (df["lower_wick"] >= ratio * df["rng"] - 1e-9)
    res = df[ok].copy()
    # freshest candle first; one row per stock (its freshest pin bar); ties by market cap
    res = res.sort_values(["bars_ago", "mcap_b"], ascending=[True, False]).drop_duplicates("symbol").reset_index(drop=True)
    res["wick_pct"] = (res["lower_wick"] / res["rng"] * 100).round(0)
    res["colour"] = (res["close"] >= res["open"]).map({True: "Green", False: "Red"})

    st.subheader(f"{len(res)} matches" if len(res) != 1 else "1 match")
    if res.empty:
        st.info("Nothing matches right now.")
        return

    view = res[["symbol", "name", "exchange", "mcap_b", "colour", "open", "high", "low", "close", "lower_wick",
                "rng", "wick_pct", "bars_ago", "candle_time"]].rename(columns={
        "symbol": "Symbol", "name": "Name", "exchange": "Exchange", "mcap_b": "Mkt cap ($B)", "colour": "Candle",
        "open": "Open", "high": "High", "low": "Low", "close": "Close", "lower_wick": "Lower wick",
        "rng": "Full range", "wick_pct": "Lower wick %", "bars_ago": "Candles ago",
        "candle_time": "Time (UK)",
    })
    for col in ("Open", "High", "Low", "Close", "Lower wick", "Full range"):
        view[col] = view[col].round(2)
    st.dataframe(
        view, hide_index=True, width="stretch",
        column_config={
            "Mkt cap ($B)": st.column_config.NumberColumn(format="%.1f"),
            "Lower wick %": st.column_config.NumberColumn(format="%d"),
            "Candles ago": st.column_config.NumberColumn(format="%d"),
        },
    )
    st.caption("Candles ago: 0 = the latest closed 1H candle. Lower wick % = lower wick divided by the full "
               "high-to-low range, so 60 means the body and upper wick together are 40%.")
    st.download_button("Download CSV", view.to_csv(index=False), file_name="pinbar_screen.csv", mime="text/csv")

    st.divider()
    cA, cB = st.columns([1, 1], vertical_alignment="center")
    show = cA.toggle("Show charts", value=True)
    n_show = int(cB.number_input("Max charts", 1, MAX_SCREENER_CHARTS, min(12, MAX_SCREENER_CHARTS)))
    if not show:
        return
    items = []
    for _, r in res.head(n_show).iterrows():
        tv_sym = r["symbol"].replace("-", ".")
        exch = TV_EXCHANGE.get(str(r["exchange"]))
        b = int(r["bars_ago"])
        when = "pin bar on latest candle" if b == 0 else f"pin bar {b} candles ago"
        items.append((f"{exch}:{tv_sym}" if exch else tv_sym, f"{r['symbol']} · {r['name']} · {when} ({r['candle_time']})"))
    if len(res) > n_show:
        st.caption(f"Charts for the first {n_show} of {len(res)} matches, freshest first.")
    render_wall(items, SCAN_TFS[PIN_TF]["tv"])


# ------------------------------------------------------------------ main
if page == SCREENER:
    render_screener()
elif page == PINBAR:
    render_pinbar()
else:
    if not watchlist:
        st.info(f"The {page} page is empty. Tap **Watchlist** above to add charts.")
    render_wall([(s, n) for s, n in watchlist], TIMEFRAMES[tf])
