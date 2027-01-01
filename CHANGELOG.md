# Changelog

## Unreleased

- **Fixed: no due dates for the debt of Ford and GM.** Both give it only for each part: the cars, and the lender that they own. MMI now reads both parts from their reports, adds them up and shows what each owes, also by year. Of the $53.3 billion that Ford had due within a year on September 30, 2026, $49.2 billion was at Ford Credit. This works for every company that splits its balance sheet in this way.
- **Fixed: no profit at Booking Holdings.** Its reports give it under a name that MMI did not know, so all ten years were empty. Some older years of Target and Thermo Fisher were missing for the same reason.
- **Fixed: Citigroup without its footnotes.** One of them has no text, and MMI then left out all of them: what is new about its debt, its accounting policies and how long things are used.

## v2.7.0

This version lets you make MMI your own: put a company's page in your order, plan goals that change over the years, save comparisons, and share your set-up as a file. It shows what your practice trades teach you and which companies may join the market soon. Pages open much faster, prices are newer, and many wrong or missing figures are corrected. If you have v2.0.0 or newer, press **Update** in MMI. If you have v1.9 or older, download MMI.zip once more and start the new copy. It finds your trades and notes by itself.

- **Your own company page:** press **Arrange this page** to move the sections of a company's page up or down, or to put away those you never read. What you put away waits in a closed list at the end of the page. The order is the same for every company, is part of your backups, and goes back to the usual one with one press.
- **Goals that change:** what you add each month can now rise by a percentage each year, and money can come in or go out once, such as an inheritance or a car. $500 a month for 20 years is $120,000. Rising by 3% a year, it is about $161,000. If there was not enough for a one-time sum when it was due, that start does not count as getting there. One-time sums work in **Will your money last?** too. Goals you already have give the same results as before.
- **Share your set-up:** save your screens, watchlist groups, saved comparisons, themes, report rules and page order as one small file, for a friend or your other computer. You choose what goes in, and it never holds trades, amounts, goals, notes or keys. Whoever opens it sees what is in it first. It only adds, and replaces nothing. It is under **Settings**.
- **Listed soon:** the Market page now shows companies that asked to join a US stock exchange and are not on it yet, with a link to each filing. Those that registered with the exchange come first, because that is the last step: of 50 that did so from July to November 2026, 43 followed with their final prospectus, half of them within 3 days.
- **Save a comparison:** name the companies you compare often, and open them again with one press on the **Compare** page.
- **What your trades teach you:** when you buy with pretend money, you can now say why, such as Its reports look good or The price had fallen. After three purchases, the Practice page shows how each did next to the same money in an S&P 500 fund, which reasons worked, whether one purchase made most of the gain, and whether you sell winners too soon. With few purchases it says that luck can explain all of it.
- **Spin-offs are found by themselves:** when a company you own splits off a part of itself, MMI now looks up the new company and the number of shares in the SEC's filings, checks them against the prices of that day, and asks you. Before, it only knew the 64 large ones in its own list. It found 57 of those without the list, and named no wrong company.
- **A changed ticker moves along:** if a company you own, follow or practise with changes its ticker, MMI moves everything you saved to the new one, tells you, and makes a backup first. You can type an old one too: shares bought as FB belong to META.
- **Unplanned market closings are noticed:** MMI now sees by itself that the market was closed on a day that is not in its calendar, such as a day of mourning.
- **Much faster pages:** the Market page now shows the last prices at once, says from when they are, and puts the new ones in place a few seconds later. Before, it could be empty for ten seconds or more after a start. The other pages no longer wait for the prices of every US company: MMI asks for just the ones a page shows. A company's results, outlook and accounts load side by side, and a page you go back to is there right away.
- **Newer prices:** your watchlist, portfolio, practice trades and the top of a company's page now use prices that are at most a minute old while the market is open, if Yahoo has them. Before, it could be five to ten minutes.
- **Fixed: a P/E that cannot be right.** About 100 companies, most of them tiny, had one below 1, down to 0.000000001, and stood first in a list of cheap stocks. It comes from one large gain, or from profit counted before many shares became one. MMI now shows none.
- **Fixed: wrong averages on the day of a share split.** For companies in the S&P 500, the averages, the RSI and the distance from the high still counted the price from before the split until that evening.
- **Fixed: an RSI from broken prices.** Yahoo's daily prices miss a split at a few companies, such as Embraer. MMI notices this now and shows no RSI there.
- **Fixed: a spin-off taken for a share split.** At CNX and Ziff Davis, MMI counted more shares than you had. Someone with 16 shares of CNX was shown 19.2.
- **Fixed: a slow Practice page after a company left the market.** MMI asked Yahoo for its prices again on every visit. In a test, a new order now shows after less than a second instead of about 14.
- **Fixed: profits shown as losses at PPL.** Its report marks what its three regions earned as a loss, although the page itself prints a profit. MMI now goes by the page.
- **Fixed: a part of the business without its profit.** At Harley-Davidson, MMI left out the lending business, which earned more than the whole company. At UPS and AT&T, the third part was missing too. The parts now add up to the profit in the report.
- **Fixed: some short-term loans were not counted.** Domo has $3.8 million due within a year instead of nothing, and Datavault's short-term notes now show.
- **Fixed: older years that a later report had changed.** The look back over ten annual reports now takes each year from its own report, as it says. PPL had $3.24 billion due at the end of 2020, before it sold a business, and not $2.74 billion.
- **Fixed: no profit by part at some companies.** Axon, DaVita, Fortive, AMD and Home Depot give this profit in their reports, and MMI did not find it. The company page now shows it for each part of the business.
- **Fixed: Oracle's debt due soon was half a year old.** It was from May 31, 2026, and is now from November 30: $9.9 billion. Estée Lauder, American States Water and Biogen had the same problem.
- **Fixed: IBM and Wells Fargo without their accounts.** Both put them in a separate file, so their sales by part, footnotes and changes in the report were missing or incomplete. MMI now reads that file too.
- **Fixed: Mesa Air's old reports at Republic Airways.** The phrase search and What changed still read them as Republic's own. They are now left out, and a line says so.
- **Fixed: a page that failed once and worked the next time.** If two parts of a page asked for the same prices at the same moment, one could read a file that the other was still writing. Files are now always whole.
- **Fixed: trades in companies that no longer trade.** MMI refused trades in a company that was bought out, such as Splunk. If its ticker belongs to another company now, your old shares got the price of the new one: Ansys was shown as a small fund, with a loss that never was. MMI now goes by your own trades, and says so. The watchlist shows No longer trades too.
- **Fixed: a practice account without a total.** If a company you held left the market, the whole account stopped adding up, and orders for it waited forever. You are now paid the last price MMI knows, and those orders end.
- **Fixed: a trade refused because Yahoo was slow.** MMI now asks a second time before it says that a stock has no prices.
- **Clearer practice pages:** the note about a spin-off paid in cash goes away after 30 days, and Replay says which period its price to earnings and its profit on sales cover.
- **Clearer names:** a part of a business no longer carries the word revenue, as in Domestic revenue at Best Buy, or the number of a footnote.
- **The first look after you update takes longer:** MMI reads each company's newest annual report once more.

