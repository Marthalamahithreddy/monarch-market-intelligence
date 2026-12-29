# Monarch Market Intelligence (MMI)

A stock research app for everyday investors, with live US prices. It runs on your own computer, is free, and explains itself as you go: every section has a small **?**, and a searchable guide covers the rest.

See what moves a stock, what it could return and why that may be wrong, what a company changed in its latest SEC reports, what your own shares would have lost in the last four big falls, and whether you are on track for what you are saving for.

**Look around first:** the [website](https://marthalamahithreddy.github.io/monarch-market-intelligence/) needs no download and works on phones. It shows 48 large companies from their SEC filings: their accounts, what changed in their reports, warning signs and Compare. Live prices, your portfolio and Practice are only in the app.

## Get the live app

MMI is free and needs a Mac with an Apple chip (M1 or newer), or Windows.

### On a Mac

Open **Terminal** (press ⌘ and Space, and type Terminal), paste this line and press Return:

```sh
curl -fsSL https://marthalamahithreddy.github.io/monarch-market-intelligence/install.sh | sh
```

It downloads about 130 MB, takes a few minutes and asks for no password. Then MMI opens in your browser. You can [read what the line does](frontend/site-data/install.sh) first.

**Without Terminal:** download [**MMI.zip**](https://github.com/Marthalamahithreddy/monarch-market-intelligence/releases/latest/download/MMI.zip), unzip it and double-click **Start MMI**. Your Mac blocks it the first time, because MMI is not signed with a paid Apple certificate. Open System Settings, then Privacy & Security, scroll down and choose **Open Anyway**. Afterwards you can delete what you downloaded.

### On Windows

Download [**MMI.zip**](https://github.com/Marthalamahithreddy/monarch-market-intelligence/releases/latest/download/MMI.zip), unzip it where it can stay, and double-click **Start MMI**. If Windows blocks it, choose More info, then Run anyway.

### From then on

- Open MMI with its butterfly icon: in the Applications folder of your home folder on a Mac, or in the Start menu on Windows.
- MMI keeps running when you close its page. To end it, press **Stop MMI** in Settings.
- Add your name and email when the app asks. The SEC wants a contact from every program that reads its filings, and it is the only one to receive them.

What is new in each version is in the [changelog](CHANGELOG.md).

There is no account to create and no key to buy. Your trades and notes stay on your computer, apart from the program, so a newer copy finds them again.

### What is real

| | Where | How it is marked |
|---|---|---|
| **Real** | Prices, company accounts, filings and your own trades | No mark. Accounts link to their filing |
| **Your own figure** | Cash, bonds, a home and other things you type in | Its date, and "old" after three months |
| **Estimate** | Outlook, your goals, Will your money last, What if it falls, What you really own, what fund fees add up to, coming dividends and dates | A dashed mark: estimate or expected |
| **Pretend money** | The Practice page only, at real prices | "Pretend money" beside its title |

![Market map of the largest US-listed companies, coloured by today's change](docs/mmi-market.png)

## Why Monarch

A monarch butterfly is a good picture of how markets work, and of what this app tries to do.

- **Small changes matter.** The meteorologist Edward Lorenz asked whether a butterfly's wings in Brazil could set off a tornado in Texas. His point was that tiny changes can have large effects that nobody can predict. So MMI shows you the small changes: a reworded risk, a new debt, a director buying shares. Its one look ahead, the Outlook, is marked as an estimate and says how far off it could be.
- **The journey is longer than one life.** Monarchs migrate up to 3,000 miles, and it takes several generations to complete the round trip. Investing rewards the same patience, so MMI shows up to 20 years of a company, not only today's price.
- **Companies change form.** A caterpillar becomes a butterfly out of sight. A company can change just as quietly, in the pages of its reports. The app compares each report with the last one, and checks your own reasons against it.

The market map borrows the monarch's wing: cells of colour that shrink to small spots towards the edge.

## What it does

**Market map and screener.** About 4,000 US-listed companies in one table, with the 500 largest matches on a map. Switch to the S&P 500 alone, or to about 5,000 with the smallest ones, with one press. Orange fell and blue rose. Colour the map by today's change or by distance from the 50-day or 200-day average, choose a sector to see only that one, or filter by size, valuation, trend and momentum with ready-made steps or your own range. If nothing matches, the app names the filter to drop. Save a screen, and the app re-runs it every 15 minutes while it is open and shows which companies joined or left.

**Find strong companies.** Search about 3,400 companies by how their business does: sales growth, profit, years of profit in a row, spare cash and debt. Five ready-made lists, such as Steady earners and Profit without debt, give you a start, and you can change every filter. The figures come from the companies' reports to the SEC and are renewed once a week. A figure that is missing or does not fit the others is left out.

![Steady earners: companies with ten years of profit and little debt](docs/mmi-strong.png)

**Company pages.** A price chart from the last day to all the years there are, for some companies back to 1962, coloured by whether the price is above or below where it started, with the shares traded each day under it. The stock's return next to the S&P 500's. Up to 20 years of statements from SEC filings, back to about 2007, with margins, free cash flow, share count, and how its valuation has changed. A short profile says what the company does, when it was founded, where it is based and how many people work there, with its products, divisions and customers sorted into lists.

**Compare.** Put up to five companies next to each other. See what $1,000 in each would have become, who grows the most, who keeps the most profit, what each one costs and how far it fell. The best figure in each row is marked, and MMI says how alike the companies move. Start from a ready-made group, what you own, your watchlist or companies in the same business.

![Coca-Cola, PepsiCo and Microsoft next to each other](docs/mmi-compare.png)

![Apple's page, with its price to earnings shown as high next to its own past](docs/mmi-company.png)

**Outlook.** Bullish, about average or bearish, over the next five years. It is an estimate built on two numbers you can change: how fast profit grows, and what people will pay for it. Beside the answer stand its range, how sure it is, what speaks for and against it, and what could go wrong. Confidence is never better than medium.

![Microsoft's outlook, with the two numbers behind it](docs/mmi-outlook.png)

**What moves this stock.** Whether oil, interest rates or the dollar have really moved it since 2007, after taking out what the whole market did. If there is no steady link, it says so.

**Try it.** Three graphs to play with on each company page. Drag to any day since it was listed to see what your money would have become, next to an S&P 500 fund, and how low it went on the way. Slide from 1 day to 15 years to see how often waiting paid off. Watch where each $1 of sales goes, penny by penny, through up to 20 years of accounts.

![What $1,000 put into Apple twenty years ago would have become](docs/mmi-try.png)

![A hundred dots show how one-year waits with Apple turned out](docs/mmi-waiting.png)

**Is that normal?** Under the headline numbers, the company page says whether they are usual. The price to earnings is set against the company's own past five years and against similar companies, the day's move against how far the price usually goes, and the company's value against the rest of the S&P 500.

**Dividends.** What $1,000 of shares pays in a year, every year of payments with one-off extras marked, how many years in a row it raised them, every cut, and how much of its spare cash they take up.

![Coca-Cola's dividends over the years](docs/mmi-dividends.png)

**What changed.** Annual reports repeat most of their wording every year. Open it from your watchlist, your portfolio or a company's page. It compares the latest annual and quarterly reports with the ones before, and highlights only the sentences that are new, gone or reworded. It covers risk factors, legal proceedings and management's discussion, next to how the quarter's and the year's numbers moved. Passages about serious subjects, such as lawsuits and debt, come first.

![What changed at Meta, with new wording highlighted](docs/mmi-changes.png)

**Warning signs.** Five serious events that US companies must disclose: past results withdrawn, a late report, a stock exchange problem, an auditor resigning, and an auditor's doubt that the company can stay in business. Each shows its date, the company's own words and a link to the filing. There is no score. You can get a message when one appears at a company you follow or own.

**Insider buying.** See when a company's own executives and directors bought its shares, how much they spent, and when, marked on the price chart. Sales that were not planned in advance are listed too, and you can look back three years. Share awards, gifts and tax sales are filtered out, and each trade links to its SEC filing. You can get a message when someone buys $100,000 or more at a company you follow or own, or when three insiders buy within 30 days.

**After earnings.** The past results, for many companies more than ten years of them: how the stock moved the next day and over the following month, and what the S&P 500 did over the same days. A chart sets the last eight profits per share against what analysts expected. It describes the past and predicts nothing. The date of the next results stands above it.

![What moves Apple's stock, and its profit next to analysts' forecasts](docs/mmi-against.png)

**Watchlist.** Opens with one short list of what is new since you last looked: reports, results, insider purchases, big moves, and any reason of yours that turned out wrong. Each stock has a small chart of its past month. Follow any US-listed stock, sort your stocks into groups such as Dividends or Tech, and choose what counts as a big move, from 2% to 10%. A bell marks each stock with a price alert. For each big move, the app shows what else happened that day: SEC filings, headlines, and how the typical stock in the same sector did. Alerts can arrive in the browser, by Telegram or by email.

**Coming up.** Under that list, the results due in the next 30 days from companies you follow or own. Each date is marked Confirmed or Expected, and anything less than certain is Expected. In Settings you can ask for one Telegram or email reminder on the last trading day before a company you own reports. A second switch adds your own reason for owning it. Both are off until you turn them on.

**Big investors.** On the Market page, what ten well-known investors held at the end of the last quarter: their ten largest holdings, how many more or fewer shares than the quarter before, what is no longer listed, and which of your own stocks they hold too. Each company page also lists its five biggest holders. These reports are up to 45 days late when they come out, so the date always shows.

![Berkshire Hathaway's largest holdings on September 30, 2026](docs/mmi-investors.png)

**Just listed.** Companies that joined the US stock market in the last three months, with the price their first shares sold for and the change since. Shell companies, funds and companies that were already traded are left out.

![Companies that joined the US market, with their first price and the change since](docs/mmi-listed.png)

**Fed decisions.** The first line of Coming up says when the US central bank next decides on interest rates, and whether it last raised, cut or kept them. Both come from the Fed's own website. You can ask for one reminder before each decision, which is also off at first. MMI never predicts what the Fed will do.

**Price alerts and notifications.** Pick a stock and a price, a percentage from today's price, or a percentage from what you paid, and MMI tells you once when it gets there. An alert from what you paid moves along when you buy more. You can change an alert, and set one again after it was reached. It looks at every minute of trading, so it also notices a price that was touched while your computer was off, once you start it again. The bell at the top right keeps one list of everything MMI told you, including what your practice rules want.

![Price alerts, and the list of notifications](docs/mmi-alerts.png)

**Your month in one message.** On the first day of each month, the bell says what your investments gained or lost, what the same money in an S&P 500 fund would have done, your dividends, and how each goal stands. It stays on your computer. A switch in Settings, off at first, sends it by Telegram or email too, and you can read last month's message there before you decide.

![The switches for the monthly message, and an example of one](docs/mmi-month.png)

**Portfolio.** See your true yearly return with dividends and fees, and what the same money would be worth in a fund that follows the S&P 500, the NASDAQ or the Dow. Keep each broker, retirement account or family member apart, or look at everything together. The page has eight parts: Overview, Goals, Your year, Risk, Dividends, Buying, Selling and Trades.

![An example portfolio compared with the same money in an S&P 500 fund](docs/mmi-portfolio.png)

**Today.** What each thing you own gained or lost on the last trading day, in dollars, next to the S&P 500. **Hide amounts** turns your dollars and share counts into dots before you show someone your screen.

**Goals.** Type what you are saving for, by when, and what you add each month. MMI starts that plan in every month since July 1926 and lives through the market and the rising prices that followed. It shows a poor, a middle and a good result, and the worst one. Divide the money between stocks, bonds and cash as you really do. Fund fees and tax count if you type them in. If the plan falls short, it shows what adding more, waiting longer or aiming for less would have changed. One line on the Overview then says whether you are ahead, on track or behind. It describes the past and promises nothing.

![An example goal, with how the same plan would have ended from poor, middle and good starts](docs/mmi-goals.png)

**Will your money last?** The other side of a goal: type what you want to live on each month and for how many years, with your part in stocks and bonds, and with fund fees and tax if you like. MMI takes that through the same century of real markets and prices, and shows how often the money lasted, when it ran out from the hardest start, and which amount lasted from 90% of the starts, or from all of them.

![How long example savings would have lasted from poor, middle and good starts](docs/mmi-lasting.png)

**After inflation.** One switch on Portfolio and Your year takes rising prices off your gains, so you see how much more you can really buy.

**Everything together.** Stocks, funds, Bitcoin, Ether and gold are valued every day. Cash, bonds, a home and anything else count at your own figure, marked with its date. MMI shows how it is all divided, and warns you when one thing is a large part of your money.

![An example of everything someone owns, divided into kinds, with a warning](docs/mmi-everything.png)

**Import from your broker.** Drop in an Excel file, old or new, or a CSV file, or type your trades in. The file is read on your computer. You tick what to add, and MMI points out trades you may already have, wrong dates and odd prices.

![A file being checked before anything is saved](docs/mmi-import.png)

**Sell or remove a stock.** A link beside each stock writes down a sale, with your shares and the latest price filled in, or removes a stock you added by mistake. MMI never sells anything at your broker.

![Writing down a sale, or removing a stock](docs/mmi-selling.png)

**Did selling help?** For everything you sold, MMI shows the money you got, what the shares would be worth now, and what the same money would be in an S&P 500 fund. Dividends, splits and spin-offs since the sale are counted. One sale says little, but several years of them show whether you tend to sell too early.

![Example sales, with what the shares did afterwards](docs/mmi-sold.png)

**Spin-offs.** When a company splits off a part of itself, its share price drops and you receive shares of the new company. If those are missing, it looks as if you lost money. MMI notices, says how many shares you should have received, and adds them when you agree.

![MMI asks about the GE Vernova shares that GE's owners received](docs/mmi-spinoff.png)

**Regular purchases.** If you put the same amount into something every week or month, type it once: the ticker, the amount and the first day. MMI fills in each purchase at that day's real closing price and leaves out the ones you already have. If you still buy it, MMI asks you when the next one is due, and never adds one by itself.

![Three years of monthly purchases, filled in from one line](docs/mmi-regular.png)

**Reinvested dividends.** Many brokers buy more shares with each dividend. Choose the stock and the day you turned that on, and MMI works out what every payment bought, including the dividends of those new shares. It asks you after each new one.

![Reinvested dividends of an example stock, worked out before anything is saved](docs/mmi-reinvested.png)

**Does this match your broker?** Type how many shares your broker shows. MMI says what matches, what differs and the likely reason: a trade typed with the number of shares after a split, one saved twice, reinvested dividends, a spin-off, or shares in another account. One press puts many of these right. If nothing fits, it says how many shares are missing.

![Shares compared with a broker's, with the likely reason beside each difference](docs/mmi-match.png)

**Backups.** Your trades stay in a file on your computer. MMI copies it every day it runs, and before anything is imported or deleted, so a mistake can be undone.

**What if it falls?** Takes the shares you own today through 2000, 2008, 2020 and 2022, and shows what you would have lost and how long it took to recover.

![An example portfolio in the crash of 2000](docs/mmi-falls.png)

**What your funds cost.** The yearly fee of each fund you own in dollars, and how much less you may have after 10 or 20 years because of it. It also names funds you own that hold mostly the same companies.

![The fees of three example funds, and which of them are almost the same](docs/mmi-costs.png)

**Where should new money go?** Choose how you want your money divided, such as 60% funds and 30% stocks, and type an amount. MMI shows how to split it to come closer to that mix without selling anything. The mix is your own choice, and MMI never suggests one.

![New money divided to come closer to a chosen mix](docs/mmi-buying.png)

**Your year.** One page for each calendar year: what you gained, which holdings it came from, your dividends, and your sales split by how long you held the shares. Beside it stands what the same money would have gained in an S&P 500 fund. It prints on paper or as a PDF.

![An example year on one page](docs/mmi-year.png)

**Dividend calendar.** What your shares should pay you over the next year, month by month, with announced payments told apart from expected ones.

**Sell check.** Before you sell: your gain, which shares are held for over a year, the dates coming up, and the reason you wrote when you bought. It never says whether to sell.

If you own funds, **What you really own** opens them up. Owning Apple and an S&P 500 fund means owning Apple twice, so it shows how much of your money is in each company, directly and through funds.

![An example portfolio with its funds opened up](docs/mmi-inside.png)

**Practice.** Start with pretend money and trade US stocks and funds at real prices. Choose dollars or shares, the market price or your own limit. Add a stop loss and a target, and MMI sells when the price gets to one of them and cancels the other. Orders placed at night get the next opening price. Cash earns what US Treasury bills pay. You see what the same money would be worth in an S&P 500 fund. Nothing reaches a broker.

![A practice account next to the same money in an S&P 500 fund, with a purchase, its stop loss and its target ready to place](docs/mmi-practice.png)

**Test an idea.** On the same page, see how a simple rule would have done over the past years: buying for the same amount every month, or waiting for a fall of a size you choose. Three rules that trade in and out are tested against holding the stock, after fees. The answer comes first, as one sentence, and the tables are under Details, with every single year. One stock can be luck, so a button tries the same rule on 30 companies from every sector, or on what you own or watch. Money outside the market earns what US Treasury bills paid.

**Test a mix.** See what a whole mix would have become, such as 60% stocks and 40% bonds, or what you own today. MMI shows it put back to its parts every January, left alone, and next to an S&P 500 fund, with the worst fall of each and every single year.

![A mix of stocks and bonds next to an S&P 500 fund](docs/mmi-mix.png)

**Replay the past.** You get a real stock with its name and dates hidden, two years of its prices, and what its reports said by then. Decide week by week whether to be in it. After a year, MMI shows which company it was, and how you did next to holding it and to an S&P 500 fund.

![A round of Replay the past, with the price until this week and what was known by then](docs/mmi-replay.png)

**Practise a rule.** Follow up to three rules from today, each with pretend money of its own. A rule says when to buy or sell and why, and nothing is ordered until you agree. One chart shows your own trades, the rule and an S&P 500 fund, as what each $100 became. After three months it also tells you whether the rule goes as its past test would suggest.

![Your own practice trades, a rule and an S&P 500 fund on one chart](docs/mmi-rules.png)

**Your reasons.** Write down why you own a stock and what would prove you wrong, such as "debt grows more than 50% in a year". The app checks that against every new report, and can message you when it becomes true.

**Guide.** What every part of the app does, why it matters and how to read it, starting with what a share is. It has contents, a search and an index, prints as a PDF, and is one click away from every **?**. A test fails if a feature is missing from it.

![The guide](docs/mmi-guide.png)

**MMI in the terminal.** For people who like to type: `mmi today`, `mmi portfolio`, `mmi stock AAPL`, `mmi compare KO PEP`, `mmi goals` and more give a short answer in a terminal window. It only reads. Add `--hide` to show your own amounts as dots, or `--json` to use the data in a script. When something does not work, `mmi doctor` checks the program, your data, your backups and the data sources, and says what to do. One press under Settings, then Terminal, sets it up, and another takes it away.

![Apple in the terminal, with a chart, and what an example portfolio holds of it](docs/mmi-terminal.png)

**Make it your own.** Fold the sidebar down to icons, or move it to the right. In Settings, pick a theme or any colour on the wheel, and set the background, spacing, text size, corners, animation and contrast. MMI works out readable shades for light and dark, whatever colour you choose. Prices keep their own colours, and two of the three pairs suit red-green colour blindness.

A clock at the top right shows your own time. Settings can add up to three more places, or replace it with one: someone in California can keep New York time in view. It never changes the times shown with stocks, which are always New York's.

![Settings, with a colour wheel and ready-made themes](docs/mmi-settings.png)

Press ⌘K, or Ctrl K, to find any company, page or setting. The same box does things: "watch KO", "compare KO PEP", "dark mode" or "backup". Press **?** for the keyboard shortcuts.

![Watchlist, with groups, price alerts and the next Fed decision](docs/mmi-watchlist.png)

![Nvidia's financials, each number linked to its SEC filing](docs/mmi-financials.png)

## Run it from the code

You need [uv](https://docs.astral.sh/uv/) and [Bun](https://bun.sh).

```sh
./start.sh              # builds the pages and serves http://127.0.0.1:8000
```

Add your SEC contact in Settings, or copy `.env.example` to `.env` and put it there. Without one, the app uses Yahoo Finance's shorter history and says so. A copy made with git keeps its trades and notes in its own `data` folder. A downloaded one keeps them in `~/Library/Application Support/MMI` on a Mac and `%LOCALAPPDATA%\MMI` on Windows.

The terminal command works from the code as well, without setting it up: `cd backend && uv run python mmi.py today`.

### Updates

Once a day, MMI asks GitHub for the number of the newest version, and a note at the top says when there is one. Nothing about you is sent, and nothing is installed by itself. You can turn it off in Settings, under Updates.

From version 2.0 on, press **Update** and MMI does the rest. It backs up your data, checks the download, tries the new version on a copy of your data, and only then switches. If the new version does not start, MMI goes back to the one you had. The icon always opens the version in use. With version 1.9 or older, download the new MMI.zip by hand once more. A copy made with git is updated with `git pull`.

### The icon

The first start makes it. Settings, under Starting and stopping, has a switch that starts MMI when you sign in to your computer. It is off at first. For a copy made with git, press **Add** there to get the icon. If such a copy is on your Desktop, a Mac asks once whether MMI may open that folder: choose Allow.

On a Mac, MMI puts itself in `~/Library/Application Support/MMI/program`, so you never have to keep a downloaded folder. On Windows, the icon leads to the folder you unzipped, so keep that one.

### Removing MMI

On a Mac, press **Remove MMI** in Settings, under Starting and stopping. On Windows, remove the icon there, stop MMI and delete its folder. Your trades, notes and backups stay in both cases, and MMI finds them if you install it again.

MMI runs without a window, and writes what goes wrong into `mmi.log`, beside your trades. Your keys and your email address are left out of it. To see it work in a window instead, type `uv run python launch.py --window` in the `backend` folder.

### Alerts when the browser is closed

Copy `.env.example` to `.env`, in the app's folder or in the folder with your trades, and add the Telegram or email settings. While MMI is running, with or without its page, it checks prices you set every 3 minutes and everything else every 15. The simplest way to keep it running is the switch above. To get alerts without MMI running:

```sh
cd backend
uv run python send_alerts.py --test       # send yourself a test message
uv run python send_alerts.py --install    # check in the background on a Mac, while it is awake
uv run python send_alerts.py --uninstall  # stop
```

### When a source fails

The app keeps the last good copy of prices and profiles, shows when each price is from, and says so if it is out of date. With a free [Alpha Vantage](https://www.alphavantage.co/support/#api-key) key in `.env`, it also gets the latest daily price there when Yahoo has none. The **Data status** page, linked at the bottom of every page, shows when each source last worked.

```sh
cd backend
uv run pytest                   # tests, no network needed
uv run python check_feeds.py    # calls every data source once
```

### The website

The app's prices come from Yahoo, which may not be republished, so the [website](https://marthalamahithreddy.github.io/monarch-market-intelligence/) shows none. Its map, charts and tables are drawn from SEC filings saved in `frontend/site-data`, made by the same Python code as the app's. Nothing on it loads from another service, and it has no cookies and no visitor counting. Its Privacy and Terms pages are linked at the bottom of every page.

```sh
cd backend && uv run python make_site.py     # rebuild the data. Add --companies, --changes, --insiders or --signs for one part
cd frontend && bun run build:site            # writes the website to dist-site/
```

## How it works

```mermaid
flowchart LR
  subgraph Sources
    SEC[SEC EDGAR]
    Y[Yahoo Finance]
    W[Wikipedia: index members]
    FR[Federal Reserve: interest rates]
    F[FinanceDatabase and Nasdaq: company and fund names]
    BL[Bureau of Labor Statistics: inflation]
    KF[Kenneth French: returns since 1926]
    GH[GitHub: new versions]
  end
  subgraph Backend [FastAPI backend]
    FIN[financials.py]
    M[market.py + about.py]
    SC[screener.py + strength.py]
    ST[strategy.py + many.py + blend.py]
    WL[watchlist.py + events.py]
    CH[changes.py + reading.py]
    IN[insiders.py]
    SG[signs.py + filed.py]
    IV[investors.py]
    LI[listings.py]
    EA[earnings.py + upcoming.py + fed.py]
    TR[trend.py + together.py]
    NW[news.py]
    PF[portfolio.py + regular.py + match.py + spinoffs.py + journal.py]
    PR[practice.py + rules.py + replay.py]
    FU[funds.py + costs.py]
    NO[normal.py + dividends.py]
    OU[outlook.py + drivers.py + tryit.py]
    PL[falls.py + income.py + selling.py + afterwards.py + year.py + mix.py]
    GO[goals.py + lasting.py + past.py + inflation.py]
    UP[update.py]
    AL[alerts.py + pricealerts.py + notices.py + monthly.py]
    DB[(SQLite: screens, watchlist, trades, practice, notes)]
    P[(Parquet: price history)]
  end
  UI[React app]
  MSG[Telegram or email]
  SEC --> FIN & CH & WL & IN & SG & EA & SC
  Y --> M & FIN & EA
  FR --> EA & GO
  Y & BL & KF & PF --> GO
  GH --> UP
  SEC & Y --> IV & LI
  WL & PF & IN & SG --> NW
  M & FIN --> PF & NO & OU
  M & PF --> PL
  SEC --> FU
  M & PF --> PR
  PF & PR --> FU
  M --> TR
  W & F --> M
  M --> SC & ST & FIN & WL
  M <--> P
  SC & WL & PF & PR <--> DB
  FIN & SC & ST & WL & CH & PF & IN & IV & LI & SG & EA & NW & TR & PR & FU & NO & OU & PL & GO & UP --> UI
  WL & PF & IN & SG & EA & M & PR & PL & GO --> AL --> MSG
  AL --> UI
  WL & PF & PR & GO & M & TR --> CL[mmi.py: the terminal]
```

### Twenty years of financials that line up

Raw SEC data does not form a clean table. `financials.py` handles these problems:

- **Changing labels.** Companies switch the tag they use for the same line, so each line has an ordered list of tags.
- **Restatements.** A year is reported again in later filings. The app shows the newest figure and links to the filing it came from. It also keeps the date the year was first published, so past valuations use only reports that were out at the time.
- **Stock splits.** Old filings show share counts from before later splits. Only splits after each filing are applied. Yahoo also lists spin-offs as splits, and those are left out, because nobody's number of shares changes.
- **New numbers.** Disney, Alphabet, BlackRock and nine others got a new SEC number when a new parent company took over. Their earlier years are read from the old number, and joined only if both give about the same profit for a year that they share.
- **Partial figures.** Some companies tag only part of their sales, costs or debt. A worked-out gross profit is shown only if a second source agrees, and part of a debt is never shown as the whole.
- **Another meaning.** Disney files the sum of its divisions as operating income. The app takes all costs off its sales instead, which adds up to the profit it reports.
- **Wrong units.** A few filings give share counts in thousands or millions. These are repaired using net income and earnings per share.

I compared the results with Yahoo Finance for 50 large companies over the four years both cover. Net income matched within 2% in 187 of 190 company-years, operating cash flow in 189, and total assets, shareholder equity and share counts in every year both sources had.

For the years before those, I compared 40 large companies with the text of the report that each number links to, for one year from 2010 to 2012. Of 235 figures, 232 were in the report. Two more are the total less what belongs to outside owners, and one, Johnson & Johnson's equity for 2009, was 1% too low. I also read all companies in the S&P 500, which showed where a company's own figures did not fit together. More than 400 of them have 17 years or more.

### Finding what is new in a 100-page report

`changes.py` splits each section into sentences, repairs the ones cut by page breaks, and matches every sentence to its closest one in the older report by the words they share.

- A changed year or amount alone does not count as new wording.
- A quarterly report is compared with the last quarter and the last annual report, because many list only updates.
- If a section is missing, only points elsewhere, or is a very different length from last year's, the page says so and does not guess.
- Many legal sections only point to a note in the accounts. The page then compares that note, matched by its title as well as its number.
- Tables are left out, because their figures are compared separately.

An opened report can need 300 MB, and Python keeps most of that. So `reading.py` opens each one in a short helper program that sends back the text and ends. For JPMorgan Chase, this cut the most memory used from 1.3 GB to 640 MB, and the time from 104 seconds to 44.

I checked it on ten large companies with a second, slower method. Of 353 risk-factor sentences marked as new, that method found an old sentence resembling 8 of them.

### Quarters, worked out from what companies file

A quarterly report gives cash flow only from the start of the year, so `financials.py` subtracts the previous report's figure. If a company uses a narrower label for capital spending in its quarterly reports than in its annual one, as Delta does, the line stays blank. For 39 large companies I compared each latest quarter, and the same quarter a year before, with Yahoo Finance. Net income, operating cash flow and share counts matched within 2% wherever both had a figure.

### Returns that count everything

`portfolio.py` restates old trades in today's shares, so a purchase before a split still adds up. Yahoo also records spin-offs as splits with odd ratios, such as GE's 1281:1000, which would invent shares nobody owns. The app tells the two apart, also when both happen on one day, as at Honeywell in 2026. The comparison puts each payment into the index fund on the same day, with dividends reinvested, and takes money out when you did.

### Purchases filled in from one line

`regular.py` puts each purchase on its planned day, or on the next trading day if the market was closed. It uses the closing price as it was that day, before later splits: Nvidia on May 15, 2024 counts at $946.30, not at today's tenth of it. A saved purchase answers for a planned one if it is in the same account, within 4 days, and within 5% of the amount. That way a broker's file and a typed plan are not counted twice.

### Dividends that buy more shares

Yahoo gives the day a price drops for a dividend, but the day it is paid only for the latest one. `regular.py` uses that gap for all of a stock's dividends. I compared it with the real payment days of nine stocks and funds over ten years: the shares bought came out within 2% for all nine, and within 0.5% for seven.

`match.py` tests each reason for a difference on its own, and says that one fits only if it explains the whole of it: to the last digit the broker shows, or within 5% for reinvested dividends. If those fit, MMI adjusts their prices so that the shares add up to the broker's number. The dividends themselves stay as they were paid.

### Shares you received in a spin-off

`spun.py` lists 64 large US spin-offs with the shares received for each one held. An entry is only added if the prices of that day or a filing prove its ratio. `spinoffs.py` saves the new shares as bought for what the old company lost in value that day, so the two together show neither a gain nor a loss from it. The day of purchase and a part of the cost go along for the sell check. For a spin-off that is not in the list, you type the ticker and the shares from your broker's statement.

### Goals without a promised return

`goals.py` does not assume a return such as 8% a year. It takes the plan through each stretch of real months, with the returns of US stocks and Treasury bills from Kenneth French's data library and the consumer price index of the time. Results are in today's money.

- Fund fees come off every month, and tax only off the gain at the end, counted in plain dollars as a tax office does. Both are zero until you type them in.
- Ahead means that at least 80% of the past starts got there from here. On track means at least 50%.
- Nobody gives away a century of bond returns, so `past.py` works them out from the Federal Reserve's interest rates: buy a ten-year government bond, sell it a month later at the new rate. Since 1987 that made 5.0% a year, and Vanguard's total bond fund 4.9% after its fee. With 60% in stocks and 40% in bonds for 20 years, the middle result is 3% above the one with the real fund. With cash in place of bonds, it was 19% below.
- I tested it at past dates, using only what was known then. Three to five years ahead, results fell below the poor line about as often as they should, 1 time in 10. Ten years ahead, all in stocks, they did so 1 time in 5. That is why the page always shows the worst start and never speaks of a chance.

### Money that has to last

`lasting.py` takes the same amount out at the start of every month, raised with the prices of the time, and lives through each stretch of the past. A plain month-by-month walk gives the same results. With everything in stocks, 4% a year lasted 30 years from 96% of the starts, close to what published studies of the same period found.

The amount it names lasted from 90% of the starts, not 80% as for a goal, because running out is worse than being late. I tested it at past dates with only what was known then, for 10, 20 and 30 years: it ran out later in 2% to 16% of the cases, and in up to 18% with bonds.

### An outlook that admits what it does not know

`outlook.py` adds up three things over five years: growth in profit, a move halfway back to the share's usual price to earnings, and dividends.

- Forecast growth is pulled towards 6% a year, because fast growth seldom lasts, and unusual years are averaged out.
- Bullish means 10% a year or more, about what the S&P 500 has returned. Bearish means less than a ten-year government bond pays.
- Confidence is low when a small change in either number would change the answer, when profits jump about, or when the result looks too good.
- The price trend is shown but does not count. Over 15 years and 500 of today's S&P 500 companies, rising shares beat the index a year later 50% of the time, and falling ones 51%.
- Funds, companies without a steady profit, and property companies get no outlook, with the reason.

### Links that are not coincidence

`drivers.py` compares weekly moves with oil, the ten-year interest rate and the dollar, after removing the market's own move. A link must be strong over all the years since 2007, when the oil price starts, hold in each half of them, and show in most of the weeks when oil, rates or the dollar moved a lot. With made-up stocks that follow nothing, it found 2 links in 4,500 chances.

### Practice orders that behave like real ones

`practice.py` fills an order with the first real price after it was placed, never with one from before.

- While the market is open that is the latest price, if it is under five minutes old. While it is closed, it is the next opening price, whatever the screen showed the evening before.
- A limit order fills only when the price goes past the limit. Touching it is not enough, because others may have been ahead in the queue. It lapses after 90 days.
- A stop loss sells at the next price once it was touched, so after a bad night that is the opening price, however low. If one step in the prices touches the stop loss and the target, the stop loss counts. For days up to 58 days back, 5-minute prices usually show which came first.
- What a purchase sets up starts to wait one second after it is filled. A price from before the purchase can never set it off.
- A split while an order waits changes its shares and prices. The lower prices that Yahoo shows from before a spin-off are put right first.
- Interest is counted on the cash at the end of each day, at the rate of US Treasury bills, and paid on the first of the month. What was paid never changes afterwards.
- A purchase costs slightly more than the last price and a sale brings slightly less: 0.01% for the largest companies and for funds, up to 0.2% for small companies. These are estimates, because Yahoo's bid and ask prices are not usable.
- Money for waiting orders is set aside. A purchase that the cash no longer covers at the opening is refused.
- Orders are worked out from the prices of the time whenever the page opens, so the app need not be running.

### Looking inside a fund

`funds.py` reads the full list of holdings that each fund files with the SEC. A list can be months old, so each weight is moved by what the share price has done since. Companies are matched by security code, not by name, and a fund inside a fund is opened too.

### What a fee and an overlap really mean

`costs.py` compares two versions of the same money: one that grows by 6% a year, and one that does so after the fee is taken each year. The gap is what the fee costs, including the growth it would have earned. Two funds overlap by the smaller of their two weights in each company, added up, and only funds whose full list is known are compared.

### A year that adds up

`year.py` starts each year at the last close of the year before, so the gains of all years add up to the total on the portfolio page. A test checks this with random trades. A sale uses up the oldest shares first, in each account by itself, and sales in retirement accounts are counted apart.

### Opening quickly

While the US market is closed, prices cannot change, so MMI shows the ones it saved after the close. Yahoo keeps correcting its averages overnight, so a copy over an hour old is renewed in the background. When the market is open, prices are always asked for again.

### An icon without an installer

On a Mac, `Start MMI.command` copies MMI to its own place, and the line for Terminal only downloads MMI and starts that file. A newer version takes the place of the older one, which comes back if the newer one does not start. `icon.py` makes the icon on your own computer from a few small files, so nothing needs an installer, a password or a paid certificate. `background.py` starts MMI apart from the window or icon that asked for it. A second click opens the MMI that runs and never starts another one. If you start a newer download, it stops the older MMI first and takes over its icon. MMI only replaces or deletes an icon that it made itself. `.github/try-update.py` rehearses all of this.

### Updates that can be undone

`update.py` puts each version in a folder of its own and never changes the running one. The download must match the fingerprint GitHub gives for it, and the new version must start and read a copy of your data before `launch.py` switches to it. If it then fails to start, going back means changing one small file. A test script, `.github/try-update.py`, rehearses this with good, damaged and broken versions. It also fills older releases with data in every table, updates them to the newest code while the internet does not answer, and checks that nothing is lost.

### Purchases that really were purchases

Most insider filings are share awards, tax withholding or gifts. `insiders.py` lists only trades filed as purchases of ordinary shares by executives and directors, and apart from them the sales without a plan. I checked it against the SEC's own bulk data for January to March 2026: it found the purchases at all 89 S&P 500 companies that had one. The figures differed only where a trade was older than the 12 months shown, or was in preferred shares.

- A correction replaces the trade it corrects, so one purchase is never counted twice. The same goes for a trade that a director and their fund both report.
- Each price is checked against the market's that day. Purchases with a missing or impossible price are left out, and the page says how many.
- Sales are one line, not a list, because people sell for many ordinary reasons.

### When results really came out

Companies also use the SEC's "results" filing for other figures: Tesla files its deliveries that way, weeks before its earnings. `earnings.py` keeps only filings beside a known earnings date and takes the exact time from the filing. News after 4 PM counts towards the next day's close.

### When a date counts as confirmed

Yahoo says whether a results date is an estimate, but that mark is sometimes wrong. In December 2026 it called a FedEx date final that was missing from Yahoo's own calendar, and another that fell on a Saturday. `upcoming.py` calls a date confirmed only if Yahoo does not mark it as an estimate, gives one day and not a range, lists the same day in its calendar, and the New York market is open that day. If any check fails, the date is Expected and no hour is shown. Dates are checked again every six hours. If Yahoo fails, the last date stays, with the time it was checked.

A reminder goes out once for each date. If the date then moves, one correction follows. A date more than 45 days away from the old one is treated as the next quarter's.

### The month in one message

`monthly.py` adds up the month with the same code as Your year, so twelve months make the year. The message comes from 8 AM New York time on the first of the next month, or when MMI next runs, up to the 10th. It waits until the last prices of the month have arrived, and it is not made if a price is missing. Once made, it stays as it was, even if you add an older trade later. The first one is about the first month that ends after MMI has seen your trades, because a month before that could be half typed in.

### What big investors hold

`investors.py` reads form 13F, which large US investors file with the SEC within 45 days of each quarter's end. It adds up the lines a report repeats for each manager, leaves out options and bonds, and applies corrections: one kind replaces a report and the other adds to it. If a share's price jumped or fell so much that a split could explain it, the split is looked up first, so that a 2-for-1 split is not shown as twice the shares. If it cannot be looked up, the change is given as not known.

The ten were picked because people know them and their reports were up to date. Three others I tried, Scion, Pershing Square and Greenlight, had no recent report under the numbers I used. The biggest holders of a company come from Yahoo Finance.

### Which companies are new

`listings.py` looks for two filings from the same company: a final prospectus and a registration with an exchange. A company that published an annual or quarterly report before them was already traded, so it is left out. Shell companies carry an SEC industry code of their own. The first price is only shown when the prospectus states it and its price table agrees. Later splits are taken into account. A company that joins in another way, such as a spin-off, is not found.

### What the Fed decided

The Fed's calendar calls each date tentative until the meeting before it, so `fed.py` marks a date Confirmed only once that meeting's statement is out. It reads a decision only when the statement says it in the usual words. If it cannot, it says so and links the statement, and never shows an older decision as the latest. All 48 regular decisions from January 2021 to December 2026 were read this way.

### One place for every colour

`theme/engine.ts` turns a person's choices into CSS variables, and nothing else in the app sets a colour. It moves a colour lighter or darker until it reaches a contrast of 4.5 for text and 3 for buttons, the usual accessibility limits. I checked this with 300 random accents, plus black, white and pure colours, in every combination of background, sidebar, contrast and mode.

### One measure for every space

The top of `styles.css` holds one small scale: eight spaces, four corners, three lines, eight sizes of text, three weights, and two heights for everything you can press or type in. The closer two things stand, the more they belong together. A line stands between two things and never after the last, and an outline means that something can be pressed or typed in. A test reads the styles and fails if a new page brings a distance or a text size of its own, or if two parts of the app share a name and could change each other.

### A terminal command that cannot do harm

`mmi.py` asks the app that is already running, over the same addresses as its pages, and its answers have no way to send anything but a question. A test runs each of them against a stand-in for the app and fails if one does more than read. `mmi start` and `mmi stop` start and stop MMI, and touch nothing you saved. It uses only Python's own library, so an answer takes about a tenth of a second once the app has the data. Company names and news come from elsewhere, so characters that could steer a terminal are taken out. After an update, the same command runs the new version, and files that happen to lie in the folder where you type it are never loaded. `mmi doctor` opens your data for reading only, and never opens the file with your keys.

### What else happened that day

A filing or headline is matched to a move by the exact time it was published. News after 4 PM in New York belongs to the next trading day. The page lists these as facts from the same day and does not say that one caused the other.

### A strategy test that is hard to fool

![Testing a rule on the past](docs/mmi-tester.png)

- Signals use prices up to a day's close, and are filled at the next day's open.
- Settings are chosen on three past years, then traded for the next six months. Only those unseen months count.
- Every buy and sell pays a fee, and so does buy and hold.
- A stop loss and a profit target count from the day of the purchase. If one day touches both, the stop loss counts, because daily prices do not show which came first.
- Money outside the market earns the Treasury bill rate of its month, from Kenneth French's data. A rule is judged only by what it made beyond that, so doing nothing never looks like skill.
- One good result can be luck, so the same rule can be tried on 30 S&P 500 companies. They are spread evenly over the sectors, without a look at how they did. In December 2026, trend following beat holding in 1 of the 30, and in none of 30 others picked to check the choice.

That is for the rules that trade in and out. The two that save every month have no settings to choose: both get the same money on the same days, a fall is measured to the day before, and what the other sizes of fall would have done is marked as hindsight.

The tests check this. They change future prices and confirm past results stay the same, they compare the tester with a separate simulator across every combination of settings, and they confirm that no strategy finds an edge in random prices.

`replay.py` hides a stock's name, dates and later prices until a round is over. A test plays a round and checks everything the page receives for them. Another changes later prices and confirms that what was already played stays the same. Six random rounds match a separate walk through the calendar.

`blend.py` tests a mix. I compared it with a real one: 60% of Vanguard's total stock fund and 40% of its total bond fund, put back in line every January, against Vanguard's own 60/40 fund. Over the 32 full years from 1994 to 2025, the two were usually within half a point of each other in a year, and never more than two apart.

## Limits

Only what no setting or feature gets around. Notes about one feature are in the Guide, beside it.

- **It is not advice,** and MMI cannot place real trades.
- **Prices come from Yahoo Finance.** They can be delayed or wrong, and are for personal use. That is why the app runs on your computer, and the website shows no prices.
- **Estimates rest on the past,** mostly of the US market, which did better than most countries. The future can be worse than the worst start shown.
- **Filings are read by rules.** A warning sign can be missed or misjudged, so finding none does not make a stock safe.
- **It covers what is listed in the US, in dollars,** and mutual funds, Bitcoin, Ether and gold. Options, short sales and tax forms are left out.
- **Not tested yet:** the Update button on an ordinary Windows computer, and the file reader with real exports from Schwab, Fidelity or Robinhood. Your data is backed up before every update and import.

## Built with

[edgartools](https://github.com/dgunning/edgartools), [yfinance](https://github.com/ranaroussi/yfinance), [FinanceDatabase](https://github.com/JerBouma/FinanceDatabase), [Lightweight Charts](https://github.com/tradingview/lightweight-charts) by TradingView, D3, FastAPI and React.

## Licence

MMI's own code is under the [MIT licence](LICENSE): use it, change it and share it, as long as the copyright notice stays. The projects it is built with keep their own licences.

The licence covers the code, not the data. Prices from Yahoo Finance are for personal use.
