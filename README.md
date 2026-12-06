# 🎈 Blank app template

A simple Streamlit app template for you to modify!

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://blank-app-template.streamlit.app/)

### How to run it on your own machine

Prerequisite: install `uv` if you don't already have it.

```
$ curl -LsSf https://astral.sh/uv/install.sh | sh
```

1. Sync the dependencies

   ```
   $ uv sync
   ```

2. Run the app

   ```
   $ uv run streamlit run streamlit_app.py
   ```

## Gold research

In the Dashboard or Forecast notebook, choose Gold in the Market menu. The dashboard supports Yahoo GC=F daily gold futures, the bundled November 2016–November 2026 price archive, and a personal Date/Close CSV. Silver stays the default. Gold uses the same walk-forward procedure as silver. Each metal has its own live notebook, exports and data-source controls. Archived and uploaded prices never create live calls. Gold notebook data is stored in gold-forecasts.sqlite3 alongside the existing silver database.

The main Market menu switches between Silver, Gold and Stocks. Copy the browser address after choosing a market to share that section directly. Stocks includes the XEL and HE investment calculators.

## Unified markets and prediction ledger

Choose Silver, Gold, Copper, or Stocks from Market. Within Stocks, select XEL or HE and use View to switch between the dividend calculator, price forecast, and forecast notebook. Copper is quoted in USD per pound and stocks in USD per share. Stock forecasts measure closing-price direction; the investment calculator separately models dividends.

Opening a recent live forecast records its UTC issue time, starting price, model probability, baseline, horizon, projection and model version in SQLite. The first issue is retained; settlement requires a later observation after the issue date on the same price basis. Each instrument has its own notebook. CSV uploads and archives are historical replay only. Scoring runs when the dashboard loads. Duplicate visits preserve the original call.

Set SILVERSIGNAL_LEDGER_DIR to a persistent directory to retain records across deployments. The default is local host storage. On a hosted service with ephemeral storage, export the notebook before redeploying or configure durable storage. These records are shared by visitors to that deployment.
