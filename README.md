# Monarch Market Intelligence (MMI)

[![Tests](https://github.com/Marthalamahithreddy/monarch-market-intelligence/actions/workflows/tests.yml/badge.svg)](https://github.com/Marthalamahithreddy/monarch-market-intelligence/actions/workflows/tests.yml)

A stock research app for everyday investors, with live US prices. It runs on your own computer, is free, and explains itself as you go: every section has a small **?**, and a searchable guide covers the rest.

See what moves a stock, what it could return and why that may be wrong, what a company changed in its latest SEC reports, and what your own shares would have lost in the last three big falls.

## Get the live app

1. Download [**MMI.zip**](https://github.com/Marthalamahithreddy/monarch-market-intelligence/releases/latest/download/MMI.zip) for a Mac with an Apple chip (M1 or newer) or for Windows, and unzip it.
2. Double-click **Start MMI**. The first time, it downloads about 130 MB and takes a few minutes. Then it opens in your browser.
3. Add your name and email when the app asks. The SEC wants a contact from every program that reads its filings, and it is the only one to receive them.

There is no account to create and no key to buy. Your trades and notes stay on your computer, outside the downloaded folder, so a newer copy finds them again.

**If your computer blocks it:** MMI is not signed with a paid Apple or Microsoft certificate. On a Mac, open System Settings, then Privacy & Security, scroll down and choose Open Anyway. On Windows, choose More info, then Run anyway.

### What is real

| | Where | How it is marked |
|---|---|---|
| **Real** | Prices, company accounts, filings and your own trades | No mark. Accounts link to their filing |
| **Your own figure** | Cash, bonds, a home and other things you type in | Its date, and "old" after three months |
| **Estimate** | Outlook, What if it falls, What you really own, what fund fees add up to, coming dividends and dates | A dashed mark: estimate or expected |
| **Pretend money** | The Practice page only, at real prices | "Pretend money" beside its title |

![Market map of the largest US-listed companies, coloured by today's change](docs/mmi-market.png)

## Why Monarch

A monarch butterfly is a good picture of how markets work, and of what this app tries to do.

- **Small changes matter.** The meteorologist Edward Lorenz asked whether a butterfly's wings in Brazil could set off a tornado in Texas. His point was that tiny changes can have large effects that nobody can predict. So MMI shows you the small changes: a reworded risk, a new debt, a director buying shares. Its one look ahead, the Outlook, is marked as an estimate and says how far off it could be.
- **The journey is longer than one life.** Monarchs migrate up to 3,000 miles, and it takes several generations to complete the round trip. Investing rewards the same patience, so MMI shows ten years of a company, not only today's price.
- **Companies change form.** A caterpillar becomes a butterfly out of sight. A company can change just as quietly, in the pages of its reports. The app compares each report with the last one, and checks your own reasons against it.

The market map borrows the monarch's wing: cells of colour that shrink to small spots towards the edge.

## What it does

**Market map and screener.** About 4,000 US-listed companies in one table, with the 500 largest matches on a map. Switch to the S&P 500 alone with one press. Orange fell and blue rose. Colour the map by today's change or by distance from the 50-day or 200-day average, choose a sector to see only that one, or filter by size, valuation, trend and momentum with ready-made steps or your own range. If nothing matches, the app names the filter to drop. Save a screen, and the app re-runs it every 15 minutes while it is open and shows which companies joined or left.

**Company pages.** A price chart from the last day to five years, coloured by whether the price is above or below where it started. The stock's return next to the S&P 500's. Up to ten years of statements from SEC filings, margins, free cash flow, share count, and how its valuation has changed. A short profile says what the company does, when it was founded, where it is based and how many people work there, with its products, divisions and customers sorted into lists. Compare up to five companies side by side.

![Apple's page, with its price to earnings shown as high next to its own past](docs/mmi-company.png)

**Outlook.** Bullish, about average or bearish, over the next five years. It is an estimate built on two numbers you can change: how fast profit grows, and what people will pay for it. Beside the answer stand its range, how sure it is, what speaks for and against it, and what could go wrong. Confidence is never better than medium.

![Microsoft's outlook, with the two numbers behind it](docs/mmi-outlook.png)

**What moves this stock.** Whether oil, interest rates or the dollar have really moved it over ten years, after taking out what the whole market did. If there is no steady link, it says so.

**Try it.** Three graphs to play with on each company page. Drag to any day in ten years to see what your money would have become, next to an S&P 500 fund, and how low it went on the way. Slide from 1 day to 5 years to see how often waiting paid off. Watch where each $1 of sales goes, penny by penny, through ten years of accounts.

![What $1,000 put into Apple five years ago would have become](docs/mmi-try.png)

![A hundred dots show how one-year waits with Apple turned out](docs/mmi-waiting.png)

**Is that normal?** Under the headline numbers, the company page says whether they are usual. The price to earnings is set against the company's own past five years and against similar companies, the day's move against how far the price usually goes, and the company's value against the rest of the S&P 500.

**Dividends.** What $1,000 of shares pays in a year, ten years of payments with one-off extras marked, how many years in a row it raised them, every cut, and how much of its spare cash they take up.

![Coca-Cola's dividends over ten years](docs/mmi-dividends.png)

**What changed.** Annual reports repeat most of their wording every year. Open it from your watchlist, your portfolio or a company's page. It compares the latest annual and quarterly reports with the ones before, and highlights only the sentences that are new, gone or reworded. It covers risk factors, legal proceedings and management's discussion, next to how the quarter's and the year's numbers moved. Passages about serious subjects, such as lawsuits and debt, come first.

![What changed at Meta, with new wording highlighted](docs/mmi-changes.png)

**Warning signs.** Five serious events that US companies must disclose: past results withdrawn, a late report, a stock exchange problem, an auditor resigning, and an auditor's doubt that the company can stay in business. Each shows its date, the company's own words and a link to the filing. There is no score. You can get a message when one appears at a company you follow or own.

**Insider buying.** See when a company's own executives and directors bought its shares, how much they spent, and when, marked on the price chart. Share awards, gifts and tax sales are filtered out, and each purchase links to its SEC filing. You can get a message when someone buys $100,000 or more at a company you follow or own, or when three insiders buy within 30 days.

**After earnings.** The last eight results, how the stock moved the next day and over the following month, and what the S&P 500 did over the same days. A chart sets the profit per share against what analysts expected. It describes the past and predicts nothing. The date of the next results stands above it.

![What moves Apple's stock, and its profit next to analysts' forecasts](docs/mmi-against.png)

**Watchlist.** Opens with one short list of what is new since you last looked: reports, results, insider purchases, big moves, and any reason of yours that turned out wrong. Each stock has a small chart of its past month. Follow any US-listed stock and choose what counts as a big move, from 2% to 10%. For each big move, the app shows what else happened that day: SEC filings, headlines, and how the typical stock in the same sector did. Alerts can arrive in the browser, by Telegram or by email.

**Coming up.** Under that list, the results due in the next 30 days from companies you follow or own. Each date is marked Confirmed or Expected, and anything less than certain is Expected. In Settings you can ask for one Telegram or email reminder on the last trading day before a company you own reports. A second switch adds your own reason for owning it. Both are off until you turn them on.

**Big investors.** On the Market page, what ten well-known investors held at the end of the last quarter: their ten largest holdings, how many more or fewer shares than the quarter before, what is no longer listed, and which of your own stocks they hold too. Each company page also lists its five biggest holders. These reports are up to 45 days late when they come out, so the date always shows.

![Berkshire Hathaway's largest holdings on September 30, 2026](docs/mmi-investors.png)

**Just listed.** Companies that joined the US stock market in the last three months, with the price their first shares sold for and the change since. Shell companies, funds and companies that were already traded are left out.

![Companies that joined the US market, with their first price and the change since](docs/mmi-listed.png)

**Fed decisions.** The first line of Coming up says when the US central bank next decides on interest rates, and whether it last raised, cut or kept them. Both come from the Fed's own website. You can ask for one reminder before each decision, which is also off at first. MMI never predicts what the Fed will do.

**Price alerts and notifications.** Pick a stock and a price, and MMI tells you once when it gets there. It checks every minute of trading, so a price touched while your computer was off is noticed when you start it again. The bell at the top right keeps one list of everything MMI told you, including what your practice rules want.

![Price alerts, and the list of notifications](docs/mmi-alerts.png)

**Portfolio.** See your true yearly return with dividends and fees, and what the same money would be worth in a fund that follows the S&P 500, the NASDAQ or the Dow. Keep each broker, retirement account or family member apart, or look at everything together.

![An example portfolio compared with the same money in an S&P 500 fund](docs/mmi-portfolio.png)

**Everything together.** Stocks, funds, Bitcoin, Ether and gold are valued every day. Cash, bonds, a home and anything else count at your own figure, marked with its date. MMI shows how it is all divided, and warns you when one thing is a large part of your money.

![An example of everything someone owns, divided into kinds, with a warning](docs/mmi-everything.png)

**Import from your broker.** Drop in an Excel or CSV file, or type your trades in. The file is read on your computer. You tick what to add, and MMI points out trades you may already have, wrong dates and odd prices.

![A file being checked before anything is saved](docs/mmi-import.png)

**Backups.** Your trades stay in a file on your computer. MMI copies it every day it runs, and before anything is imported or deleted, so a mistake can be undone.

**What if it falls?** Takes the shares you own today through 2008, 2020 and 2022, and shows what you would have lost and how long it took to recover.

![An example portfolio in the 2020 crash](docs/mmi-falls.png)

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

**Practice.** Start with pretend money and trade US stocks and funds at real prices. Choose dollars or shares, the market price or your own limit. Orders placed at night get the next opening price, and you see what the same money would be worth in an S&P 500 fund. Nothing reaches a broker.

![A practice account next to the same money in an S&P 500 fund, with an order ready to place](docs/mmi-practice.png)

**Test an idea.** On the same page, see how a simple rule would have done over the past years: buying for the same amount every month, or waiting for a fall of a size you choose. Three rules that trade in and out are tested against holding the stock, after fees. The answer comes first, as one sentence, and the tables are under Details.

**Practise a rule.** Follow up to three rules from today, each with pretend money of its own. A rule says when to buy or sell and why, and nothing is ordered until you agree. One chart shows your own trades, the rule and an S&P 500 fund, as what each $100 became. After three months it also tells you whether the rule goes as its past test would suggest.

![Your own practice trades, a rule and an S&P 500 fund on one chart](docs/mmi-rules.png)

**Your reasons.** Write down why you own a stock and what would prove you wrong, such as "debt grows more than 50% in a year". The app checks that against every new report, and can message you when it becomes true.

**Guide.** What every part of the app does, why it matters and how to read it, starting with what a share is. It has contents, a search and an index, prints as a PDF, and is one click away from every **?**. A test fails if a feature is missing from it.

![The guide](docs/mmi-guide.png)

**Make it your own.** Fold the sidebar down to icons, or move it to the right. In Settings, pick a theme or any colour on the wheel, and set the background, spacing, text size, corners, animation and contrast. MMI works out readable shades for light and dark, whatever colour you choose. Prices keep their own colours, and two of the three pairs suit red-green colour blindness.

A clock at the top right shows your own time. Settings can add up to three more places, or replace it with one: someone in California can keep New York time in view. It never changes the times shown with stocks, which are always New York's.

![Settings, with a colour wheel and ready-made themes](docs/mmi-settings.png)

Press ⌘K, or Ctrl K, to find any company or page. The app works on phones.

![Watchlist, with the latest big moves and the next Fed decision](docs/mmi-watchlist.png)

![Ten years of Nvidia financials, each number linked to its SEC filing](docs/mmi-financials.png)

## Run it from the code

You need [uv](https://docs.astral.sh/uv/) and [Bun](https://bun.sh).

```sh
./start.sh              # builds the pages and serves http://127.0.0.1:8000
```

Add your SEC contact in Settings, or copy `.env.example` to `.env` and put it there. Without one, the app uses Yahoo Finance's shorter history and says so. A copy made with git keeps its trades and notes in its own `data` folder. A downloaded one keeps them in `~/Library/Application Support/MMI` on a Mac and `%LOCALAPPDATA%\MMI` on Windows.

### Updates

Once a day, MMI asks GitHub for the number of the newest version, and a note at the top says when there is one. Nothing about you is sent, and nothing is installed by itself. You can turn it off in Settings, under Updates.

### Alerts when the browser is closed

Copy `.env.example` to `.env`, in the app's folder or in the folder with your trades, and add the Telegram or email settings. While the app is running, it checks prices you set every 3 minutes and everything else every 15. To get alerts when it is not:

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

The app's prices come from Yahoo, which may not be republished, so the website shows none. Its map, charts and tables are drawn from SEC filings saved in `frontend/site-data`, made by the same Python code as the app's. Nothing on it loads from another service.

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
    FR[Federal Reserve: rate decisions]
    F[FinanceDatabase and Nasdaq: company and fund names]
  end
  subgraph Backend [FastAPI backend]
    FIN[financials.py]
    M[market.py + about.py]
    SC[screener.py]
    ST[strategy.py]
    WL[watchlist.py + events.py]
    CH[changes.py]
    IN[insiders.py]
    SG[signs.py + filed.py]
    IV[investors.py]
    LI[listings.py]
    EA[earnings.py + upcoming.py + fed.py]
    TR[trend.py]
    NW[news.py]
    PF[portfolio.py + journal.py]
    PR[practice.py]
    FU[funds.py + costs.py]
    NO[normal.py + dividends.py]
    OU[outlook.py + drivers.py]
    PL[falls.py + income.py + selling.py + year.py + mix.py]
    AL[alerts.py + pricealerts.py + notices.py]
    DB[(SQLite: screens, watchlist, trades, practice, notes)]
    P[(Parquet: price history)]
  end
  UI[React app]
  MSG[Telegram or email]
  SEC --> FIN & CH & WL & IN & SG & EA
  Y --> M & FIN & EA
  FR --> EA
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
  FIN & SC & ST & WL & CH & PF & IN & IV & LI & SG & EA & NW & TR & PR & FU & NO & OU & PL --> UI
  WL & PF & IN & SG & EA & M & PR --> AL --> MSG
  AL --> UI
```

### Ten years of financials that line up

Raw SEC data does not form a clean table. `financials.py` handles these problems:

- **Changing labels.** Companies switch the tag they use for the same line, so each line has an ordered list of tags.
- **Restatements.** A year is reported again in later filings. The app shows the newest figure and links to the filing it came from. It also keeps the date the year was first published, so past valuations use only reports that were out at the time.
- **Stock splits.** Old filings show share counts from before later splits. Only splits after each filing are applied. Yahoo also lists spin-offs as splits, and those are left out, because nobody's number of shares changes.
- **Partial figures.** Some companies tag only part of their costs or debt. A worked-out gross profit is shown only if a second source agrees, and part of a debt is never shown as the whole.
- **Wrong units.** A few filings give share counts in thousands or millions. These are repaired using net income and earnings per share.

I compared the results with Yahoo Finance for 50 large companies over the four years both cover. Net income matched within 2% in 187 of 190 company-years, operating cash flow in 189, and total assets, shareholder equity and share counts in every year both sources had.

### Finding what is new in a 100-page report

`changes.py` splits each section into sentences, repairs the ones cut by page breaks, and matches every sentence to its closest one in the older report by the words they share.

- A changed year or amount alone does not count as new wording.
- A quarterly report is compared with the last quarter and the last annual report, because many list only updates.
- If a section is missing, only points elsewhere, or is a very different length from last year's, the page says so and does not guess.
- Many legal sections only point to a note in the accounts. The page then compares that note, matched by its title as well as its number.
- Tables are left out, because their figures are compared separately.

I checked it on ten large companies with a second, slower method. Of 353 risk-factor sentences marked as new, that method found an old sentence resembling 8 of them.

### Quarters, worked out from what companies file

A quarterly report gives cash flow only from the start of the year, so `financials.py` subtracts the previous report's figure. If a company uses a narrower label for capital spending in its quarterly reports than in its annual one, as Delta does, the line stays blank. For 39 large companies I compared each latest quarter, and the same quarter a year before, with Yahoo Finance. Net income, operating cash flow and share counts matched within 2% wherever both had a figure.

### Returns that count everything

`portfolio.py` restates old trades in today's shares, so a purchase before a split still adds up. Yahoo also records spin-offs as splits with odd ratios, such as GE's 1281:1000, which would invent shares nobody owns. The app tells the two apart. The comparison puts each payment into the index fund on the same day, with dividends reinvested, and takes money out when you did.

### An outlook that admits what it does not know

`outlook.py` adds up three things over five years: growth in profit, a move halfway back to the share's usual price to earnings, and dividends.

- Forecast growth is pulled towards 6% a year, because fast growth seldom lasts, and unusual years are averaged out.
- Bullish means 10% a year or more, about what the S&P 500 has returned. Bearish means less than a ten-year government bond pays.
- Confidence is low when a small change in either number would change the answer, when profits jump about, or when the result looks too good.
- The price trend is shown but does not count. Over 15 years and 500 of today's S&P 500 companies, rising shares beat the index a year later 50% of the time, and falling ones 51%.
- Funds, companies without a steady profit, and property companies get no outlook, with the reason.

### Links that are not coincidence

`drivers.py` compares weekly moves with oil, the ten-year interest rate and the dollar, after removing the market's own move. A link must be strong over ten years, hold in each half of them, and show in most of the weeks when oil, rates or the dollar moved a lot. With made-up stocks that follow nothing, it found 5 links in 4,500 chances.

### Practice orders that behave like real ones

`practice.py` fills an order with the first real price after it was placed, never with one from before.

- While the market is open that is the latest price, if it is under five minutes old. While it is closed, it is the next opening price, whatever the screen showed the evening before.
- A limit order fills only when the price goes past the limit. Touching it is not enough, because others may have been ahead in the queue. It lapses after 90 days.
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

### Purchases that really were purchases

Most insider filings are share awards, tax withholding or gifts. `insiders.py` lists only trades filed as purchases of ordinary shares by executives and directors.

- A correction replaces the trade it corrects, so one purchase is never counted twice. The same goes for a trade that a director and their fund both report.
- Each price is checked against the market's that day. Purchases with a missing or impossible price are left out, and the page says how many.
- Sales are one line, not a list, because people sell for many ordinary reasons.

### When results really came out

Companies also use the SEC's "results" filing for other figures: Tesla files its deliveries that way, weeks before its earnings. `earnings.py` keeps only filings beside a known earnings date and takes the exact time from the filing. News after 4 PM counts towards the next day's close.

### When a date counts as confirmed

Yahoo says whether a results date is an estimate, but that mark is sometimes wrong. In December 2026 it called a FedEx date final that was missing from Yahoo's own calendar, and another that fell on a Saturday. `upcoming.py` calls a date confirmed only if Yahoo does not mark it as an estimate, gives one day and not a range, lists the same day in its calendar, and the New York market is open that day. If any check fails, the date is Expected and no hour is shown. Dates are checked again every six hours. If Yahoo fails, the last date stays, with the time it was checked.

A reminder goes out once for each date. If the date then moves, one correction follows. A date more than 45 days away from the old one is treated as the next quarter's.

### What big investors hold

`investors.py` reads form 13F, which large US investors file with the SEC within 45 days of each quarter's end. It adds up the lines a report repeats for each manager, leaves out options and bonds, and applies corrections: one kind replaces a report and the other adds to it. If a share's price jumped or fell so much that a split could explain it, the split is looked up first, so that a 2-for-1 split is not shown as twice the shares. If it cannot be looked up, the change is given as not known.

The ten were picked because people know them and their reports were up to date. Three others I tried, Scion, Pershing Square and Greenlight, had no recent report under the numbers I used. The biggest holders of a company come from Yahoo Finance.

### Which companies are new

`listings.py` looks for two filings from the same company: a final prospectus and a registration with an exchange. A company that published an annual or quarterly report before them was already traded, so it is left out. Shell companies carry an SEC industry code of their own. The first price is only shown when the prospectus states it and its price table agrees. Later splits are taken into account. A company that joins in another way, such as a spin-off, is not found.

### What the Fed decided

The Fed's calendar calls each date tentative until the meeting before it, so `fed.py` marks a date Confirmed only once that meeting's statement is out. It reads a decision only when the statement says it in the usual words. If it cannot, it says so and links the statement, and never shows an older decision as the latest. All 47 regular decisions from January 2021 to December 2026 were read this way.

### One place for every colour

`theme/engine.ts` turns a person's choices into CSS variables, and nothing else in the app sets a colour. It moves a colour lighter or darker until it reaches a contrast of 4.5 for text and 3 for buttons, the usual accessibility limits. I checked this with 300 random accents, plus black, white and pure colours, in every combination of background, sidebar, contrast and mode.

### What else happened that day

A filing or headline is matched to a move by the exact time it was published. News after 4 PM in New York belongs to the next trading day. The page lists these as facts from the same day and does not say that one caused the other.

### A strategy test that is hard to fool

![Testing a rule on the past](docs/mmi-tester.png)

- Signals use prices up to a day's close, and are filled at the next day's open.
- Settings are chosen on three past years, then traded for the next six months. Only those unseen months count.
- Every buy and sell pays a fee, and so does buy and hold.

That is for the rules that trade in and out. The two that save every month have no settings to choose: both get the same money on the same days, a fall is measured to the day before, and what the other sizes of fall would have done is marked as hindsight.

The tests check this. They change future prices and confirm past results stay the same, they compare the tester with a separate simulator across every combination of settings, and they confirm that no strategy finds an edge in random prices.

## Limits

- Prices can be delayed or wrong, and Yahoo's data is for personal use. That is why the app runs on your computer, and the website shows no prices.
- The outlook is an estimate from a few numbers. It knows nothing about a new product, a lawsuit or a war.
- What if it falls uses past falls. The next one will be different. A share that was not listed yet is assumed to follow the S&P 500.
- Price alerts need MMI or its background check to be running. A price reached while both are off is reported at the next start.
- Your year is worked out from the trades you entered. It is not a tax form: a broker can count a dividend in another year or use another cost for your shares.
- Fund fees come from Yahoo Finance. What they add up to assumes 6% growth a year, which no fund promises.
- Sell check uses general US tax rules. It is not tax advice.
- The screener covers companies listed in the US and worth over $50 million, without funds and preferred shares. About 70 newer ones have no sector yet and are under Other. The strategy tester runs on one stock at a time, so choosing a stock you already know did well flatters the result.
- A stop loss or target is checked from the day after a trade opens, because daily prices do not show what happened first within a day.
- Figures are as each company reported them, so they can differ from sites that adjust them. Operating income includes one-off charges, and debt leaves out most leases. Disney reports segment operating income under the usual label, so its figure is higher than elsewhere.
- New wording is not always new risk, because companies also rewrite for clarity. What comes first is decided by simple word lists, so it can misjudge a passage.
- Results dates come from Yahoo, not from the companies. Confirmed means that they passed the app's checks, so look at the company's own investor page before you rely on one. Reminders need the app or the background check to be running.
- Warning signs are found by rules that read the filings' text, so one can be missed or mislabelled. Finding none does not make a stock safe. Funds and foreign companies file other forms and are not covered.
- Insider purchases are not a signal to buy: shares often fall after them. The list covers 12 months, and leaves out large shareholders who are not executives or directors. Filings can arrive late.
- The portfolio covers US-listed stocks and funds, mutual funds, Bitcoin, Ether and gold, in dollars. Gold uses the price of its main US futures contract. It leaves out options, short sales, tax, and shares received in a spin-off unless you add them. A spin-off combined with a reverse split, as at DuPont in 2019, is not handled. The file reader handles the column names Schwab, Fidelity and Robinhood use, but I have only tested it with samples I made, not real exports. Old .xls files must be saved as .xlsx first.
- Practice trading leaves out tax, interest on cash, and the way large orders move a price. Doing well with pretend money does not mean the same with real money.
- What is inside a fund is an estimate between its lists. Gold and other funds without a list count as "Everything else".
- Dividend payments come from Yahoo. How much spare cash they take up covers up to three financial years, and is left out when the filings do not say.
- Banks and insurers do not report some lines, such as gross margin. Those stay blank.
- Past results do not predict future ones. This is not investment advice, and the app cannot place real trades.

## Built with

[edgartools](https://github.com/dgunning/edgartools), [yfinance](https://github.com/ranaroussi/yfinance), [FinanceDatabase](https://github.com/JerBouma/FinanceDatabase), [Lightweight Charts](https://github.com/tradingview/lightweight-charts) by TradingView, D3, FastAPI and React.

## Licence

MMI's own code is under the [MIT licence](LICENSE): use it, change it and share it, as long as the copyright notice stays. The projects it is built with keep their own licences.

The licence covers the code, not the data. Prices from Yahoo Finance are for personal use.
