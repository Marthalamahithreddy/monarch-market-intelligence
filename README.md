# Monarch Market Intelligence (MMI)

A stock research app for everyday investors, with live US prices. It runs on your own computer, is free, and explains itself as you go: every section has a small **?**, and a searchable guide covers the rest.

See when a company's debt is due and whether it has the cash, what it changed in its latest SEC reports, what moves its stock, what the stock could return and why that estimate may be wrong, what your own shares would have lost in the last four big falls, and whether you are on track for what you are saving for.

<a href="https://marthalamahithreddy.github.io/monarch-market-intelligence/mmi-film.mp4">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/mmi-film-still.webp">
    <source type="image/avif" srcset="docs/mmi-film.avif">
    <img src="docs/mmi-film-still.webp" alt="A two-minute film of MMI: the market map, everything on Apple's page, when Ford's debt is due, what new reports from Meta and Caterpillar changed, Compare, an example portfolio through 2008, a goal, practice with pretend money, a hidden stock to guess, and the other pages">
  </picture>
</a>

Press the film to see it [large and sharp](https://marthalamahithreddy.github.io/monarch-market-intelligence/mmi-film.mp4). About two minutes, no sound. The company figures and prices are real, as of the end of 2026. The portfolio, the goal and the practice account are invented.

**Look around first:** the [website](https://marthalamahithreddy.github.io/monarch-market-intelligence/) needs no download and works on phones. It shows 98 large companies from their SEC filings: their accounts, where their sales come from, when their debt is due, what changed in their reports, warning signs and Compare. Live prices, your portfolio and Practice are only in the app.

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

There is no account to create and no key to buy. Your trades and notes stay on your computer, apart from the program, so a newer copy finds them again.

### What is real

| | Where | How it is marked |
|---|---|---|
| **Real** | Prices, company accounts, filings and your own trades | No mark. Accounts link to their filing |
| **Your own figure** | Cash, bonds, a home and other things you type in | Its date, and "old" after three months |
| **Estimate** | Outlook, your goals, Will your money last, What if it falls, What you really own, what fund fees add up to, coming dividends and dates | A dashed mark: estimate or expected |
| **Pretend money** | The Practice page only, at real prices | "Pretend money" beside its title |

## What it does

**Look at the market.** About 4,000 US-listed companies in one table and on a map. Filter them by size, price, trend, sales growth, profit and debt, or start from a ready-made list.

![Market map of the largest US-listed companies, coloured by today's change](docs/mmi-market.png)

**Understand one company.** Up to 20 years of its accounts, each number linked to its SEC filing. How much it sells with each product and in each region, over three years, and what each part of the business earns. Whether today's price is high for it, how often waiting paid off, what insiders bought, and five serious warning signs. Put the sections of the page in your own order, and put away those you never read.

![Apple's page, with its price, its value and the debt due within a year side by side](docs/mmi-company.png)

**See when its debt is due.** Total debt says little about when it hurts. MMI puts what a company must pay back within a year next to its cash and its yearly free cash flow, and shows the rest year by year, beside what last year's report gave for the same years. It also looks back over up to ten annual reports, to show how often the cash was enough. The amount stands beside the price, and leads to the rest. MMI also compares the footnotes about debt with last year's: who it borrows from, what it promised its lenders, and whether a footnote suddenly got much longer. Not every company gives all of this in a form that MMI can read, and MMI does not guess.

![What Enbridge must pay back within a year, its debt by year beside the report before, its own words about what moved, and how often its cash was enough](docs/mmi-due.png)

**See what a report changed.** Annual reports repeat most of their wording every year. MMI compares the newest one with the one before and shows what is new as short lines, in the company's own words. Press one to read the whole passage. It covers risks, lawsuits, debt, accounting policies, the largest customers and management's discussion. **Copy what moved** puts the debt, the figures that moved and the claims that are gone on your clipboard, with links to the reports. Type a phrase, and MMI shows which of the last ten annual reports had it. And if you want, MMI tells you what moved when a company you follow files a new one, by rules you choose.

![What changed at Meta, one line for each new fact, with one passage open](docs/mmi-changes.png)

**Know how you are doing.** Type your trades in, or drop in your broker's file. See your true yearly return with dividends and fees, next to the same money in an S&P 500 fund. Goals, dividends, fund fees, spin-offs and a page for each year are there too.

![An example portfolio compared with the same money in an S&P 500 fund](docs/mmi-portfolio.png)

**Know what could go wrong.** Take the shares you own today through 2000, 2008, 2020 and 2022, and see what you would have lost and how long it took to recover. A company that was not listed yet follows its sector, and is marked as an estimate.

![An example portfolio in the crash of 2000](docs/mmi-falls.png)

**Practise without risk.** Trade at real prices with pretend money and see which of your reasons to buy worked, test an idea on the past, or decide week by week about a real stock whose name is hidden.

![A practice account next to the same money in an S&P 500 fund, with a purchase, its stop loss and its target ready to place](docs/mmi-practice.png)

There is much more, such as a watchlist with price alerts, what big investors hold, and answers in the terminal. **[See everything MMI does, with pictures](docs/features.md).**

## Read more

- [What MMI does](docs/features.md): every feature, with a picture of most.
- [Running MMI](docs/running.md): updates, the icon, removing it, alerts by Telegram or email, and running it from the code.
- [How MMI works](docs/how-it-works.md): where the data comes from, and how the results were checked.
- [Changelog](CHANGELOG.md): what is new in each version.

## Help make it better

You need not write code. Trying MMI on your computer and saying what was unclear or wrong helps the most.

- **Something is wrong or missing?** [Tell us](https://github.com/Marthalamahithreddy/monarch-market-intelligence/issues/new/choose). There is a form for a problem, a wrong number and an idea.
- **Want to change something yourself?** Start with [CONTRIBUTING](CONTRIBUTING.md) and pick one of [ten first tasks](docs/first-tasks.md).
- **Found a security problem?** Please report it [privately](SECURITY.md).

## Why Monarch

A monarch butterfly is a good picture of how markets work, and of what this app tries to do.

- **Small changes matter.** The meteorologist Edward Lorenz asked whether a butterfly's wings in Brazil could set off a tornado in Texas. His point was that tiny changes can have large effects that nobody can predict. So MMI shows you the small changes: a reworded risk, a new debt, a director buying shares. Its one look ahead, the Outlook, is marked as an estimate and says how far off it could be.
- **The journey is longer than one life.** Monarchs migrate up to 3,000 miles, and it takes several generations to complete the round trip. Investing rewards the same patience, so MMI shows up to 20 years of a company, not only today's price.
- **Companies change form.** A caterpillar becomes a butterfly out of sight. A company can change just as quietly, in the pages of its reports. The app compares each report with the last one, and checks your own reasons against it.

The market map borrows the monarch's wing: cells of colour that shrink to small spots towards the edge.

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
