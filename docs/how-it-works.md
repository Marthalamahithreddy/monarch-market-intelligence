# How MMI works

Where the data comes from, which part of the program does what, and how the results were checked. File names such as `financials.py` are in [backend/app](../backend/app).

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
    CH[changes.py + lines.py + reading.py + footnotes.py + breakdown.py + profits.py]
    IN[insiders.py]
    SG[signs.py + filed.py]
    IV[investors.py]
    LI[listings.py]
    EA[earnings.py + upcoming.py + fed.py]
    TR[trend.py + together.py]
    NW[news.py]
    PF[portfolio.py + regular.py + match.py + spinoffs.py + origins.py + renamed.py + journal.py]
    PR[practice.py + lessons.py + rules.py + replay.py]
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

## Twenty years of financials that line up

Raw SEC data does not form a clean table. `financials.py` handles these problems:

- **Changing labels.** Companies switch the tag they use for the same line, so each line has an ordered list of tags.
- **Restatements.** A year is reported again in later filings. The app shows the newest figure and links to the filing it came from. It also keeps the date the year was first published, so past valuations use only reports that were out at the time.
- **Stock splits.** Old filings show share counts from before later splits. Only splits after each filing are applied. Yahoo also lists spin-offs as splits, and those are left out, because nobody's number of shares changes.
- **New numbers.** Disney, Alphabet, BlackRock and nine others got a new SEC number when a new parent company took over. Their earlier years are read from the old number, and joined only if both give about the same profit for a year that they share.
- **Partial figures.** Some companies tag only part of their sales, costs or debt. A worked-out gross profit is shown only if a second source agrees, and part of a debt is never shown as the whole. Many banks and utilities give only what they earn from contracts with customers under the usual name, so MMI adds a bank's interest and takes a utility's own total. Western Alliance had $136 million instead of $3.5 billion before that.
- **Another meaning.** Disney files the sum of its divisions as operating income. The app takes all costs off its sales instead, which adds up to the profit it reports.
- **Other money.** Enbridge and a few others report in Canadian dollars. For past valuations, each week's US price is turned into Canadian dollars at that day's exchange rate.
- **Wrong units.** A few filings give share counts in thousands or millions. These are repaired using net income and earnings per share.

I compared the results with Yahoo Finance for 50 large companies over the four years both cover. Net income matched within 2% in 187 of 190 company-years, operating cash flow in 189, and total assets, shareholder equity and share counts in every year both sources had.

For the years before those, I compared 40 large companies with the text of the report that each number links to, for one year from 2010 to 2012. Of 235 figures, 232 were in the report. Two more are the total less what belongs to outside owners, and one, Johnson & Johnson's equity for 2009, was 1% too low. I also read all companies in the S&P 500, which showed where a company's own figures did not fit together. More than 400 of them have 17 years or more.

## Where the sales come from

Companies mark every amount in an annual report with what it is about. `breakdown.py` reads the sales that are marked with a part of the business, a product or a region, and `parts.py` saves the result.

- **Groups inside groups.** A table can hold "Google Services" next to "YouTube ads", which is inside it. So MMI looks for the rows that add up to all sales, in this year and in the year before, and leaves out the rest.
- **The right total.** A report can have several, with and without interest or what the parts sell to each other. Only one that agrees within 3% with the yearly sales under Financials is used.
- **One report for all years.** Companies rename their parts, and then give last year again under the new names. The year before last is shown only if its rows add up to all sales too.
- **No guess.** If nothing adds up, the page says so.

`profits.py` reads what each part of the business earns, from the same report.

- **The company's own measure.** There is no common one. Amazon gives operating income, Tesla gross profit, and Enbridge earnings before interest, tax and depreciation. If a report gives several, operating income goes first and gross profit last. The page gives the company's own name for it.
- **It must add up.** If the report gives a total for the parts, or for the whole company with what belongs to no part, the parts must fit it in both years. If a report gives two figures for one part, the one that fits is used.
- **All parts or none.** If one part of the business has no figure, nothing is shown. Only a row such as Other may lack one.
- **The right sales beside it.** Some companies count what a part sells to the others. So the profit is set against the sales in its own table.

I tried this on 15 companies while I built it. The 13 that split their sales by part all have a profit for each part, and it adds up at all of them. How it did on other companies is further below, under version 2.6.

Of 58 companies whose reports I had, 55 have a split that adds up. Of the other three, Fulcrum has no sales yet, Axos splits only its fees, and Clorox keeps its accounts in a separate file, which MMI does not read.

## Debt

`due.py` puts what a company must pay back within a year next to its cash. Both come from the newest report whose figures the SEC has published as data. The years after come from a table in the annual report.

