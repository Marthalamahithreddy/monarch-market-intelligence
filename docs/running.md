# Running MMI

To install the app, see the [README](../README.md#get-the-live-app). This page is about what comes after: updates, the icon, alerts by Telegram or email, and running MMI from the code.

## Updates

Once a day, MMI asks GitHub for the number of the newest version, and a note at the top says when there is one. Nothing about you is sent, and nothing is installed by itself. You can turn it off in Settings, under Updates.

From version 2.0 on, press **Update** and MMI does the rest. It backs up your data, checks the download, tries the new version on a copy of your data, and only then switches. If the new version does not start, MMI goes back to the one you had. The icon always opens the version in use. With version 1.9 or older, download the new MMI.zip by hand once more. A copy made with git is updated with `git pull`.

## The icon

The first start makes it. Settings, under Starting and stopping, has a switch that starts MMI when you sign in to your computer. It is off at first. For a copy made with git, press **Add** there to get the icon. If such a copy is on your Desktop, a Mac asks once whether MMI may open that folder: choose Allow.

On a Mac, MMI puts itself in `~/Library/Application Support/MMI/program`, so you never have to keep a downloaded folder. On Windows, the icon leads to the folder you unzipped, so keep that one.

## Removing MMI

On a Mac, press **Remove MMI** in Settings, under Starting and stopping. On Windows, remove the icon there, stop MMI and delete its folder. Your trades, notes and backups stay in both cases, and MMI finds them if you install it again.

MMI runs without a window, and writes what goes wrong into `mmi.log`, beside your trades. Your keys and your email address are left out of it. To see it work in a window instead, type `uv run python launch.py --window` in the `backend` folder.

## Alerts when the browser is closed

Copy `.env.example` to `.env`, in the app's folder or in the folder with your trades, and add the Telegram or email settings. While MMI is running, with or without its page, it checks prices you set every 3 minutes and everything else every 15. The simplest way to keep it running is the switch above. To get alerts without MMI running:

```sh
cd backend
uv run python send_alerts.py --test       # send yourself a test message
uv run python send_alerts.py --install    # check in the background on a Mac, while it is awake
uv run python send_alerts.py --uninstall  # stop
```

## When a source fails

The app keeps the last good copy of prices and profiles, shows when each price is from, and says so if it is out of date. With a free [Alpha Vantage](https://www.alphavantage.co/support/#api-key) key in `.env`, it also gets the latest daily price there when Yahoo has none. The **Data status** page, linked at the bottom of every page, shows when each source last worked.

```sh
cd backend
uv run python check_feeds.py    # calls every data source once
```

## Run it from the code

You need [uv](https://docs.astral.sh/uv/) and [Bun](https://bun.sh).

```sh
./start.sh              # builds the pages and serves http://127.0.0.1:8000
```

Add your SEC contact in Settings, or copy `.env.example` to `.env` and put it there. Without one, the app uses Yahoo Finance's shorter history and says so. A copy made with git keeps its trades and notes in its own `data` folder. A downloaded one keeps them in `~/Library/Application Support/MMI` on a Mac and `%LOCALAPPDATA%\MMI` on Windows.

To change the code and test it, see [CONTRIBUTING](../CONTRIBUTING.md).

The terminal command works from the code as well, without setting it up: `cd backend && uv run python mmi.py today`.

## The website

The app's prices come from Yahoo, which may not be republished, so the [website](https://marthalamahithreddy.github.io/monarch-market-intelligence/) shows none. Its map, charts and tables are drawn from SEC filings saved in `frontend/site-data`, made by the same Python code as the app's. Nothing on it loads from another service, and it has no cookies and no visitor counting. Its Privacy and Terms pages are linked at the bottom of every page.

Each company also has a page without scripts, such as `company/f/`, so that search engines can read it. `build:site` makes these pages and the sitemap from the saved data, with the app's own sections (`frontend/src/site/still.tsx`). To add a company, put it in the list in `backend/make_site.py` and run it with `--new`.

```sh
cd backend && uv run python make_site.py     # rebuild the data. Add --companies, --changes, --insiders or --signs for one part, or --new for new companies only
cd frontend && bun run build:site            # writes the website to dist-site/
```
