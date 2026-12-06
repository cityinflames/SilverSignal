# SilverSignal

An evidence-first Streamlit research dashboard for silver, gold, copper and selected stocks. Historical forecasts are evaluated against naive baselines; the application does not establish a reliable trading edge or execute trades.

## Run locally

Use Python 3.10 or newer. From the repository root:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

On Windows, you can also run `start_windows.bat`.

## Streamlit Cloud

Deploy `cityinflames/SilverSignal` from `main` with `app.py` as the main file path. Existing deployments targeting `streamlit_app.py` can retain that path: it delegates to the same dashboard. Dependencies are in `requirements.txt`.

## Market data and validation

Silver is the default market. Metals support Yahoo futures, bundled historical data and Date/Close CSV uploads. Copy the browser address after selecting a market to share that section. See [VERIFICATION.md](VERIFICATION.md) for historical evaluation results and limitations. Run `python -m unittest discover -v` in the repository root to repeat the software checks, and `python compare_backtests.py` for the historical silver comparison.

## Unified markets and prediction ledger

Choose Silver, Gold, Copper, or Stocks from Market. Within Stocks, select XEL or HE and use View to switch between the dividend calculator, price forecast, and forecast notebook. Copper is quoted in USD per pound and stocks in USD per share. Stock forecasts measure closing-price direction; the investment calculator separately models dividends.

Opening a recent live forecast records its UTC issue time, starting price, model probability, baseline, horizon, projection and model version in SQLite. The first issue is retained; settlement requires a later observation after the issue date on the same price basis. Each instrument has its own notebook. CSV uploads and archives are historical replay only. Scoring runs when the dashboard loads. Duplicate visits preserve the original call.

Set SILVERSIGNAL_LEDGER_DIR to a persistent directory to retain records across deployments. The default is local host storage. On a hosted service with ephemeral storage, export the notebook before redeploying or configure durable storage. These records are shared by visitors to that deployment.