- **A zero must be a real zero.** Some quarterly reports leave out a part of what is due, such as Public Storage's. The annual report is used then, and the page says that a newer report exists. If only the short-term loans are known, as at Realty Income, nothing is shown, because that would look like everything.
- **Nothing is left out quietly.** The table is compared with all of the long-term debt. What it gives no year for gets a row of its own. A table that nothing confirms is not shown.
- **Loans under two names count once,** and loans that a company counts as long-term, but that are due within a year, count as due.
- **A list can start a year later than its marks say.** ManpowerGroup lists 2027 to 2030, but marks them as 2026 to 2029. MMI notices when the years add up to exactly the debt that is due after a year, and moves them to where they belong.
- **This year's table beside last year's.** The report before gave four of the same years. A year is pointed out if it moved by a quarter or more, and by at least a tenth of what is due in the five years.
- **The table never says why,** so `loans.py` looks in the debt footnote. A sentence counts only if it says that something was done, since the last report, about a loan due in that year, and if that fits the way the amount moved. "May be redeemed in 2027" explains nothing. Without such a sentence, the page says that MMI found none.
- **Banks and insurers** hold cash for their customers, so theirs is not compared.
- **Without a date, the page still says something.** If nothing tells how much is due soon, it shows the debt in one figure and says when leases are part of it, or else everything the company owes. It never calls that debt. For a lender it shows how much of its own money stands behind it.
- **Convertible notes** due within a year count, if the company names no other debt that MMI can date. The page says that other debt may be missing.

On 30 companies that were in no earlier check, 22 had both tables and 18 years moved a lot. For 10 of the 18, the footnote had a fitting sentence, and I read each one. The first version gave two that did not fit. Enbridge's debt due in 2027 nearly doubled, and its footnote says why: credit lines for one year were extended to July 2027.
- **Over the years** takes what each of up to ten annual reports gave for its own day. A report that does not say what was due stays in the list as not given, and with fewer than three that do, or more gaps than figures, nothing is shown. A due year counts as rising only if it went up in at least two reports in a row, by at least a twentieth of the newest amount each time and by a quarter in all.

Of 310 companies, 170 have the years, and 48 more have what is due within a year. For 36 large ones I compared the results with Yahoo Finance. The debt due agreed within 5% for 32, and Yahoo has no figure for two of the others. The cash agreed for 35. Later I looked up what was due in the reports of 11 companies themselves, from Exxon and Walmart to Enbridge and Verizon, and it was the same in all of them.

Of 409 companies whose figures I had, 197 have a history, and 130 of them all ten years. At 20 of them a due year kept rising.

## Finding what is new in a 100-page report

`changes.py` splits each section into sentences, repairs the ones cut by page breaks, and matches every sentence to its closest one in the older report by the words they share. `footnotes.py` finds the footnotes about debt by the official names that companies give them inside the report, so nothing more is downloaded. On 86 companies, it found them in both years for 80. Four of the others had no debt. It reads the accounting policies in the same way, and the years over which things are written off, which companies publish as data for each kind.

- A changed year or amount alone does not count as new wording. `figures.py` lists it apart, if a figure moved by 10% or more, or a due date moved. In management's discussion every sentence has new figures, so it is left out there.
- **Two loans can be described in the same words.** So two sentences are only compared if each is the closest to the other, figures included, and not if they name different notes or tell of different events. An early version set a new loan of $750 million at Tyson against an older one of $2.5 billion. On two annual reports each of 30 companies, there are now 54 such sentences, and at most 6 at one company.
- **Lists of years, and figures without "million".** If a sentence names three years in a row, the newest is compared with the newest. Stock prices and other figures that move every day are left out. ManpowerGroup and Elevance write "$363.1" and say once in the report that they mean millions, so MMI adds that word.
- `lines.py` chooses which sentences of a new passage get a line. A sentence scores more if something happened, on a serious subject, with an amount or a new date, and less if it warns, explains or points elsewhere. No text is written or summarised. The rules were set on 20 companies and then tried on 15 others, whose reports were first read by hand for serious news. The lines showed 51 of 53 such items there, and the other two were one press away.
- A quarterly report is compared with the last quarter and the last annual report, because many list only updates.
- If a section is missing, only points elsewhere, or is a very different length from last year's, the page says so and does not guess.
- Many legal sections only point to a note in the accounts. The page then compares that note, matched by its title as well as its number.
- Tables are left out, because their figures are compared separately.

`customers.py` reads the share of sales of the biggest customers, which companies mark in the same page.

