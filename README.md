# Monarch Market Intelligence (MMI)

[![Tests](https://github.com/Marthalamahithreddy/monarch-market-intelligence/actions/workflows/tests.yml/badge.svg)](https://github.com/Marthalamahithreddy/monarch-market-intelligence/actions/workflows/tests.yml)

A stock research app for everyday investors. Screen the S&P 500, read a company's financials with a link from each number to its SEC filing, and test trading rules on years they have not seen.

**[Try the live demo](https://marthalamahithreddy.github.io/monarch-market-intelligence/)**. It uses real SEC financials and simulated prices.

![Market map filtered to large companies above their 200-day average](docs/mmi-market.png)

## What it does

**Market map and screener.** All S&P 500 companies on one map and in one table. Filter by sector, size, valuation, trend and momentum. Save a screen, and the app re-runs it every 15 minutes while it is open and shows which companies joined or left.

**Company pages.** Up to ten years of statements from SEC filings, margins, free cash flow, share count, and how its valuation has changed. Compare up to five companies side by side.

**Watchlist.** Follow any US-listed stock and choose what counts as a big move, from 2% to 10%. The app marks stocks that moved that much today, lists their big moves over the last 30 trading days, and can send a browser notification while it is open.

**Strategy tester.** Three trading rules, each tested against buying and holding the stock after fees.

![Watchlist with today's big moves marked](docs/mmi-watchlist.png)

![Company page](docs/mmi-company.png)

![Ten years of Nvidia financials, each number linked to its SEC filing](docs/mmi-financials.png)

## Run it

You need [uv](https://docs.astral.sh/uv/) and [Bun](https://bun.sh).

```sh
cp .env.example .env    # then put your name and email in it
./start.sh              # http://127.0.0.1:8000
```

The SEC asks automated clients for a contact, so `SEC_IDENTITY` is sent to the SEC with each request and nowhere else. Without it, the app uses Yahoo Finance's shorter history and says so. No API keys are needed.

```sh
cd backend
uv run pytest                   # tests, no network needed
uv run python check_feeds.py    # calls every data source once
```

### The demo

`frontend/demo-data` holds saved data for a static version that needs no server. Its company financials are real, from SEC filings. **Its prices are simulated**, because Yahoo's may not be republished. The numbers come from this same Python code, run on simulated prices by `backend/make_demo.py`.

```sh
cd backend && uv run python make_demo.py     # rebuild the data (needs SEC_IDENTITY)
cd frontend && bun run build:demo            # writes a static site to dist-demo/
```

## How it works

```mermaid
flowchart LR
  subgraph Sources
    SEC[SEC EDGAR]
    Y[Yahoo Finance]
    W[Wikipedia: index members]
    F[FinanceDatabase: company names]
  end
  subgraph Backend [FastAPI backend]
    FIN[financials.py]
    M[market.py]
    SC[screener.py]
    ST[strategy.py + vectorbt]
    WL[watchlist.py]
    DB[(SQLite: saved screens, watchlist)]
    P[(Parquet: price history)]
  end
  UI[React app]
  SEC --> FIN
  Y --> M & FIN
  W & F --> M
  M --> SC & ST & FIN & WL
  M <--> P
  SC & WL <--> DB
  FIN & SC & ST & WL --> UI
```

### Ten years of financials that line up

Raw SEC data does not form a clean table. `financials.py` handles these problems:

- **Changing labels.** Companies switch the tag they use for the same line, so each line has an ordered list of tags.
- **Restatements.** A year is reported again in later filings. The app shows the newest figure and links to the filing it came from. It also keeps the date the year was first published, so past valuations use only reports that were out at the time.
- **Stock splits.** Old filings show share counts from before later splits. Only splits after each filing are applied.
- **Partial figures.** Some companies tag only part of their costs or debt. A worked-out gross profit is shown only if a second source agrees, and part of a debt is never shown as the whole.
- **Wrong units.** A few filings give share counts in thousands or millions. These are repaired using net income and earnings per share.

I compared the results with Yahoo Finance for 50 large companies over the four years both cover. Net income matched within 2% in 187 of 190 company-years, operating cash flow in 189, and total assets, shareholder equity and share counts in every year both sources had.

### A strategy test that is hard to fool

![Strategy tester](docs/mmi-tester.png)

- Signals use prices up to a day's close, and are filled at the next day's open.
- Settings are chosen on three past years, then traded for the next six months. Only those unseen months count.
- Every buy and sell pays a fee, and so does buy and hold.

The tests check this. They change future prices and confirm past results stay the same, they compare vectorbt with a separate simulator across every combination of settings, and they confirm that no strategy finds an edge in random prices.

## Limits

- Prices can be delayed or wrong, and Yahoo's data is for personal use. A public version would need a licensed source.
- The screener covers today's S&P 500. The strategy tester runs on one stock at a time, so choosing a stock you already know did well flatters the result.
- A stop loss or target is checked from the day after a trade opens, because daily prices do not show what happened first within a day.
- Figures are as each company reported them, so they can differ from sites that adjust them. Operating income includes one-off charges, and debt leaves out most leases. Disney reports segment operating income under the usual label, so its figure is higher than elsewhere.
- Banks and insurers do not report some lines, such as gross margin. Those stay blank.
- Past results do not predict future ones. This is not investment advice, and the app cannot place trades.

## Built with

[edgartools](https://github.com/dgunning/edgartools), [yfinance](https://github.com/ranaroussi/yfinance), [FinanceDatabase](https://github.com/JerBouma/FinanceDatabase), [vectorbt](https://github.com/polakowo/vectorbt) (free to use, but its licence does not allow selling it), [Lightweight Charts](https://github.com/tradingview/lightweight-charts) by TradingView, D3, FastAPI and React.