## v2.6.0

This version looks further back: what was due within a year in the last ten annual reports and whether the cash covered it, three years of sales and profit for each part of a business, and which old reports had a phrase. It also corrects the debt due soon at a number of companies. If you have v2.0.0 or newer, press **Update** in MMI. If you have v1.9 or older, download MMI.zip once more and start the new copy. It finds your trades and notes by itself.

- **Debt over the years:** the Debt section now looks back over up to ten annual reports. One sentence says in how many of them the cash covered what was due within a year, and when the most was due. Open the list to see each report, with a link to it. If the debt due in one year kept rising from report to report, MMI points it out: at Enbridge, 2027 went from C$3.38 billion to C$4.70 billion and then C$8.99 billion.
- **Three years of sales by part:** where the sales come from now also shows the year before last, if that year's rows add up to all sales too. At NVIDIA, Compute went from 64% of sales to 75% in two years.
- **What each part earns:** below the sales by part, MMI now shows the profit of each part of the business over three years, and how much of its sales is left as profit. At Amazon, Amazon Web Services brings 18% of the sales and 57% of the profit. Each company counts this in its own way, so MMI gives the company's own name for it. If the parts do not add up to the total in the report, nothing is shown.
- **Has it said this before?** Under Its words, type a phrase, or press a claim that is gone, and MMI shows which of the last ten annual reports had it. Press a year to read the sentence. Caterpillar called itself "a leading U.S. exporter" in every report from 2016 to 2024, and not in the one for 2025. The phrase goes to the SEC's own search.
- **What a credit line does not say:** if the company's sentence about a year's debt only gives the size of a credit line, MMI now says that it does not tell how much of it was borrowed. Suggested by a reader on Reddit.
- **Fixed: some investments that count as cash were missing.** Short-term investments that a company holds until they are paid back were left out next to its debt. NovoCure has $463 million instead of $97 million.
- **Fixed: parts of a business under a wrong name.** A region of Caterpillar was called Sales and Revenues, and is EMEA. At ConocoPhillips, Consolidated sales and other operating revenues is now Lower 48, and at UPS, Corporate is Supply Chain Solutions.
- **Fixed: the accounts of two companies in one.** Republic Airways took over the SEC number of Mesa Air, and MMI showed Mesa's older years as if they were Republic's. It now starts with the company you look at. This also corrects the older years of T-Mobile, Keurig Dr Pepper, EchoStar and a dozen smaller companies.
- **Fixed: loans missing from the debt due within a year.** MMI did not know every name for a short-term loan. IDEXX has $549 million due instead of $75 million, Charter $3.2 billion instead of $2.0 billion, Delta $4.1 billion instead of $3.0 billion, and NextEra, Cadence and Ribbon were too low too. If only the balance sheet shows that a loan is due soon, as at Essential Utilities, Evergy and OPENLANE, MMI now names it beside the figure. At Dropbox, a bank loan of $2.6 billion was missing.
- **Fixed: old figures where the SEC's data is behind.** The SEC's data for Evergy stops in March 2026, although it filed two reports since. MMI now reads such reports itself, so the debt, the latest quarter and the P/E are up to date.
- **Fixed: money counted twice at LyondellBasell and Merck.** LyondellBasell's cash was $2.1 billion too high, because its report marks the same funds twice. At both, short-term loans were named on top of a debt table that already has them.
- **Fixed: an interest rate swap shown as the reason for a debt year.** A swap is not a loan, so such a sentence is left out, unless it names a loan too.
- **Fixed: regions shown as a country code.** Broadridge's report says Europe where MMI said GB. MMI now takes the words above the figures.
- **The first look after you update takes longer:** MMI reads each company's reports once more, for up to a minute.

## v2.5.0

This version shows what moved since the last report: the debt due in each year, amounts that changed while the words around them stayed, and claims that a company no longer makes. The debt has a place of its own on each company's page, and MMI can tell you when a new report comes out. If you have v2.0.0 or newer, press **Update** in MMI. If you have v1.9 or older, download MMI.zip once more and start the new copy. It finds your trades and notes by itself.