- **Only sales, and only customers.** The same marks are used for unpaid bills, suppliers, countries and single segments, so those are left out.
- **The sentence decides.** Enbridge marks 10%, but its sentence says that no customer exceeded it. A mark without a sentence that a reader can see is not used.
- **"No other customer" is not "no customer",** and what Berkshire says about its company Lubrizol is not said about Berkshire. That nobody was large in an older year says nothing about this one.
- **What is only written is quoted.** Clorox and Lockheed Martin give the share in a sentence without marking it. MMI shows the sentence and does not turn it into a number of its own.
- **Shares are never added up,** because one mark can stand for two customers with the same share.

I built this part on 51 reports of 19 companies, and then tried it on two annual reports each of 40 more. That showed several mistakes, which are corrected and tested. Of those 40 companies, 25 now give a share, 7 a sentence that is quoted, and 3 say that they have no customer that large. For the other 5, MMI says that it found nothing. I also set the year before in each newer report against the older report. One share differed: Hasbro marks 11% for Walmart in 2024, while its text says 12%.

Two kinds of change hide in words that look harmless.

- **Claims that are gone.** `boasts.py` takes the sentences of the Business section in which a company claims a place ahead of others, such as the leader or the largest. It then looks for the same claim in the whole new report, in any words. "A leading provider" is less than "the leader", so that counts as gone. Praise for partners and managers, warnings and plans are left out.
- **Own figures that count something else.** `measures.py` finds the sentences in management's discussion that explain a figure such as adjusted EBITDA, and compares the things they name, not their wording. All explanations of one figure in a report count together, because Carvana explains one twice, in different words.

I set these rules on 43 companies, then tried them on 15 new ones. Fewer than half of the 15 claims they gave were really gone: Domino's still said it leads its market, only in other words. Of 3 changed figures, 1 was right. I corrected the rules and tried them on 5 more companies: 7 of 9 claims and both changed figures were right. The two misses are corrected too. So read a claim as a hint, and look at the sentence below it.

**All of it on 25 more companies.** I drew 20 at random and changed no rule before I had read every result. The debt due within a year was wrong at one, TransDigm. No sentence about a debt year was wrong. Of 104 figures that moved, about 15 were set against the wrong amount, and of 8 claims that seemed gone, 5 were. I corrected the rules and tried 5 more companies, which showed the debt years of ManpowerGroup and three smaller mistakes. After those corrections I read the results of all 25 again and found no wrong pair of figures. Then I read what the website shows for its 48 large companies, and that brought up more: a wrong pair at Goldman Sachs, Pfizer, McDonald's and NVIDIA, an amount at Costco in thousands instead of millions, and claims that were about customers instead of the company. I corrected those too, and tried 7 companies I had not used before, with the rules left alone. Of 19 figures that moved, 18 were right. The one claim was not, and Tractor Supply's debt in one figure was far too low. Both are corrected, but no new company has tested those last two corrections. So expect a wrong line now and then, and open the report before you rely on one.

**Has it said this before?** `phrases.py` asks the SEC's text search for a phrase in one company's annual reports. It counts the report itself and exhibit 13, where some companies put most of it, but no other exhibit and no corrected version. A second request looks for words that stand on the cover of every annual report, and so shows which reports the search holds. For a year it lacks, MMI says that it cannot tell. An answer from only a part of the search is asked again, and without an answer MMI shows no marks.

I compared the search with 29 downloaded reports of 10 companies: 172 random phrases, 496 comparisons. It never named a report that did not have the phrase. It missed two phrases that were there, in three reports. One held a word with an apostrophe, which the search often misses, so MMI leaves such words out. The other was at Starbucks, where the report's markup cuts the word "expressed" in two. That is rare, but it means that a year without the phrase can be wrong. So pressing a year always reads the report itself, and corrects the mark if the search was wrong.

**Version 2.6 on 15 new companies.** I drew them at random and changed no rule before I had read every result. All sales by part matched the tables in the reports, and so did the profit by part at the 10 companies that had one. At LyondellBasell it was wrongly missing. Of the 12 that have a debt history, 10 were right, set against two or three older reports each. LyondellBasell's short-term loans were counted twice in every year, and Lennox's in one. Three more things were wrong: LyondellBasell's cash, the accounts of Republic Airways, which began with those of another company, and a swap at Atlanta Braves Holdings that was shown as a loan. The phrase search gave 238 of 240 right answers, and reading the report corrected the other two.

I corrected all of this and ran the debt rules again on 336 companies. That brought up cash counted twice at a few more, Target among them. I then read the 15 again, and nothing else had changed.

