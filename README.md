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

Opening a recent live forecast or running the daily job records its UTC issue time, starting price, model probability, baseline, horizon, projection and model version in PostgreSQL when configured, otherwise in local SQLite. The first issue is retained; settlement requires a later observation after the issue date on the same price basis. Each instrument has its own notebook. CSV uploads and archives are historical replay only. Scoring runs when the dashboard loads or the daily job runs. Duplicate visits preserve the original call.

For durable cloud storage, set the root-level Streamlit secret `SILVERSIGNAL_DATABASE_URL` to a PostgreSQL URI (Neon pooled URI with TLS enabled). Never commit credentials. When configured, connection errors are reported and no SQLite fallback is used. The app creates the schema and imports any surviving trusted host SQLite ledger once per symbol without replacing existing PostgreSQL rows. Export each existing notebook CSV before redeploying because the host files may disappear before migration. CSV export remains available; recovery from exported CSVs is a separate administrator task, not a public upload feature. Local SQLite remains available when the secret is absent; set `SILVERSIGNAL_LEDGER_DIR` to a persistent directory. Records are shared by visitors to that deployment.

## Automatic daily forecasts

The Daily SilverSignal forecasts workflow runs on main at 03:17 America/Los_Angeles daily (GitHub may delay scheduled runs). It can also be manually dispatched on main from Actions. Configure the repository Actions secret SILVERSIGNAL_DATABASE_URL independently of the Streamlit secret; never commit the URI. The workflow uses 10 years of Yahoo history for SI=F, GC=F, HG=F, XEL and HE, with 5, 10, 20 and 60 session horizons. It ignores the current New York calendar date, uses the actual issue time, retains the first record for each key, and settles matured outcomes through the existing ledger logic. No new record is made for a duplicate or stale price date. Each run can confirm up to 20 eligible forecasts; this is not the number of newly inserted records. A provider, stale-data or database failure is reported as an unsuccessful run, but processing continues for other instruments. No SQLite fallback or historical backfilling is attempted. Weekends/holidays may have no new records. Check Actions logs for results; test runs use only a disposable database. GitHub can disable scheduled workflows in inactive public repositories, and successful jobs do not establish forecast accuracy.

## Wealth Builder

Open Wealth Builder in the sidebar (or use ?workspace=wealth). Historical comparisons use SLV, GLD, SPY, XEL and HE, actual fund and stock prices, common trading dates, identical deposits, optional dividend reinvestment, cash dividend counterfactuals and asset total-return drawdown. Available crash presets depend on the selected assets' history. Select fewer assets for earlier dates. Historical data uses the existing Yahoo feed from 2000 onward, subject to inception and availability; no synthetic pre-inception values. The forward simulator uses editable constant effective annual returns, monthly deposits and inflation-adjusted ending values, not predictions. No writes to forecast ledgers. No changes to the daily forecasting job.

## Dividend Discovery

In Wealth Builder, open Dividend Discovery. Choose 10, 25 or 50 years, a contribution amount and a bounded starter universe, optionally adding up to five tickers. Yahoo maximum daily price/dividend data is requested separately from the existing 2000-onward calculator. Compare on exact monthly benchmark purchase dates, using adjusted close for reinvested dividends. The XEL benchmark determines the end date and requires full requested history; other symbols (including SPY) lacking matching dates are excluded, never filled. The 50-year option may not be possible with the available data. Candidate lists are not certified Dividend Kings and are not a complete historical universe. A recorded dividend in the latest 12 months is required for candidates; payment years are not dividend-increase streaks. Results rank by closeness to XEL, not a recommendation. External research links are independent websites, not integrated data sources. No changes to the forecast model, ledger or scheduler.

## Mobile scenario recovery

Wealth Builder stores validated historical comparison inputs, future calculator assumptions and Dividend Discovery search controls in wb_ URL query parameters. Browser reloads and bookmarks restore the selected workspace view and inputs without writing account data to the forecast ledger. Dates outside the available shared history are explicitly limited with a warning. Restored Dividend Discovery controls require a new Search (results are not stored in the URL); results can change with data-provider revisions. Use Copy / share comparison summary for copyable text or a TXT download. URLs contain contribution amounts and other inputs, so share only intentionally. No new backend or browser extension is required.