- **Debt has a place of its own:** what is due within a year now stands beside the price at the top of a company's page. Press it to see all about the debt in one place, right after Financials: when it is due, what moved and what is new in the footnotes. Before, half of that was in What changed.
- **The debt years, now and a year ago:** next to each year of a company's long-term debt, its page now shows what the report before gave for that same year. If a year moved a lot, MMI points it out and quotes the company's own sentence about it from its debt footnote. At Enbridge, the debt due in 2027 nearly doubled, because credit lines were extended to July 2027. If the footnote has no such sentence, MMI says so.
- **Figures that moved:** MMI now lists sentences whose words stayed while an amount or a due date did not. MMI showed nothing for them before. Charter can still borrow $4.4 billion, after $6.3 billion a year earlier. Press one to see how it read before.
- **Claims that are gone:** MMI shows where a company praised itself in its last annual report and no longer does, after a look through the whole new one. Teladoc called BetterHelp "the leader" in its market, and now "a leading provider".
- **Its own figures count something else:** no rule says what "adjusted EBITDA" leaves out, so a company can change it. MMI shows when one does, with both versions. Charter's now also leaves out the write-down of its franchises.
- **Copy what moved:** one press on a company's page, or in What changed, copies all of this as plain text, with links to the reports. Paste it into your notes, an email or any AI you like. MMI itself sends it nowhere.
- **New report alerts, by your own rules:** when a company you follow or own files a report, MMI can tell you what moved in it. Under the bell, choose what counts, such as debt due in one year that changed by 25% or more, or a claim that is gone. Try your rules on the latest reports first. It is off until you turn it on.
- **Search finds what you mean:** google, facebook, JP Morgan and even microsft now lead to the right company. If nothing fits, MMI says so and names the closest ones, also on the page of a ticker that does not exist.
- **Debt, also where no date is given:** Ford, JPMorgan and others do not say how much is due within a year in a form that MMI can read, so their page said only Not given. It now shows their debt in one figure, or everything they owe. For a bank it shows how much of its own money stands behind it. Teladoc's convertible notes, $998 million due within a year, were missing and now count.
- **Every amount in its own money:** Enbridge reports in Canadian dollars, and its figures stood unmarked next to US dollars. They now say C$, on its page and in Compare, where the amount in US dollars stands beside them.
- **Safer trades:** choose the stock by name when you type in a trade, and see what it cost that day. If the market was closed or the price is far off, MMI asks before it saves. After you delete a trade or take a stock off your watchlist, you can press Undo.
- **Going back keeps your place:** the page you return to is where you left it, and no longer at the top.
- **Fixed: some loans from banks were missing.** TransDigm borrows $873 million against its unpaid bills, and MMI showed $147 million due within a year instead of $1.02 billion.
- **Fixed: debt years that were one year too early.** ManpowerGroup's list begins with 2027, but it is marked as if it began with 2026, so MMI showed its notes due in 2030 under 2029. MMI now notices this.
- **Fixed: a split of the sales that covered only the head office.** TKO, the owner of UFC and WWE, gives that part by product, and MMI showed it as if it were all of its products. It is left out now.
- **Fixed: coins looked like companies.** The page for Bitcoin no longer has insiders, warning signs or an error about its reports.
- **Fixed on phones:** Settings is no longer wider than the screen, and long sector names on the map are shortened instead of cut off.
- **The first look after you update takes longer:** MMI reads each company's reports once more, for up to a minute.

## v2.4.0

This version reads the fine print: when a company's debt is due, what its footnotes say, who its largest customers are and where its sales come from. What changed is also much shorter. If you have v2.0.0 or newer, press **Update** in MMI. If you have v1.9 or older, download MMI.zip once more and start the new copy. It finds your trades and notes by itself.

- **When the debt is due:** a company's page now shows what it must pay back within a year next to the cash it has, from its newest report. At Verizon, $23.9 billion was due and it had $4.5 billion in cash, so it also needs the $20.1 billion of free cash flow that a year brings in. Below that is its long-term debt by year, from the annual report. If the report leaves out a year, MMI says how much of the debt has no date.
- **What changed reads the debt footnotes:** they say who the company borrows from, what it promised its lenders and when it must pay back. MMI shows what is new, gone or reworded in them since the report before, also when a company splits them by kind of debt, as many banks do. If a report has none that MMI can find, it says so. Tables of figures are left out.
- **Footnotes that suddenly grow:** if a legal or debt footnote is at least half as long again as last year's, a line says so.
- **What changed is much shorter:** each new passage is now one short line for each fact, in the company's own words, and what happened comes first. Press a line to read the whole passage, with the new words highlighted. Nothing is left out any more: passages that mostly warn, explain or repeat are folded below the others. Before, MMI kept only 12 passages of each part.
- **Where the sales come from:** a company's page now shows how much it sells with each product, part of the business and region, this year and the year before. One sentence names the largest part and the one behind most of the growth. At NVIDIA, Compute brings in 75% of sales. The split is the company's own, from its newest annual report, and MMI only shows it if it adds up to all sales.
- **What changed reads the accounting policies:** they decide how a company counts its sales and costs, so a change can move the profit without a single extra sale. MMI sets apart the passages that say something changed, and lists what is now written off over more or fewer years, such as servers. New rules that every company must follow are left out.
- **Big customers:** What changed now shows how much of its sales a company gets from its largest customer, and how much it was a year before, with the company's own words. At NVIDIA it was 22%, after 12%. If a company only writes the share in a sentence, as Clorox does, MMI quotes it. If it says that it has no customer that large, MMI says so too. If the report gives nothing that MMI can read, it says that this proves nothing.
- **What if it falls? guesses better:** a company that was not listed yet now follows a fund of its own sector instead of the S&P 500, by as much as it usually moves with it. Technology fell 82% after 2000, and financial companies 82% after 2007, while the S&P 500 lost about half. MMI names what each share follows. Without a sector fund at that time, and for coins and funds, the S&P 500 still stands in.
- **Fixed: too low a price to earnings at some Canadian companies.** Enbridge, Imperial Oil and Canadian Pacific report in Canadian dollars. The charts under What investors paid for it set their US price against those figures, and so did Compare and Replay the past. Each week's price is now turned into Canadian dollars first. Enbridge's latest is 25 instead of 17.
- **Fixed: too little revenue at some banks and utilities.** Some give only a part of their sales as revenue from customers, and MMI took it for all of it. At a bank, the interest it earns was missing. Western Alliance's last year is now $3.5 billion instead of $136 million, and NextEra Energy's $27.4 billion instead of $25.8 billion. Duke Energy's changed a little too. Company pages, Compare, Replay the past and Find strong companies all use the right figure.
- **Fixed: missing links at some foreign companies.** Enbridge and others that report in another currency, but trade in US dollars, had no links to set a price alert or to practice buying. Now they do.
- **Fixed: no insider purchases because of one report.** Now and then the SEC cannot send one of many reports for a moment. MMI then showed none of them. It now tries that one again, and if it still does not come, shows the others and says how many are missing.
- **Fixed: yesterday's shares traded under today's date.** While the market is open, the line above a price chart gave the last full day's number next to today's price. It now waits until the day is over.
- **The first look after you update takes longer:** MMI reads each company's reports once more, for up to a minute.