Twelve more companies tested the corrections in two rounds, most of them picked because they have the kind of loans that had gone wrong. All their sales by part matched, and the phrase search was right in 193 of 196 answers. It missed one phrase, a tick box, in three reports, and reading them corrected that. But each round showed something new about debt. In the first, short-term loans under other names were missing, at Evergy and Essential Utilities, and also at IDEXX, Charter and NextEra, whose reports I already had. In the second, one of my new rules was wrong. Olin and Evergy give the same kind of loan under the same name, and Olin's is due in two years. So where a name says nothing about when a loan is due, `ownloans.py` now looks at the balance sheet. That round also showed a bank loan missing at Dropbox, a profit of zero for every part of Olin, and a sentence about options at Bloom Energy that was shown as if it were about its debt. All of that is corrected.

**Eight more new companies, and the website's 48.** The corrections of the second round held on eight more companies, again with the rules left alone. All their sales and profits by part matched the reports. The debt was right at seven. At OPENLANE, MMI said that the cash covered the $5.5 million due, while its balance sheet lists $2.1 billion of loans among what it has to pay soon. It calls them "obligations collateralized by finance receivables", which MMI did not take for a loan. It now looks at the official name too, and does not say that the cash is enough while such a loan is open.

Then I read what the website would show for its 48 large companies. All splits added up, and no yearly sales or profit differed from version 2.5. The debt due was too low at one: Delta files the $1.1 billion on its fuel card as a short-term loan, under a name that MMI did not know. The profit by part was wrong at two: MMI took a side line for the profit at Duke Energy and Morgan Stanley. Four more had a wrong or clumsy name for a part or for the profit, among them ConocoPhillips and UPS. I corrected these and read the 48 and the eight again. Oracle's debt due is from May, because its quarterly reports give it under another name. The page says so.

**Version 2.6 again, on 37 new companies.** After the release I tested its last corrections on 11 more companies, with the rules left alone. Four have the kind of loans that had gone wrong, and seven were drawn at random. The debt due was right at nine. Domo's loan of $3.8 million and Datavault's notes of $1.5 million were missing. Two of the histories had wrong years, at PPL and the Tennessee Valley Authority. The profit by part was wrong at two of the four that had one: PPL, whose report marks its profits as losses, and Harley-Davidson, where the lending business was missing. I also looked up the two official names behind the last corrections in the SEC's data of all companies, about 40 of which use them, and found no wrong hint.

I corrected these and drew 14 more, reading only the newest annual report. Every profit by part matched. Two names were wrong, and the split at DaVita was harder to read than it had to be. With those corrected, 12 more had no wrong sales or profits, and three clumsy names. None of the 26 had a report with wrong signs like PPL's. I also compared old and new results for the 332 companies I had data for: what is due now changed only at Domo and Datavault, and the histories of 32 follow each year's own report more closely.

**Eight more, for those three corrections.** I tried them on Fortive, Verisk, Fifth Third, Hartford, Cencora, Air Products, Wells Fargo and Jabil, with the rules left alone. The three held. Other things went wrong at three companies: Fortive's profits were missing, Wells Fargo's accounts were in a separate file, and Cencora's smallest part had a clumsy name. With those corrected, all names, sales and profits by part match the reports. Fifth Third shows no split, because its report gives no single total for the sales of its parts.

**Accounts in a file of their own.** IBM and Wells Fargo put the yearly accounts in a separate file, exhibit 13, and leave only pointers in the report. `filed.py` now finds that file and reads both as one report. It does this only if the report itself has marked figures but no balance sheet.

**A loan under a new name.** Oracle's debt due soon was from its yearly report, because its quarterly reports use another official name for the same loans. `due.py` now takes the new name if the quarterly report repeats the year-end balance under it, to the dollar. On 414 companies I had data for, this changed only Oracle, Estée Lauder, American States Water and Biogen. I checked all four in their reports.

**When the SEC's data is behind.** The SEC publishes the figures of each report as data, but sometimes a report is missing there. Evergy's stopped in March 2026, two reports behind. `pagefacts.py` reads the same marked figures from the report's page. I compared it with the SEC's data on 64 reports: 35,731 figures were the same, and none differed. It lacks some that the page writes as a word.

**New report alerts.** `newreports.py` looks for a report filed in the last four days by a company you follow or own, takes the comparison above, and leaves only what your rules let through. It reads one company after the other, after all other alerts have gone out, because a new report can take a minute. The SEC publishes the debt figures as data a little later than the report, so a message can wait for them, for up to a day. Each report brings one message at most.

An opened report can need 300 MB, and Python keeps most of that. So `reading.py` opens each one in a short helper program that sends back the text and ends. For JPMorgan Chase, this cut the most memory used from 1.3 GB to 640 MB, and the time from 104 seconds to 44.

I checked it on ten large companies with a second, slower method. Of 353 risk-factor sentences marked as new, that method found an old sentence resembling 8 of them.

## Quarters, worked out from what companies file

