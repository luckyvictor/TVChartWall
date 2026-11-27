# TV Wall (prototype)

Several live TradingView charts stacked in one scrolling page, with a top banner:
**Watchlist** (add / remove / reorder any TradingView symbol) and **Timeframe** (1m to 1W, chart height).
Uses TradingView's free embeddable chart widget: no API key, no password, no secrets.

## Run locally
    pip install -r requirements.txt
    streamlit run app.py

## Deploy (Streamlit Community Cloud)
1. Push this folder to GitHub (private is fine once Streamlit is authorised for private repos).
2. share.streamlit.io > Create app > pick the repo > main file `app.py` > Deploy.
No secrets needed, so the app link can stay public.

## Phone
Set your watchlist and timeframe first: they are stored in the page URL (?s=...&tf=...).
Then Chrome menu > Add to Home screen, so the shortcut keeps your setup.

## Symbols
- `IG:NASDAQ` = "US Tech 100 Cash" on TradingView (confirmed).
- `IG:SPX` for the S&P 500 is a GUESS. If it errors, click the symbol name in the chart,
  search "IG US 500" and note the exact symbol, then add it via Watchlist > Add any TradingView symbol.
- If TradingView refuses a feed in embedded widgets, use the Quick add alternatives (OANDA / Capital.com).

## Limits
- Charts you change from inside the widget (e.g. different symbol) are not saved; use the Watchlist menu.
- Real-time vs delayed depends on what TradingView gives anonymous embeds for each feed.