## v2.3.0

This version makes MMI easier to install and to open: one line on a Mac, its own icon, and no window to keep open. Every page also has a calmer, tidier look. If you have an older version, the last lines below say what to do.

- **Install it on a Mac with one line:** paste it in Terminal, and MMI is set up and open a few minutes later, without a security warning or a password. The line is on the website and in the README. The download still works too: press Open Anyway once, as before.
- **No folder to keep on a Mac:** MMI now puts itself in its own place in your Library, so you can delete what you downloaded. If you install a newer version and it does not start, the one you had comes back. Your trades and your keys stay.
- **Remove MMI:** a button in Settings takes the program and its icon off your Mac. Your trades, notes and backups stay.
- **MMI without a window:** you no longer have to keep a small window open. Double-click Start MMI once, and MMI gets its own icon: in the Applications folder of your home folder on a Mac, or in the Start menu on Windows. From then on, open it there like any other app.
- **Stop MMI:** MMI keeps running when you close its page, so that it can watch your price alerts. A button in Settings, under Starting and stopping, ends it. `mmi stop` does the same in a terminal window.
- **Start when you sign in:** a switch in the same place starts MMI by itself, without opening a page. It is off at first.
- **A newer download takes over:** if an older MMI from this version on is still running, the new one stops it and starts in its place, with all your data.
- **Tidier everywhere:** every space, corner and line in MMI now comes from one small scale, so rows, forms, panels and headings line up on every page. What you have chosen always looks chosen. A menu or a table that goes on past the edge of the screen fades out there in most browsers, so you can see that there is more.
- **The low and high follow the chart:** on a company page, the strip beside the price now shows the range you chose on the chart, from the last day to all years. It always showed one year before.
- **Pages start higher:** on a wide screen, the clock and the name of the page now share one row. A company's price, range and value stand in one row too, so its chart is higher up.
- **Calmer text:** MMI now has eight sizes of text and three weights, instead of about seventeen sizes and eight weights. Whatever is larger matters more, on every page.
- **Clearer icons:** the watchlist is a star, Compare is two columns side by side, and Practice is a flask. The eye now only means hiding your amounts.
- **Fixed: a grey Portfolio headline.** What your portfolio is worth, and how it did next to an S&P 500 fund, were grey and out of place since v2.2.0. The themes in Settings also showed an arrow that did nothing.
- **What goes wrong is written down:** without a window, MMI's messages go into a small file beside your trades. Your keys and email address are left out.

If you have v2.2.0 or older on a Mac, close its window and install this version with the line. It finds your trades by itself, and you can delete the old folder. If you put your keys in a file named `.env` in the old folder, move that file to `~/Library/Application Support/MMI` first. On Windows, press Update, and then **Add** in Settings, under Starting and stopping, to get the icon.

## v2.2.0

This version helps you find companies, look back at your own choices and practise more like with a real broker. It also answers in a terminal window. If you have v2.0.0 or v2.1.0, press **Update** in MMI. If you have v1.9 or older, download MMI.zip once more and start the new copy. It finds your trades and notes by itself.