A quarterly report gives cash flow only from the start of the year, so `financials.py` subtracts the previous report's figure. If a company uses a narrower label for capital spending in its quarterly reports than in its annual one, as Delta does, the line stays blank. For 39 large companies I compared each latest quarter, and the same quarter a year before, with Yahoo Finance. Net income, operating cash flow and share counts matched within 2% wherever both had a figure.

## Returns that count everything

`portfolio.py` restates old trades in today's shares, so a purchase before a split still adds up. Yahoo also records spin-offs as splits with odd ratios, such as GE's 1281:1000, which would invent shares nobody owns. The app tells the two apart, also when both happen on one day, as at Honeywell in 2026. The comparison puts each payment into the index fund on the same day, with dividends reinvested, and takes money out when you did.

## Purchases filled in from one line

`regular.py` puts each purchase on its planned day, or on the next trading day if the market was closed. It uses the closing price as it was that day, before later splits: Nvidia on May 15, 2024 counts at $946.30, not at today's tenth of it. A saved purchase answers for a planned one if it is in the same account, within 4 days, and within 5% of the amount. That way a broker's file and a typed plan are not counted twice.

## Dividends that buy more shares

Yahoo gives the day a price drops for a dividend, but the day it is paid only for the latest one. `regular.py` uses that gap for all of a stock's dividends. I compared it with the real payment days of nine stocks and funds over ten years: the shares bought came out within 2% for all nine, and within 0.5% for seven.

`match.py` tests each reason for a difference on its own, and says that one fits only if it explains the whole of it: to the last digit the broker shows, or within 5% for reinvested dividends. If those fit, MMI adjusts their prices so that the shares add up to the broker's number. The dividends themselves stay as they were paid.

## Companies that left the market

When a company is bought, Yahoo deletes it together with all its past prices, and an exchange soon gives its ticker to another one. ANSS was Ansys until 2025, and is a small fund today. `departed.py` notices both without a list made by hand. Something has left if it is missing from Nasdaq's daily list of everything on a US exchange and Yahoo has no price from the last seven days, while it does have one for a large index fund. A ticker has a new owner if its prices begin more than 30 days after your trade.

Your portfolio then counts such shares by the prices of your own trades, and Practice pays them out at the last price it knows. If Yahoo or Nasdaq cannot be reached, nothing is decided.

## What stays up to date by itself

New reports, new figures and new listings need no new version of MMI. Reports are saved under the number the SEC gives each filing, so a new one is read the next time you look. New companies come from the lists of Nasdaq and the SEC. Three more things look after themselves:

- **Changed tickers.** `renamed.py` keeps the SEC's number of every company you own, follow or practise with, because that number never changes. If the SEC lists another ticker for it, everything you saved moves along, after a backup. An old ticker that you type in is on no list any more. MMI then looks for reports whose files carry that name, such as fb-20191231.htm, and only accepts the company if every price you paid fits its prices of those days. Of 20 old tickers I tried, 18 led to the right company and none to a wrong one.
- **Unplanned closings.** If neither SPY nor Coca-Cola has a price for a planned trading day, while Yahoo does answer, the market was closed. Run over all days since 1993, this found exactly the 11 closings that were not planned, such as those after September 11, 2001.
- **Spin-offs,** as the next section explains.

Two things are still kept by hand: ten well-known investors, and a few nicknames for the search.

## Shares you received in a spin-off

`spun.py` lists 64 large US spin-offs with the shares received for each one held. An entry is only added if the prices of that day or a filing prove its ratio. `spinoffs.py` saves the new shares as bought for what the old company lost in value that day, so the two together show neither a gain nor a loss from it. The day of purchase and a part of the cost go along for the sell check. 
`origins.py` finds the others. A company that is split off registers with the SEC on Form 10-12B, and explains there how many of its shares are handed out. MMI searches these forms for the old company, reads that sentence, and checks it: the new shares must be worth about what the old company lost that day, and must have begun to trade then. If anything does not fit, MMI names no company, and you type the ticker and the shares from your broker's statement.

Tried without the list on its 64 spin-offs, it found 57 and no wrong one. Five of the other seven were mergers without this form, and two new companies have no prices any more. It also left 29 ordinary share splits alone.

## Goals without a promised return

`goals.py` does not assume a return such as 8% a year. It takes the plan through each stretch of real months, with the returns of US stocks and Treasury bills from Kenneth French's data library and the consumer price index of the time. Results are in today's money.

