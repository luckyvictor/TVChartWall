# TV Wall (prototype)

Several live TradingView charts stacked in one scrolling page, with a top banner:
**Page switch** (Watchlist / Forex majors), **Watchlist** (add / remove / reorder / reset the current page)
and **Timeframe** (1m to 1W, chart height).
Uses TradingView's free embeddable chart widget: no API key, no password, no secrets.

## Run locally
    pip install -r requirements.txt
    streamlit run app.py

## Deploy (Streamlit Community Cloud)
1. Push this folder to GitHub (private is fine once Streamlit is authorised for private repos).
2. share.streamlit.io > Create app > pick the repo > main file `app.py` > Deploy.
No secrets needed, so the app link can stay public.

## Phone
Set your pages, timeframe and chart height first: they are stored in the page URL (?p=...&s=...&f=...&tf=...&h=...).
If your shortcut URL contains `h=`, that height wins over the app default (1260).
Then Chrome menu > Add to Home screen, so the shortcut keeps your setup.

## Symbols
- `IG:NASDAQ` = "US Tech 100 Cash" on TradingView (confirmed).
- `IG:SPX` for the S&P 500 is a GUESS. If it errors, click the symbol name in the chart,
  search "IG US 500" and note the exact symbol, then add it via Watchlist > Add any TradingView symbol./Users/user/Downloads/tv_wall/.streamlit/config.toml
- If TradingView refuses a feed in embedded widgets, use the Quick add alternatives (OANDA / Capital.com).

## Chart look
- The instrument name above each chart replaces TradingView's own legend (hidden to free up candles).
- The small TradingView logo bottom-left is a licence requirement of the free widget and cannot be removed.

## Limits
- Change symbols through the Watchlist menu (in-chart symbol change is switched off with the toolbar hidden).
- Real-time vs delayed depends on what TradingView gives anonymous embeds for each feed.