- **Find strong companies:** the Market page can now search about 3,400 companies by their business: sales growth, profit, years of profit in a row, spare cash and debt. Five ready-made lists, such as Steady earners and Profit without debt, give you a start. The figures come from the SEC once a week and need your free SEC contact.
- **Today:** Portfolio now shows what each thing you own gained or lost on the last trading day, in dollars, next to the S&P 500. The largest changes come first. Dividends and shares you bought that day are counted properly.
- **Hide amounts:** one press on Portfolio turns your dollar amounts and share counts into dots, so that you can show someone your screen. Percentages and charts stay. MMI remembers the choice.
- **Did selling help?** Under Portfolio, then Selling, see what the shares you sold did afterwards: the money you got, what they would be worth now, and the same money in an S&P 500 fund. Dividends, splits and spin-offs since the sale are counted.
- **Watchlist groups:** sort the stocks you follow into groups, such as Dividends or Tech, and look at one group at a time. A stock can be in several.
- **Better price alerts:** set one at a price, at a percentage from today's price, or at a percentage from what you paid. The last kind moves along when you buy more. You can now change an alert, see the ones that were reached and set them again. A bell marks each stock with an alert, on the watchlist and in your portfolio.
- **Stop loss and target in Practice:** set both when you buy, or later for shares you own. When one sells, the other is cancelled. MMI shows what you would lose or gain, works out what happened while it was closed, and tells you in your notifications.
- **Interest on practice cash:** it earns what US Treasury bills pay, on the first of each month, as in a money-market fund. Accounts you already have start to earn it on the day you update, and what they did before stays the same.
- **Replay the past:** a new part of Practice. You get a real stock with its name and dates hidden, and decide week by week whether to be in it. After a year you see what it was, and how you did next to holding it and to an S&P 500 fund. MMI keeps your score.
- **A much richer Compare page:** what $1,000 in each company became, next to an S&P 500 fund. Every company as a dot on the same line for growth, profit, price, returns and falls. The best figure in each row is marked, sales and margins share one chart, and MMI says how alike the companies move. Start from a ready-made group, what you own, your watchlist or similar companies.
- **MMI in the terminal:** type `mmi today`, `mmi portfolio`, `mmi stock AAPL` or `mmi compare KO PEP`, and get a short answer, with a chart, in well under a second. It only reads. `--json` gives the data to a script, `--hide` turns your amounts into dots, and `mmi doctor` finds out what is wrong when MMI does not work. One press under Settings, then Terminal, sets it up.
- **Shares traded:** grey bars under the price chart show how many shares changed hands each day, and a sentence says how the last day compares with a usual one.
- **Keyboard shortcuts:** press **?** on any page to see them. G and then a letter opens a page, and 1 to 9 change the range of a chart. You can turn them off in Settings, under Accessibility.
- **The search box does things:** type "dark mode", "backup", "hide", "watch KO" or "compare KO PEP", and press Enter. It finds settings too.
- **No long dashes:** filings, headlines and names from elsewhere are full of them. MMI now shows a comma, a colon or a hyphen instead. The words stay the same, and the links still open the originals.
- **Search forgives more:** "coca cola" now finds Coca-Cola, and "mcdonalds" finds McDonald's.
- **Better website:** it has Privacy and Terms pages, a picture when someone shares its link, a sitemap for search engines, its own page for wrong addresses and a button that downloads MMI at once. The page no longer jumps while it loads, and most pictures are less than half their old size.
- **Fixed: updates on a slow internet.** MMI tries a new version before it switches to it. If Yahoo or the SEC did not answer, the trial and the restart waited for them for minutes, and MMI could refuse a good version. Now both end at once. When you update from v2.1.0 or older, the older version still does the waiting. If MMI says "Starting the new version" for more than a minute, close it and start it again. The new version then runs, with all your data.
- **Fixed: "It made a loss over the past year" about companies that made a profit.** After a day on which the market closed early, such as Christmas Eve, MMI could take the same price from its backup source for a newer one. The company's value and its price compared to profit were then missing too.
- **Fixed: far too little debt at eight companies.** Marriott, Domino's, Tractor Supply, CoStar and four others name one small loan as their long-term debt. Company pages took it for all of it. Marriott's is now $16 billion instead of $23 million.
- **Fixed: practice orders and price alerts around a spin-off.** Yahoo lowers the prices from before a spin-off, which could have filled an order or set off an alert at a price that nobody had seen.
- **Fixed: a slow Portfolio after a US holiday.** If you set up a backup source for prices, MMI asked it about every share on every page, because it took the holiday for a trading day. In a test with ten holdings, the page took 9 seconds instead of less than one, and the 25 free requests a day were soon used up.

## v2.1.0

This version is about one question: does it match my real account? It also uses all the years there are instead of ten, and lets you test more ideas before you try them. If you have v2.0.0, press **Update** in MMI. If you have v1.9 or older, download MMI.zip once more and start the new copy. It finds your trades and notes by itself.

- **Does this match your broker?** Under Portfolio, then Trades, type how many shares your broker shows. MMI says what matches, what differs and the likely reason: a trade from before a split, one saved twice, reinvested dividends, a spin-off, shares in another account or a missing trade. One press puts many of them right.
- **Reinvested dividends:** if your broker buys more shares with each dividend, choose the stock and the day you turned it on. MMI fills in every purchase, and asks you after each new dividend.
- **No more ten-year limit:** company pages now use all the years there are.
  - **Financials and Compare:** up to 20 years, back to about 2007. Each number links to its SEC filing. Press 10 years for a closer look.
  - **Price chart:** 10Y and All, for some companies back to 1962.
  - **Against the S&P 500:** 10 and 20 years, and since the stock was listed or the fund began in 1993.
  - **Try it:** choose any day since the stock was listed, see how waits of 10 and 15 years turned out, and follow each $1 of sales through all its accounts.
  - **Dividends:** every year of payments and every cut, with the full number of years it has raised them.
  - **What investors paid for it, What moves this stock and After earnings** go back as far as the reports and prices do.
  - **Practice:** the strategy tester uses the whole history of a stock.
- **Every size of company:** beside S&P 500 and All US, the Market page now has All sizes, with about 1,000 companies worth under $50 million. Search and the watchlist know them too.
- **Fees and tax in Goals and Will your money last:** type your funds' yearly fee and a tax rate, and every result counts them. Left empty, everything stays as it was.
- **Bonds in Goals and Will your money last:** say how much of your money is in bonds, and it earns what US government bonds did since 1926. Before, it counted as cash, which made such plans look too weak. A bond fund you own fills in the box by itself. Goals you already have stay as they are until you edit them.
- **Test a mix:** under Test an idea, see what a mix of stocks and funds would have become, such as 60% stocks and 40% bonds, or what you own. It shows the worst fall, every year, and whether putting it back in line each January helped.
- **Waiting money earns interest in tests:** a rule that stays out of the market now earns what US Treasury bills paid, instead of nothing. Results of rules that wait are better than before. Practice accounts still pay no interest.
- **Year by year:** every test now has a table of what the rule and holding made in each year, and how often the rule did better in the bad ones.
- **Insider buying says more:** it lists sales that were not planned in advance, can look back three years, and explains that no purchase is the usual answer.
- **Was it luck?** After testing a rule on one stock, try it on 30 companies from every sector, or on what you own or watch. MMI says in how many it beat holding, or buying every month.
- **What if it falls** now includes the crash of 2000, which lasted two and a half years.
- **Sectors for new companies:** about 70 newly listed companies were under Other. MMI now looks up what they do.
- **Old Excel files:** the file reader takes .xls files as well.
- **Stop loss and profit target count from the first day.** The strategy tester and practice rules used to check them only from the day after a purchase, so results of those rules can change. If one day touches both, the stop loss counts.
- **Shorter list of limits** in the README. Notes about one feature are now in the Guide, beside it.
- **Financials moved up** on company pages, to just after Against the market.
- **Fixed:** an update could be refused if you had set a price alert or practised a rule, because its trial waited for prices from Yahoo. Now it only checks that MMI starts and can read what you saved.
- **Fixed:** Disney's operating income was the sum of its divisions, before head office costs and write-downs. For 2024, it is now $8.3 billion instead of $15.6 billion.
- **Fixed:** sales were only a part, or missing, at General Mills, BlackRock, Eaton, Xcel Energy, DTE, Duke, NextEra, American Water and Vertiv in some years.
- **Fixed:** free cash flow was far too high at American Electric Power and Consolidated Edison, because what they build was not counted.
- **Fixed:** equity did not fit the balance sheet in one year at a few companies, such as Occidental, and one year of Ciena appeared twice.