- What you add can rise once a year, counted from the month the plan began. One-time sums are in today's money, so a car costs more dollars if prices rose before you bought it. A start from which there was not enough for one does not count as getting there.
- A plain month-by-month walk, written separately, gives the same results for random plans with both. A plan with neither gives exactly what it gave before they were added.
- Fund fees come off every month, and tax only off the gain at the end, counted in plain dollars as a tax office does. Both are zero until you type them in.
- Ahead means that at least 80% of the past starts got there from here. On track means at least 50%.
- Nobody gives away a century of bond returns, so `past.py` works them out from the Federal Reserve's interest rates: buy a ten-year government bond, sell it a month later at the new rate. Since 1987 that made 5.0% a year, and Vanguard's total bond fund 4.9% after its fee. With 60% in stocks and 40% in bonds for 20 years, the middle result is 3% above the one with the real fund. With cash in place of bonds, it was 19% below.
- I tested it at past dates, using only what was known then. Three to five years ahead, results fell below the poor line about as often as they should, 1 time in 10. Ten years ahead, all in stocks, they did so 1 time in 5. That is why the page always shows the worst start and never speaks of a chance.

## Money that has to last

`lasting.py` takes the same amount out at the start of every month, raised with the prices of the time, and lives through each stretch of the past. A plain month-by-month walk gives the same results. With everything in stocks, 4% a year lasted 30 years from 96% of the starts, close to what published studies of the same period found. One-time sums move before that month's payment, and tax counts for those you take out.

The amount it names lasted from 90% of the starts, not 80% as for a goal, because running out is worse than being late. I tested it at past dates with only what was known then, for 10, 20 and 30 years: it ran out later in 2% to 16% of the cases, and in up to 18% with bonds.

## An outlook that admits what it does not know

`outlook.py` adds up three things over five years: growth in profit, a move halfway back to the share's usual price to earnings, and dividends.

- Forecast growth is pulled towards 6% a year, because fast growth seldom lasts, and unusual years are averaged out.
- Bullish means 10% a year or more, about what the S&P 500 has returned. Bearish means less than a ten-year government bond pays.
- Confidence is low when a small change in either number would change the answer, when profits jump about, or when the result looks too good.
- The price trend is shown but does not count. Over 15 years and 500 of today's S&P 500 companies, rising shares beat the index a year later 50% of the time, and falling ones 51%.
- Funds, companies without a steady profit, and property companies get no outlook, with the reason.

## Links that are not coincidence

`drivers.py` compares weekly moves with oil, the ten-year interest rate and the dollar, after removing the market's own move. A link must be strong over all the years since 2007, when the oil price starts, hold in each half of them, and show in most of the weeks when oil, rates or the dollar moved a lot. With made-up stocks that follow nothing, it found 2 links in 4,500 chances.

## Practice orders that behave like real ones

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

## What practice trades have in common

`lessons.py` follows every purchase on its own. A sale takes the shares bought first, and dividends count. The same money goes into an S&P 500 fund on the same day, and comes out on the day of the sale. The gains of all purchases add up to the gain on the page, apart from interest on cash.

- Nothing is said before three purchases, and the page mentions luck until there are 30.
- Winners sold too soon and losers kept too long are only named from three of each, and if one was held at least one and a half times as long as the other.
- The reason for a purchase can only be given with the order. Written down later, it would follow the result.

## Looking inside a fund

`funds.py` reads the full list of holdings that each fund files with the SEC. A list can be months old, so each weight is moved by what the share price has done since. Companies are matched by security code, not by name, and a fund inside a fund is opened too.

## What a fee and an overlap really mean

`costs.py` compares two versions of the same money: one that grows by 6% a year, and one that does so after the fee is taken each year. The gap is what the fee costs, including the growth it would have earned. Two funds overlap by the smaller of their two weights in each company, added up, and only funds whose full list is known are compared.

## A year that adds up

`year.py` starts each year at the last close of the year before, so the gains of all years add up to the total on the portfolio page. A test checks this with random trades. A sale uses up the oldest shares first, in each account by itself, and sales in retirement accounts are counted apart.

## Opening quickly

While the US market is closed, prices cannot change, so MMI shows the ones it saved after the close. Yahoo keeps correcting its averages overnight, so a copy over an hour old is renewed in the background. When the market is open, prices are always asked for again.

The prices of all US companies take about 25 requests and several seconds, so no page waits for them:

- A page with a few stocks asks for those in one small request, which takes a fraction of a second. If it fails, the list of all companies is used. Such a price is used for one minute.
- The Market page shows the table it saved last, with its time, and replaces it when the new one is there. A table from another version of MMI, or older than a week, is not used.
- What comes from different places, such as the SEC and Yahoo, is asked for at the same time. MMI's own work in the background waits until the first page has loaded.

## Figures that are left out

The averages of the 503 stocks in the S&P 500 list, worked out from daily prices, are typically within 0.15 percentage points of Yahoo's own. The RSI agreed with one from a separate download for 26 of 26 companies picked at random. Where a figure cannot be right, MMI shows none:

- A P/E below 1. The company would have earned more in a year than all its shares cost.
- An RSI from daily prices that disagree with Yahoo's own 50-day average by 15 points or more, because a split is missing in them. That was so at about 10 of 4,700 companies.
- On the day of a split, saved prices are first turned into today's shares. If the step does not look like a split, Yahoo's own averages are used.

## An icon without an installer

On a Mac, `Start MMI.command` copies MMI to its own place, and the line for Terminal only downloads MMI and starts that file. A newer version takes the place of the older one, which comes back if the newer one does not start. `icon.py` makes the icon on your own computer from a few small files, so nothing needs an installer, a password or a paid certificate. `background.py` starts MMI apart from the window or icon that asked for it. A second click opens the MMI that runs and never starts another one. If you start a newer download, it stops the older MMI first and takes over its icon. MMI only replaces or deletes an icon that it made itself. `.github/try-update.py` rehearses all of this.

## Updates that can be undone

`update.py` puts each version in a folder of its own and never changes the running one. The download must match the fingerprint GitHub gives for it, and the new version must start and read a copy of your data before `launch.py` switches to it. If it then fails to start, going back means changing one small file. A test script, `.github/try-update.py`, rehearses this with good, damaged and broken versions. It also fills older releases with data in every table, updates them to the newest code while the internet does not answer, and checks that nothing is lost.

## Purchases that really were purchases

Most insider filings are share awards, tax withholding or gifts. `insiders.py` lists only trades filed as purchases of ordinary shares by executives and directors, and apart from them the sales without a plan. I checked it against the SEC's own bulk data for January to March 2026: it found the purchases at all 89 S&P 500 companies that had one. The figures differed only where a trade was older than the 12 months shown, or was in preferred shares.

- A correction replaces the trade it corrects, so one purchase is never counted twice. The same goes for a trade that a director and their fund both report.
- Each price is checked against the market's that day. Purchases with a missing or impossible price are left out, and the page says how many.
- If the SEC cannot send one of the filings, MMI tries it again twice. If it still does not come, the others are shown, and the page says how many are missing.
- Sales are one line, not a list, because people sell for many ordinary reasons.

## When results really came out

Companies also use the SEC's "results" filing for other figures: Tesla files its deliveries that way, weeks before its earnings. `earnings.py` keeps only filings beside a known earnings date and takes the exact time from the filing. News after 4 PM counts towards the next day's close.

## When a date counts as confirmed

Yahoo says whether a results date is an estimate, but that mark is sometimes wrong. In December 2026 it called a FedEx date final that was missing from Yahoo's own calendar, and another that fell on a Saturday. `upcoming.py` calls a date confirmed only if Yahoo does not mark it as an estimate, gives one day and not a range, lists the same day in its calendar, and the New York market is open that day. If any check fails, the date is Expected and no hour is shown. Dates are checked again every six hours. If Yahoo fails, the last date stays, with the time it was checked.

A reminder goes out once for each date. If the date then moves, one correction follows. A date more than 45 days away from the old one is treated as the next quarter's.

## The month in one message

`monthly.py` adds up the month with the same code as Your year, so twelve months make the year. The message comes from 8 AM New York time on the first of the next month, or when MMI next runs, up to the 10th. It waits until the last prices of the month have arrived, and it is not made if a price is missing. Once made, it stays as it was, even if you add an older trade later. The first one is about the first month that ends after MMI has seen your trades, because a month before that could be half typed in.

## What big investors hold

`investors.py` reads form 13F, which large US investors file with the SEC within 45 days of each quarter's end. It adds up the lines a report repeats for each manager, leaves out options and bonds, and applies corrections: one kind replaces a report and the other adds to it. If a share's price jumped or fell so much that a split could explain it, the split is looked up first, so that a 2-for-1 split is not shown as twice the shares. If it cannot be looked up, the change is given as not known.

The ten were picked because people know them and their reports were up to date. Three others I tried, Scion, Pershing Square and Greenlight, had no recent report under the numbers I used. The biggest holders of a company come from Yahoo Finance.

## Which companies are new

`listings.py` looks for two filings from the same company: a final prospectus and a registration with an exchange. A company that published an annual or quarterly report before them was already traded, so it is left out. Shell companies carry an SEC industry code of their own. The first price is only shown when the prospectus states it and its price table agrees. Later splits are taken into account. A company that joins in another way, such as a spin-off, is not found.