## v2.0.0

This version is about one question: are you on track? If you have v1.9 or older, download MMI.zip once more and start the new copy. It finds your trades and notes by itself.

- **Goals:** under Portfolio, then Goals, type an amount, a month and what you add. MMI takes that plan through every month of US markets and prices since 1926 and shows a poor, a middle and a good result, the worst one, and what adding more or waiting longer would change.
- **Will your money last?** Under Goals, type what you want to live on each month and for how many years. MMI takes it through every month of US markets and prices since 1926, and shows how often the money lasted, when it ran out from the hardest start, and what amount lasted from 90% of the starts and from all of them.
- **Your month in one message:** on the first day of each month, the bell says what your investments gained, what the same money in an S&P 500 fund would have done, your dividends and how your goals stand. It stays on your computer unless you choose, in Settings, to get it by Telegram or email too.
- **Goal check:** one line on Portfolio and Your year says whether each goal is ahead, on track or behind, and whether you have more or less than your plan expected by now.
- **After inflation:** a switch on Portfolio and Your year takes rising prices off your gains, so you see how much more you can really buy. The figures come from the US government, and are only asked for when you use it.
- **Spin-off help:** when a company you own split off a part of itself, such as GE Vernova from GE, MMI tells you which shares you should have received and adds them with one press. Your gain is right again, and the cost and the day of purchase go along for the sell check.
- **Fixed:** the number of shares was wrong for companies that merged their shares on the day of a spin-off, such as Honeywell in 2026.
- **Portfolio in eight clear parts:** Overview, Goals, Your year, Risk, Dividends, Buying, Selling and Trades. You see all of them from the start, and an empty part says what it will show and what it needs.
- **Regular purchases:** if you put the same amount into something every week or month, type it once. MMI fills in each purchase at that day's real closing price, leaves out the ones you already have, and asks you when the next one is due. It is under Portfolio, then Trades.
- **Sell or remove a stock:** a link beside each stock on the Overview. Write down a sale, with your shares and today's price filled in, or remove a stock you added by mistake. A backup is made first.
- **Less memory for What changed:** comparing the reports of a large bank took up to 1.3 GB, and MMI kept most of it afterwards. Now a helper reads one report at a time and gives its memory back, so MMI itself grows by less than 100 MB. The answer also comes in about half the time.
- **Fixed:** every part of Portfolio was marked as the chosen one, which also misled screen readers.
- **Fixed:** the count of reworded sentences could differ by one from one start of MMI to the next.
- **Update with one press:** when a new version is out, press Update. MMI backs up your data, checks the download, tries the new version on a copy of your data, and only then switches. If it does not start, MMI goes back by itself. This works from this version on, so download this one by hand once more. On Windows, it has only been tested on GitHub's computers.

## v1.9.0

- **What your funds cost:** under Portfolio, then Risk, see the yearly fee of each fund you own in dollars, what it could add up to over 10 and 20 years, and which of your funds hold mostly the same companies.
- **Where should new money go?** Under Portfolio, then Buying, choose the mix you want and type an amount. MMI shows how to split it to come closer without selling. It never suggests the mix.
- **Your year:** one page for each calendar year with your gain, what it came from, your dividends and your sales, next to the same money in an S&P 500 fund. Print it or save it as a PDF.
- **A note when a new version is out.** Once a day, MMI asks GitHub for the number of the newest version. Nothing about you is sent and nothing is installed by itself. You can turn it off in Settings, under Updates.
- **Smaller download:** about 130 MB instead of 300 MB, and MMI starts with less memory. The strategy tester now runs on MMI's own code, with the same results as before, and the list of companies is read directly.
- **Less memory and disk space:** opening many companies now takes about half the memory, because MMI reads only the page it needs from each SEC filing instead of everything sent with it.
- **Faster start.** While the US market is closed, MMI shows the prices it already saved instead of downloading the same ones again. The Market page opens in under half a second instead of five, and the portfolio in under two instead of four. The search box is ready sooner too.
- **A limit on saved files:** copies of SEC files now take 300 MB at most, and the oldest go first. Settings shows how much they take and can clear them. Your trades, notes and settings are never touched.
- **Fixes:** an auditor whose firm merged into another is no longer shown as having resigned, and a first start no longer stumbles over a locked file of the price library.
- **Intel Macs:** Start MMI now says that it needs a Mac with an Apple chip, instead of failing halfway.

## v1.8.0

- **Fed decisions:** the first line of Coming up says when the US central bank next decides on interest rates, and whether it last raised, cut or kept them. An optional reminder before each decision is off until you turn it on.
- **Big investors:** on the Market page, press one of ten well-known investors to see its largest holdings, what changed since the quarter before, and which of your own stocks it holds. The date of the report always shows.
- **Biggest holders:** each company page lists its five largest institutions, and whether they hold more or less than a quarter earlier.
- **Berkshire's B shares inside funds** now open the right page.
- **Just listed:** the Market page shows companies that joined the US market in the last three months, with their first price and the change since. Shell companies and funds are left out.
- **Licence:** MMI's own code is now under the MIT licence.
- **Fewer false warnings:** MMI no longer says that an auditor resigned when the company dismissed it, or when the audit firm closed or stopped auditing public companies.

## v1.7.0

- **One Practice page:** the strategy tester and the practice portfolio are together in the sidebar, apart from your real portfolio. Test an idea on the past, then practise it with pretend money. Old bookmarks still work.
- **Two rules for beginners:** test buying for the same amount every month, or waiting for a fall of a size you choose.
- **Practise a rule:** follow up to three rules from today, each with its own pretend money. A rule tells you when to buy or sell, and nothing is ordered until you agree. Your practice account stays as it is.
- **You, the rule and the S&P 500 on one chart:** what each $100 became. After three months it also says whether a rule goes as its past test would suggest. Before that, it says it is too early to judge.
- **Price alerts:** pick a stock and a price, and MMI tells you once when it gets there, even if the price was only touched for a minute or while your computer was off.
- **One list of notifications:** the bell at the top right holds your price alerts, your practice rules' signals, and news about companies you follow or own. Price alerts and rules also go to Telegram or email, if you set those up.
- **Search every ticker:** the tester's ticker box lists every US stock and fund, and finds them by name. Newly listed companies are now added every day.
- **A simpler tester:** the answer comes first, as one plain sentence and a chart. The tables are under Details.
- **What changed is where your companies are:** open it from your watchlist, your portfolio or a company's page. It no longer has its own place in the sidebar.

## v1.6.0

- **About 4,000 companies instead of 500:** the market map, filters and saved screens now cover every company listed in the US worth over $50 million. The S&P 500 is one press away, and screens you saved before stay about it.
- **Try it:** three graphs to play with on every company page. See what $1,000 would have become from any day in ten years, how often waiting longer paid off, and where each $1 of sales goes.
- **Everything together:** all you have, divided into stocks, funds, cash, crypto, gold and the rest, with a warning when one thing is a large part of your money.
- **Compare with the NASDAQ or the Dow** as well as the S&P 500.
- **More than stocks:** mutual funds, Bitcoin, Ether and gold are valued every day like your shares.
- **Cash and other things:** type in cash, bonds, a home or anything else for each account. Each is marked as your own figure with its date, and stays out of your returns.
- **Import from Excel** as well as CSV. The file is read on your computer, and you tick what to add before anything is saved.
- **Possible mistakes are shown:** a trade much like one you already have, a day the market was closed, a price far from the market's, or a sale without its purchase. One stock with missing purchases no longer stops the rest of the file.
- **Several accounts:** keep each broker, retirement account or family member apart, and see one, one person's, or everything together. Shares can move between accounts without counting as a sale.
- **The sell check** counts the oldest shares of each account by itself, and knows that retirement accounts are taxed differently.
- **Backups by themselves:** MMI copies your trades, notes, practice portfolio, watchlist and saved screens every day it runs, and before anything is imported, deleted or restored. Put one back in Settings, or save one to a USB drive.
- **Private files:** other accounts on the same computer can no longer open your data, and other websites open in your browser cannot change it.
- **Privacy in Settings:** what stays on your computer, and everything that is sent out.

## v1.5.0

- **Start with a double-click:** download MMI.zip from the release, unzip it and open Start MMI, on a Mac or Windows. There is nothing else to install and no command to type. Trades and notes are kept outside the folder, so they survive an update.
- **Outlook:** bullish, about average or bearish over five years, as an estimate you can change. It shows its range, how sure it is, what speaks for and against it, and what could go wrong.
- **What moves this stock:** whether oil, interest rates or the dollar have really moved it over ten years, once the market's own move is taken out.
- **What if it falls?** Your own shares in the falls of 2008, 2020 and 2022.
- **Dividend calendar:** what your shares should pay you over the next year, with announced payments told apart from expected ones.
- **Sell check:** your gain, how long you have held the shares, the dates coming up and your own reason, before you sell.
- **Guide:** a searchable handbook in the sidebar, with contents and an index, for every part of the app and the basics of investing. It prints as a PDF. A small ? beside each section opens the part that explains it, and Settings can hide them.
- **Dips in proportion:** under the price chart, how often the share has fallen this far in five years, and how long it took to come back.
- **SEC contact in Settings:** add your name and email in the app, not in a file.
- **Portfolio in five parts:** overview, risk, dividends, selling and trades, so that each fits on a screen.
- **Clear marks:** estimates and pretend money are marked everywhere they appear.
- **A new website:** a map of 48 large US companies, sized by sales and coloured by how sales or profit changed, and a page for each with real SEC data. It has no share prices, and loads nothing from other services.
- **Practice portfolio:** trade US stocks and funds with pretend money at real prices. Market orders get the next real price, orders with your own limit wait for it, and orders placed while the market is closed get the next opening price. It counts dividends, splits and cash, and compares you with the same money in an S&P 500 fund. Nothing reaches a broker.
- **Is that normal?** Company pages put the headline numbers in proportion: whether the price to earnings is high or low next to the company's own past five years and similar companies, how far the price usually moves in a day, and its place by value in the S&P 500.
- **Dividends:** what $1,000 of shares pays in a year, ten years of payments, how long the company has raised them, every cut, and whether it can afford them.
- **What you really own:** the portfolio opens up your funds and adds the companies inside them to the shares you own directly.
- **Save a copy** of your trades as a CSV file, which the app can read back.
- **Funds in the search:** find about 5,800 exchange-traded funds by name or ticker.
- **Fund pages** leave out what only companies have, such as accounts and insider buying, instead of showing an error.
- **Fixed:** AT&T's dividends from before its 2022 spin-off were counted about a third too high in portfolios.
- **Fixed:** share counts and earnings per share from before a spin-off were scaled as if it were a stock split, at companies such as AT&T, GE, Pfizer, Merck, IBM and 3M.
- **Fixed:** shares bought today no longer count the day's whole price move as your gain, only the part after you bought.
- **Fixed:** the price to earnings of foreign companies that report in another currency, such as TSMC, was far too low. It is now left blank.
- **Changed:** past price to earnings figures use the last four quarters, not the last full year, so they match the figure at the top of the page.