`soon.py` looks for companies on their way there: they filed to sell shares and have no final prospectus yet. I checked how much such a filing says before I built it. Of 50 companies that registered with an exchange from July 20 to November 30, 2026, 43 followed with their final prospectus, 35 of them within 14 days, and half within 3. Of 23 that had only filed by the middle of October, 6 had sold shares by December 30. An expected price range told little, so the list puts companies that registered with an exchange first.

## What the Fed decided

The Fed's calendar calls each date tentative until the meeting before it, so `fed.py` marks a date Confirmed only once that meeting's statement is out. It reads a decision only when the statement says it in the usual words. If it cannot, it says so and links the statement, and never shows an older decision as the latest. All 48 regular decisions from January 2021 to December 2026 were read this way.

## One place for every colour

`theme/engine.ts` turns a person's choices into CSS variables, and nothing else in the app sets a colour. It moves a colour lighter or darker until it reaches a contrast of 4.5 for text and 3 for buttons, the usual accessibility limits. I checked this with 300 random accents, plus black, white and pure colours, in every combination of background, sidebar, contrast and mode.

## One measure for every space

The top of `styles.css` holds one small scale: eight spaces, four corners, three lines, eight sizes of text, three weights, and two heights for everything you can press or type in. The closer two things stand, the more they belong together. A line stands between two things and never after the last, and an outline means that something can be pressed or typed in. A test reads the styles and fails if a new page brings a distance or a text size of its own, or if two parts of the app share a name and could change each other.

## A file from someone else

`sharing.py` makes one small file from the few fields it names: saved screens, watchlist groups, saved comparisons, themes, report rules and the order of a company's page. A test fills in trades, a goal and a note, and checks that none of them reach the file.

- A file that comes in is not trusted. Its size and every field are checked, names lose links and characters that cannot be seen, and fields it does not know are not read.
- It only adds. A list with a name you already use gets a number, and your own report rules and page order stay. Rules from a file never turn messages on.
- Everything is checked before the first change, and a backup is made first.

## A terminal command that cannot do harm

`mmi.py` asks the app that is already running, over the same addresses as its pages, and its answers have no way to send anything but a question. A test runs each of them against a stand-in for the app and fails if one does more than read. `mmi start` and `mmi stop` start and stop MMI, and touch nothing you saved. It uses only Python's own library, so an answer takes about a tenth of a second once the app has the data. Company names and news come from elsewhere, so characters that could steer a terminal are taken out. After an update, the same command runs the new version, and files that happen to lie in the folder where you type it are never loaded. `mmi doctor` opens your data for reading only, and never opens the file with your keys.

## What else happened that day

A filing or headline is matched to a move by the exact time it was published. News after 4 PM in New York belongs to the next trading day. The page lists these as facts from the same day and does not say that one caused the other.

## A strategy test that is hard to fool

![Testing a rule on the past](mmi-tester.png)

- Signals use prices up to a day's close, and are filled at the next day's open.
- Settings are chosen on three past years, then traded for the next six months. Only those unseen months count.
- Every buy and sell pays a fee, and so does buy and hold.
- A stop loss and a profit target count from the day of the purchase. If one day touches both, the stop loss counts, because daily prices do not show which came first.
- Money outside the market earns the Treasury bill rate of its month, from Kenneth French's data. A rule is judged only by what it made beyond that, so doing nothing never looks like skill.
- One good result can be luck, so the same rule can be tried on 30 S&P 500 companies. They are spread evenly over the sectors, without a look at how they did. In December 2026, trend following beat holding in 1 of the 30, and in none of 30 others picked to check the choice.

That is for the rules that trade in and out. The two that save every month have no settings to choose: both get the same money on the same days, a fall is measured to the day before, and what the other sizes of fall would have done is marked as hindsight.

The tests check this. They change future prices and confirm past results stay the same, they compare the tester with a separate simulator across every combination of settings, and they confirm that no strategy finds an edge in random prices.

`falls.py` lets a company that was not listed yet follow a fund of its sector. To check that, today's large companies that were listed had their older prices hidden and were guessed both ways. Following the sector missed by fewer points on average than following the S&P 500 in all four falls: 49 instead of 52 for 2000, 16 instead of 21 for 2008, 11 instead of 20 for 2020 and 14 instead of 17 for 2022. For 2000 both guesses are rough.

`replay.py` hides a stock's name, dates and later prices until a round is over. A test plays a round and checks everything the page receives for them. Another changes later prices and confirms that what was already played stays the same. Six random rounds match a separate walk through the calendar.

`blend.py` tests a mix. I compared it with a real one: 60% of Vanguard's total stock fund and 40% of its total bond fund, put back in line every January, against Vanguard's own 60/40 fund. Over the 32 full years from 1994 to 2025, the two were usually within half a point of each other in a year, and never more than two apart.