## v1.4.0

- **Warning signs:** company pages list five serious events from SEC filings, each with its date, the company's own words and a link: past results withdrawn, a late report, a stock exchange problem, an auditor resigning, and an auditor's doubt that the company can stay in business. A late report is marked once it arrives.
- **Warning alerts** by Telegram or email, and in "Since you last looked", for companies you follow or own.
- **Better price chart:** adds the last day, 5 days, 1 month and the year so far. The line is blue above the starting price and orange below it, with a dashed line at the start and the latest price on the axis.
- **Against the S&P 500:** company pages compare the stock's return with the market's over this year, 1, 3 and 5 years.
- **Profit against forecasts:** the last eight results next to what analysts expected, and the forecast for the next one.
- **Watchlist charts:** a small chart of the past month beside each stock.
- **Better filters:** they now sit above the map with the number of matches beside them. Each opens finer steps that show how many companies they leave, and takes your own range. You can choose several sectors. If nothing matches, a message says so and offers the filter to remove. Results are instant.
- **Less scrolling:** smaller headings and tighter spacing on every page. The market map fits the window, and a company's price chart shows without scrolling, on phones too.
- **Clearer company descriptions:** one sentence and a few facts, such as the year it was founded, where it is based and how many people work there. The rest is sorted into products, divisions, brands, customers and places, and opens with a click.
- **Exchange:** company pages say whether a stock is listed on Nasdaq, the NYSE or elsewhere.
- **Results dates** link straight to the stock's page on Yahoo Finance, where they come from.
- **Clock:** the time at the top right of every page. In Settings, show up to four places by city, state or country, name them, and choose 12 or 24 hours, seconds and the date, or turn it off. Stock times stay on New York time.
- **Loading:** the market, company, watchlist and portfolio pages show their shape while prices load, instead of an empty panel.
- **Simpler market map:** the dark panel behind it is gone, so it lines up with the rest of the page. The text at the bottom of every page is down to one line.
- **Fixed:** a company that chose to move to another stock exchange, or left one in a merger, is no longer described as having received a delisting notice.
- **Fixed:** notices that a report will be late were missing from filings and alerts.

## v1.3.0

- **Insider buying:** company pages show when executives and directors bought shares, with a mark on the price chart and a link to each SEC filing. Awards, gifts and tax sales are filtered out.
- **Insider alerts** by Telegram or email, for companies you follow or own: one purchase of $100,000 or more, or three insiders buying within 30 days.
- **Since you last looked:** the watchlist opens with one list of everything new since your last visit.
- **After earnings:** how a stock moved the day after its last eight results and over the month that followed, next to the S&P 500.
- **Coming up:** results due in the next 30 days from companies you follow or own, each marked Confirmed or Expected. Company pages show the next date too.
- **Reminders before results,** off until you turn them on: one Telegram or email message on the last trading day before a company you own reports, with your own reasons if you choose.
- **Settings:** a colour wheel, ready-made themes and your own, backgrounds, spacing, text size, corners, animation, contrast and colours for falls and rises. Every accent is adjusted to stay readable in light and dark.
- **A sidebar that folds** down to icons, with search and names still at hand. It can sit on the right.
- **Why Monarch:** a short page on where the name comes from, linked at the bottom of every page.
- **Fixed:** you no longer get messages about your reasons for a stock you have sold, unless you follow it.

## v1.2.0

- **New design:** the market map is drawn like a monarch's wing. Orange fell, blue rose, and the rest of the app stays quiet so that colour always means data. Works on phones and in dark mode.
- **More from the map:** colour it by today's change or by distance from the 50-day or 200-day average, and choose a sector's name to see only that one.
- **Easier to get around:** press ⌘K (or Ctrl K) to find companies and pages, with the ones you opened lately. Long pages show which section you are in and let you jump.
- **Light and dark switch.** Until you use it, the app follows your computer.
- **Drop your broker's file** straight onto the portfolio page.
- **The day at a glance:** how many stocks rose and fell, and the biggest moves.
- **Fixed:** changing a filter no longer shows the previous filter's count while the new one loads, and pressing Enter quickly in the search no longer opens a match for what you had typed before.
- **Portfolio:** import trades from a CSV file or add them by hand. Shows your yearly return with dividends and fees, the same money in an S&P 500 fund, and how spread out your holdings are.
- **Your reasons:** write why you own a stock and what would prove you wrong. The app checks each new report and the price, and can alert you.
- **What changed, improved:** the latest quarter's numbers against a year before, management's discussion, legal notes that sections only point to, and serious subjects first.
- **Faster:** reports of companies you follow are compared in advance.
- **Safer:** the app only answers requests addressed to this computer, so other websites cannot read your portfolio.

## v1.1.0

- **What changed:** compares a company's latest annual and quarterly reports with the ones before, and highlights new, removed and reworded sentences.
- **Reasons beside big moves:** SEC filings, headlines, and how the market and sector did that day.
- **Alerts by Telegram or email**, sent once each, including when the app is closed.
- **More reliable data:** saved copies when a source fails, an optional backup price source, the time of every price, and a data status page.

## v1.0.0

The first release.

- **Market map and screener** for the S&P 500, with saved screens that show which companies joined or left.
- **Company pages** with up to ten years of financials. Each number links to the SEC filing it came from.
- **Compare** up to five companies side by side.
- **Watchlist** that flags big price moves, with browser notifications while the app is open.
- **Strategy tester** that chooses settings on past years, then tests them on later ones, after fees.
- **Website** with real SEC financials.
