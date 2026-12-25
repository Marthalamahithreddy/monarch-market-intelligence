/**
 * The guide, and the short explanations behind every "?" in the app.
 *
 * Whoever adds or changes a feature changes its entry here. backend/tests/test_guide.py fails if a page or section of
 * the app is missing from `covers`, or if the version below is not the app's.
 */
export const GUIDE_VERSION = "1.9.0";

/** Where the figures of a feature come from. The page Real, estimated and pretend explains each. */
export type Kind = "real" | "estimate" | "practice";
export type Entry = {
  id: string;
  title: string;
  /** One or two sentences. Also shown on its own, beside the feature. */
  short: string;
  why?: string;
  /** How to use it, step by step */
  how?: string[];
  /** How to understand what it shows */
  read?: string[];
  kind?: Kind;
  /** Other words people may look for. They are in the index too. */
  words?: string[];
  /** Names of the sections, pages or views it explains */
  covers?: string[];
  open?: { to: string; label: string };
};
export type Chapter = { id: string; title: string; about: string; entries: Entry[] };

export const CHAPTERS: Chapter[] = [
  {
    id: "start",
    title: "Start here",
    about: "What a new investor needs to know, in the order that makes most sense. Each part takes a minute.",
    entries: [
      {
        id: "share",
        title: "What a share is",
        short: "A share is a small part of a company. If the company earns more over the years, your part is usually worth more.",
        why: "It is easy to forget behind the moving numbers. You are not buying a line on a chart. You are buying a part of a business that sells things and makes a profit or a loss.",
        read: [
          "The price is what other people will pay for a share right now.",
          "A $20 share is not cheaper than a $500 one. What counts is what you get for it: how much profit stands behind each share.",
        ],
        words: ["stock", "equity", "ownership"],
      },
      {
        id: "why-prices-move",
        title: "Why prices move",
        short: "Over days, prices move on news, mood and the whole market. Over many years, they mostly follow the company's profit.",
        why: "Most daily moves mean nothing for a company's future. Knowing that makes it easier to do nothing.",
        read: [
          "A stock can fall on good results, because people had hoped for even better ones.",
          "On most days, a large part of a stock's move is simply the whole market moving.",
          "Nobody knows what a price will do tomorrow, and that includes this app.",
        ],
        words: ["volatility", "news"],
        open: { to: "/", label: "See what the market did today" },
      },
      {
        id: "trend",
        title: "Trends",
        short: "A trend is the direction a price has moved lately. It describes the past and is a poor guide to what comes next.",
        why: "Many sites call a stock bullish because its price has risen. MMI tested this on about 500 companies over 15 years. Stocks with rising prices beat the S&P 500 over the next year 50% of the time, and those with falling prices 51% of the time.",
        read: [
          "Above its 200-day average: the price has mostly risen for some months. Below: it has mostly fallen.",
          "That test used companies that are in the index today, which flatters stocks that fell and recovered. Even so, a trend was no advantage.",
        ],
        words: ["moving average", "200-day average", "50-day average", "uptrend", "downtrend", "momentum"],
      },
      {
        id: "dip",
        title: "Dips and crashes",
        short: "A dip is a fall from a recent high. The whole market falls 10% in about half of all years, and 20% or more every few years.",
        why: "People lose the most by selling at the bottom. If you know beforehand that falls are normal, you are more likely to sit through one.",
        read: [
          "Under the price chart, a second chart shows how far the price is below its highest close.",
          "The line below it says how often this stock has been that far down in five years, and how long it took to get back.",
          "The US market has always recovered so far. It took about five years after 2007, and far longer after 1929. A single company may never recover.",
          "A lower price is only a bargain if the business is as good as before. Look at what changed in its reports first.",
        ],
        words: ["drawdown", "crash", "correction", "bear market", "buy the dip", "drop"],
      },
      {
        id: "risk",
        title: "Risk",
        short: "Risk is the chance of losing money you need. It grows with how much is in one place and how soon you need it back.",
        why: "You cannot choose your return, but you can choose your risk.",
        read: [
          "Money you need within about five years does not belong in stocks. It may be down on the day you need it.",
          "One company can go to zero. Hundreds of companies at once never have.",
          "The Risk view of your portfolio shows what 2008, 2020 and 2022 would have done to the shares you own.",
        ],
        words: ["loss", "safety"],
        open: { to: "/portfolio?view=risk", label: "See your own risk" },
      },
      {
        id: "spreading",
        title: "Spreading your money",
        short: "Owning many companies in different businesses means that no single one can ruin you. It is also called diversification.",
        why: "It lowers your risk a great deal without lowering what you should expect to earn by the same amount.",
        read: [
          "One stock above a fifth of your money is a lot. If it halves, a tenth of everything is gone.",
          "Ten technology companies are not well spread. They tend to fall together.",
          "A fund of the whole market is the simplest way to own hundreds of companies.",
        ],
        words: ["diversification", "concentration", "allocation"],
      },
      {
        id: "fund",
        title: "Funds and index funds",
        short: "A fund holds many companies, and one share of it owns a little of each. An index fund holds a whole list, such as the S&P 500.",
        why: "Most people who pick stocks, professionals included, earn less than an index fund over many years. That is why MMI compares you with one.",
        read: [
          "The S&P 500 is about 500 of the largest US companies. Funds that follow it include VOO, SPY and IVV.",
          "Look at a fund's yearly cost. Large index funds charge less than 0.1% a year.",
          "Funds that trade like stocks are called exchange-traded funds or ETFs. Mutual funds are priced once a day. Your portfolio can hold both.",
        ],
        words: ["ETF", "index fund", "S&P 500", "VOO", "SPY", "mutual fund"],
      },
      {
        id: "first-look",
        title: "How to look at a company",
        short: "Read a company page from top to bottom, and ask five questions on the way.",
        how: [
          "What does it do? If you cannot explain how it makes money, stop there. See About, at the bottom of the page.",
          "Is it growing? Look at revenue and free cash flow in Financials.",
          "Is it in trouble? Look at Warning signs, and at how debt has changed.",
          "Is the price high? Look at Price to earnings and at Outlook.",
          "What would prove you wrong? Write it down under Your reason, before you buy.",
        ],
        words: ["checklist", "research", "analysis"],
        open: { to: "/company/KO", label: "Try it with Coca-Cola" },
      },
      {
        id: "buy-sell",
        title: "Deciding to buy or sell",
        short: "Decide on the business, not on the last week's price. Write your reason down before you buy, and read it again before you sell.",
        why: "Buying after a rise because others got rich, and selling after a fall because it hurts, are the two most expensive habits there are.",
        read: [
          "Good reasons to sell: your reason to own it turned out wrong, it has grown to too large a part of your money, or you need the money.",
          "Poor reasons to sell: it fell, it rose, or a headline scared you.",
          "Try an idea in the practice portfolio first. It costs nothing.",
        ],
        words: ["mistakes", "timing", "emotions"],
        open: { to: "/practice", label: "Practise first" },
      },
      {
        id: "costs-tax",
        title: "Costs and tax",
        short: "Fees and tax come out of your return every time you trade. Trading less is the easiest way to pay less.",
        read: [
          "In the US, gains on shares held for more than a year are usually taxed less than those held for a shorter time.",
          "A loss can lower your tax, but usually not if you buy the same stock again within 30 days before or after selling.",
          "MMI knows only the general US rules. For your own case, ask a tax adviser.",
        ],
        words: ["fees", "capital gains", "long-term", "short-term", "wash sale", "commission"],
      },
    ],
  },
  {
    id: "market",
    title: "Market",
    about: "The US market on one page, and the way to find companies in it.",
    entries: [
      {
        id: "market-map",
        title: "Market map",
        short: "The US market with a company as each tile. A larger tile is a larger company. Blue rose, orange fell, and a stronger colour is a bigger move.",
        why: "It shows in one look whether everything moved or only a few companies.",
        how: [
          "Choose All US for about 4,000 companies, or S&P 500 for the 500 or so best-known large ones.",
          "Press a tile to open that company.",
          "Press a sector's name to see only that sector.",
          "Switch the colours between today's change and the distance from the 50-day or 200-day average.",
        ],
        read: [
          "If nearly every tile has the same colour, your stock's move probably had little to do with the company itself.",
          "All US means companies listed on a US exchange and worth over $50 million. Some are foreign, such as Toyota. Funds, preferred shares and empty companies that only hold money are left out.",
          "The map draws the 500 largest that match, so that it stays readable. The table has them all.",
          "Prices of small companies jump more, and some do not trade every day.",
        ],
        kind: "real",
        words: ["heatmap", "sector", "treemap"],
        covers: ["Market", "MarketMap"],
        open: { to: "/", label: "Open the market" },
      },
      {
        id: "screener",
        title: "Filters and saved screens",
        short: "Filters narrow about 4,000 companies down to the ones you want, by size, price to earnings, moves and more.",
        how: [
          "Press a filter above the map and choose a step, or type your own range.",
          "Combine as many as you like. If nothing is left, the app names the filter to drop.",
          "Save the filters as a screen. The app checks it every 15 minutes while it is running, and shows who joined or left.",
        ],
        read: [
          "Company value and Price to earnings are explained under Words.",
          "vs 50-day and vs 200-day: how far the price is above or below its average of those days.",
          "Momentum: the 14-day RSI, from 0 to 100. Above 70 the price has risen fast, below 30 it has fallen fast.",
          "Volume: today's trading next to a usual day. Below high: how far under the highest price of the past year.",
        ],
        kind: "real",
        words: ["screener", "RSI", "volume", "momentum", "filter", "saved screen"],
        covers: ["FilterBar"],
        open: { to: "/", label: "Open the filters" },
      },
      {
        id: "big-investors",
        title: "Big investors",
        short: "What ten well-known investors, such as Warren Buffett's Berkshire Hathaway, held at the end of the last quarter, and what changed.",
        why: "It is a good way to find companies to read about. It is not a reason to buy one.",
        how: ["On the Market page, press an investor's name below the map.", "Press a company in the table to open its page."],
        read: [
          "Large investors must report four times a year, up to 45 days after the quarter ends. They may have sold since.",
          "Part of the total: how much of the reported money is in that one stock.",
          "Shares: how many more or fewer they held than in the report before. New means that the last report did not list it.",
          "Also in your portfolio: stocks you own too. This is worked out on your computer.",
          "Not included: cash, bonds, options, bets on falling prices and most foreign listings. So you see only a part of what they do.",
        ],
        kind: "real",
        words: ["Buffett", "Berkshire", "hedge fund", "13F", "Druckenmiller", "Cathie Wood", "ARK", "famous investors"],
        covers: ["BigInvestors"],
        open: { to: "/", label: "Open the market" },
      },
      {
        id: "just-listed",
        title: "Just listed",
        short: "Companies that joined the US stock market in the last three months, with their first price and how the share has done since.",
        how: ["On the Market page, find Just listed below Big investors. It hides while you use filters.", "Press a date to read the company's own prospectus."],
        read: [
          "First price: what chosen buyers paid the evening before trading began. Most people can only buy once it trades, often at another price.",
          "No first price: the company sold no new shares, and only let existing ones trade.",
          "Shares sold for: what the whole first sale cost. The money can go to the company, to earlier owners, or to both.",
          "Early owners often may not sell for about six months. When that ends, many shares can reach the market at once.",
          "Left out: funds, companies that were already traded, and shell companies, which have no business and exist only to buy one.",
        ],
        kind: "real",
        words: ["IPO", "initial public offering", "new companies", "SPAC", "shell company", "prospectus", "went public"],
        covers: ["JustListed"],
        open: { to: "/", label: "Open the market" },
      },
    ],
  },
  {
    id: "company",
    title: "Company page",
    about: "Everything about one company, from its price today to ten years of its accounts.",
    entries: [
      {
        id: "price-chart",
        title: "Price chart",
        short: "The share price from the last day to five years. The line is blue above the price at the start, and orange below it.",
        how: ["Choose a range above the chart.", "Move over the chart to read the price on any day."],
        read: [
          "A longer range tells you more about a company. A single day tells you almost nothing.",
          "The second chart shows how far the price was below its highest close until then.",
          "Marks on the line show days on which the company's own leaders bought shares.",
          "Beside the price, a small text says how large a move is usual for this stock in a day.",
        ],
        kind: "real",
        words: ["chart", "range", "graph"],
        covers: ["Price", "Company"],
        open: { to: "/company/AAPL", label: "Open Apple" },
      },
      {
        id: "warning-signs",
        title: "Warning signs",
        short: "Five serious events that companies must report to the regulator, such as past results that were wrong or an auditor who quit.",
        why: "These are rare, and they often come before large losses. They are easy to miss inside long filings.",
        read: [
          "Each shows its date, the company's own words and a link to the filing.",
          "The five are: past results withdrawn, a late report, a stock exchange problem, an auditor resigning, and an auditor's doubt that the company can stay in business.",
          "No signs does not mean that a stock is safe. The rules that find them can miss one.",
        ],
        kind: "real",
        words: ["auditor", "restatement", "delisting", "late filing", "going concern", "red flag"],
        covers: ["Warning signs"],
      },
      {
        id: "outlook",
        title: "Outlook: bullish or bearish",
        short: "An estimate of what the share could return a year over five years. Bullish means more than the S&P 500 has usually returned. Bearish means less than a government bond pays.",
        why: "Everyone has an opinion on where a stock is going. This one shows the two numbers it rests on, so you can disagree with it.",
        how: [
          "Read the sentence: if profit grows by so much, and people pay so many times that profit in five years, this is the return.",
          "Change either number to what you believe. The answer changes at once and is kept for that company in this browser.",
          "Read what speaks for it, what speaks against it, and what could go wrong.",
        ],
        read: [
          "The bar matters more than the number. It shows what happens if the guesses are somewhat off, and it is wide.",
          "Confidence is low or medium, never high. The page says why it is low.",
          "MMI's own growth figure is pulled towards 6% a year, because fast growth seldom lasts.",
          "The price trend is shown but does not count. See Trends.",
          "There is no outlook for funds, or without a steady profit. For property companies, profit is the wrong yardstick.",
        ],
        kind: "estimate",
        words: ["bullish", "bearish", "forecast", "price target", "prediction", "confidence", "valuation", "bull", "bear"],
        covers: ["Outlook"],
        open: { to: "/company/MSFT", label: "See Microsoft's" },
      },
      {
        id: "against-market",
        title: "Against the S&P 500",
        short: "What the stock returned next to an S&P 500 fund, over this year and over 1, 3 and 5 years, with dividends.",
        why: "A stock that gained 40% sounds good until you see that the market gained 60%.",
        read: ["If a stock has not beaten the fund over five years, ask what will be different from now on."],
        kind: "real",
        words: ["return", "benchmark", "performance"],
        covers: ["Against the market"],
      },
      {
        id: "try-it",
        title: "Try it",
        short: "Three graphs to play with: what an investment would have become, whether waiting helped, and where each dollar of sales goes.",
        why: "Moving a slider yourself teaches more than reading a number.",
        how: [
          "If you had invested: drag to a day, or press a button, and type your own amount.",
          "Does waiting help: drag from 1 day to 5 years, and watch the dots move from orange to blue, or not.",
          "Where $1 goes: drag through the years to see whether more or less is left as profit.",
        ],
        read: [
          "The orange point is the lowest your money would have been. Ask yourself whether you would have sold there.",
          "The luckiest and unluckiest days are at least a year ago. Nobody can know them in advance.",
          "Each dot is one in 100 of the days you could have bought. Blue made money, orange lost it.",
          "Waiting looks safer here than it is. The last ten years were mostly good ones, and they leave out the crash of 2008.",
          "Each penny is one cent of a dollar of sales. Pennies beyond the first hundred are a loss.",
          "Banks and insurers have no penny graph, because they earn from money itself. Funds have none either.",
        ],
        kind: "real",
        words: ["what if", "invest", "$1,000", "holding", "patience", "luck", "profit", "costs", "margin", "interactive"],
        covers: ["Try it"],
        open: { to: "/company/AAPL", label: "Try it with Apple" },
      },
      {
        id: "drivers",
        title: "What moves this stock",
        short: "Whether the stock has moved with the whole market, oil, interest rates or the dollar over the past ten years.",
        why: "News about oil or interest rates matters a lot to some companies and not at all to others.",
        read: [
          "The bars count big weeks. \"It rose in 56 of 71 weeks\" is a strong habit. About half would be chance.",
          "For oil, interest rates and the dollar, the market's own move is taken out first.",
          "No clear link is a common and honest answer. A link must be strong, hold in both halves of the ten years, and show in most of the big weeks. In 1,500 made-up stocks, this found 5 false links in 4,500 chances.",
          "A link can fade when a company changes, and does not prove a cause.",
        ],
        kind: "real",
        words: ["oil", "interest rates", "dollar", "beta", "correlation", "sensitivity"],
        covers: ["What moves it"],
        open: { to: "/company/XOM", label: "See ExxonMobil's" },
      },
      {
        id: "after-earnings",
        title: "After earnings",
        short: "Four times a year a company reports its results. This shows the next date, and how the price moved after the last eight.",
        why: "Prices often jump on results. If a stock usually moves 8% that day, you should know before you own it.",
        read: [
          "The chart sets the profit per share next to what analysts had expected.",
          "A date is marked confirmed only if it passes several checks. Otherwise it is expected, and may change.",
          "Past moves do not tell you the direction of the next one.",
        ],
        kind: "real",
        words: ["earnings", "results", "quarter", "analysts", "expected", "confirmed"],
        covers: ["After earnings"],
      },
      {
        id: "dividends",
        title: "Dividends",
        short: "A dividend is cash that a company pays its owners, often every three months. Here you see how much, for how long, and whether it can afford it.",
        why: "Dividends are a real part of your return. A very high one is often a warning that people expect a cut.",
        read: [
          "Share of the price, a year: also called the yield. 3% means $30 a year on $1,000.",
          "Takes up: how much of its spare cash the dividend uses. Above 100% it cannot go on for long.",
          "You must own the shares before the date shown to get the next payment. The price usually drops by about the dividend that day.",
        ],
        kind: "real",
        words: ["yield", "payout", "ex-dividend date", "income", "payout ratio"],
        covers: ["Dividends"],
        open: { to: "/company/KO", label: "See Coca-Cola's" },
      },
      {
        id: "insiders",
        title: "Insider buying",
        short: "When a company's own executives and directors bought its shares with their own money, legally and in public.",
        why: "People sell for many reasons, but they mostly buy for one: they think the price will rise.",
        read: [
          "Several people buying at about the same time says more than one small purchase.",
          "Share awards, gifts and automatic trades are left out.",
          "Shares often fall after insiders buy. It is a hint and not a signal.",
        ],
        kind: "real",
        words: ["insider trading", "executives", "directors", "Form 4"],
        covers: ["Insider buying"],
      },
      {
        id: "holders",
        title: "Biggest holders",
        short: "The five largest institutions that hold a company, how much of it they hold, and whether they held more or less than a quarter earlier.",
        read: [
          "BlackRock, Vanguard and State Street are on most lists, because their index funds hold nearly every company. That says little about this one.",
          "A holder that runs its own choice of stocks, such as Berkshire Hathaway, says more.",
          "The list is up to four and a half months old by the time the next one comes out. Its date is below the table.",
        ],
        kind: "real",
        words: ["institutions", "shareholders", "owners", "BlackRock", "Vanguard", "who owns"],
        covers: ["Biggest holders"],
        open: { to: "/company/KO", label: "See Coca-Cola's" },
      },
      {
        id: "financials",
        title: "Financials",
        short: "Up to ten years of a company's accounts. Each number links to the official filing that it comes from.",
        why: "Prices are opinions. These are the closest thing to facts about a company.",
        read: [
          "Revenue: everything it sold. It should grow over the years.",
          "Margins: how much of each dollar sold is left as profit. Steady or rising is good.",
          "Free cash flow: cash left after running and investing in the business. Profit without cash is suspicious.",
          "Share count: if it falls, your part of the company grows. If it rises, your part shrinks.",
          "Latest quarter: the last three months next to the same months a year earlier.",
        ],
        kind: "real",
        words: ["revenue", "sales", "profit", "margin", "free cash flow", "debt", "shares", "income statement", "balance sheet"],
        covers: ["Financials", "Latest quarter", "Sales and profit"],
      },
      {
        id: "valuation",
        title: "What investors paid for it",
        short: "How many times its profit, and its sales, people have paid for the company over five years.",
        why: "It shows whether today's price is high or low for this company, not only in dollars.",
        read: [
          "If the line rises while profit stays the same, people have simply become more hopeful.",
          "Each point uses only reports that were already out on that day.",
        ],
        kind: "real",
        words: ["valuation", "EV/sales", "multiple"],
        covers: ["Valuation"],
      },
      {
        id: "filings",
        title: "Recent filings, headlines and About",
        short: "The company's latest official documents, news about it, and a plain description of what it does.",
        read: [
          "Form 10-K is the yearly report, 10-Q the quarterly one, and 8-K an important event in between.",
          "Headlines come from Yahoo Finance and are chosen by it, not by MMI.",
        ],
        kind: "real",
        words: ["SEC", "10-K", "10-Q", "8-K", "news", "description"],
        covers: ["Filings", "Headlines", "About"],
      },
      {
        id: "your-reason",
        title: "Your reason",
        short: "Write down why you own a stock and what would prove you wrong. MMI checks that against every new report.",
        why: "Without a written reason, it is easy to change the story after the price has moved.",
        how: [
          "Say in a sentence or two why you own it.",
          "Add conditions, such as \"debt grows more than 50% in a year\" or \"price falls below $80\".",
          "Look at the marks: True now means that one of them has happened.",
        ],
        read: ["A condition that comes true is a reason to look again. It does not mean that you must sell."],
        kind: "real",
        words: ["journal", "notes", "thesis", "conditions"],
        covers: ["Your reason"],
      },
    ],
  },
  {
    id: "watch",
    title: "Watchlist and news",
    about: "Follow companies without owning them, and hear about what matters.",
    entries: [
      {
        id: "watchlist",
        title: "Watchlist",
        short: "The stocks you follow, with their price, their past month, and a mark on any big move.",
        how: [
          "Type a name or ticker to add a stock. You can also press Watch on its page.",
          "Choose what counts as a big move, from 2% to 10%.",
          "Turn on notifications to hear about big moves while the page is open.",
        ],
        read: ["For each big move, the last table shows what else happened that day. It does not say that one caused the other."],
        kind: "real",
        words: ["follow", "alerts", "notifications", "big move"],
        covers: ["Watchlist"],
        open: { to: "/watchlist", label: "Open your watchlist" },
      },
      {
        id: "since-last-look",
        title: "Since you last looked",
        short: "One short list of what is new at the companies you follow or own since your last visit.",
        read: [
          "It holds reports, results, insider purchases, warning signs, big moves, and reasons of yours that turned out wrong.",
          "Coming up, below it, lists the results due in the next 30 days.",
          "Its Fed line shows when the US central bank next decides on interest rates, and what it decided last time. Higher rates make borrowing dearer, which can weigh on stock prices, so many prices move that day.",
          "The Fed's date is marked expected until the meeting before it has confirmed it. MMI never guesses what the Fed will do.",
        ],
        kind: "real",
        words: ["news", "coming up", "calendar", "Fed", "Federal Reserve", "interest rates", "FOMC"],
        covers: ["SinceLastLook", "ComingUp"],
        open: { to: "/watchlist", label: "See what is new" },
      },
      {
        id: "price-alerts",
        title: "Price alerts and notifications",
        short: "Pick a stock and a price, and MMI tells you once when it gets there. One list keeps everything MMI told you.",
        how: [
          "Press the bell at the top right, or Set a price alert on a company's page.",
          "Choose the stock, type a price and press Set alert. Whether it must rise or fall follows from the price now.",
          "Press Turn on notifications to see your alerts on the screen while MMI is open in your browser.",
        ],
        read: [
          "The number on the bell counts what is new. Opening the list marks it as read.",
          "The list also holds big moves, filings, warning signs and insider purchases at companies you follow or own, and practice rules that want an answer.",
          "MMI looks every 3 minutes while it runs. It also notices a price that was touched while your computer was off, once you start it again.",
          "An alert says once that the price was reached, and is then gone from the waiting ones. It never buys or sells.",
          "You can have 50 alerts waiting at once. The list keeps 90 days.",
        ],
        kind: "real",
        words: ["bell", "notify", "target price", "notification", "reaches", "falls to", "rises to"],
        covers: ["Alerts", "Notifications"],
        open: { to: "/alerts", label: "Set a price alert" },
      },
      {
        id: "alerts",
        title: "Alerts by Telegram or email",
        short: "The same messages as in your list of notifications, sent even when no page is open.",
        how: [
          "Set up Telegram or email as the README describes. This is done once, on the computer that runs MMI.",
          "In Settings, under Reminders, choose whether to be told on the last trading day before a company you own reports, or before the Fed decides on interest rates.",
        ],
        kind: "real",
        words: ["Telegram", "email", "reminder", "message"],
        covers: ["Reminders"],
        open: { to: "/settings", label: "Open Settings" },
      },
    ],
  },
  {
    id: "portfolio",
    title: "Portfolio",
    about: "The shares you really own. MMI reads your trades and never places one.",
    entries: [
      {
        id: "add-trades",
        title: "Adding your trades",
        short: "Type in what you bought and sold, or drop in the Excel or CSV file that your broker lets you download.",
        how: [
          "Open Portfolio, then Trades.",
          "For a file: choose the account, look through the trades and untick any you do not want. Nothing is saved before you press Add.",
          "Trades you already have are not ticked, so you can import a newer file from the same broker again and again.",
          "Press Save a copy now and then. The file can be read back in.",
        ],
        read: [
          "Please check lists trades that may be wrong: much like one you saved, on a day the market was closed, or far from that day's price.",
          "If a sale has no purchase before it, that stock is not ticked. Add its earlier purchases, or leave it out.",
          "It covers US stocks and funds, mutual funds, Bitcoin, Ether and gold, in dollars. Options and tax are left out.",
          "For Bitcoin, Ether and gold, choose them under What. BTC and ETH typed as a ticker are two funds with those names.",
          "Gold is counted in ounces, at the price of its main US futures contract. A dealer pays a little less for coins and bars.",
        ],
        kind: "real",
        words: ["import", "Excel", "xlsx", "duplicate", "CSV", "broker", "export", "backup", "save a copy"],
        covers: ["trades"],
        open: { to: "/portfolio?view=trades", label: "Add trades" },
      },
      {
        id: "other-things",
        title: "Cash and other things",
        short: "Cash, bonds, a home and anything else without a price MMI can look up. You type in what it is worth.",
        how: [
          "Open Portfolio, then Trades. Under Cash and other things, add it with its value.",
          "Press Update when the figure changes.",
        ],
        read: [
          "Each is your own figure, shown with its date. After three months it is marked old.",
          "They are added to what you have in all, but not to your gain, the chart or the comparison with a fund.",
          "Money-market funds, such as SPAXX or VMFXX, count as cash. For a home, you may want to take off what you still owe.",
        ],
        kind: "real",
        words: ["cash", "savings", "bonds", "property", "house", "money-market fund", "Bitcoin", "gold", "net worth"],
        open: { to: "/portfolio?view=trades", label: "Add them" },
      },
      {
        id: "accounts",
        title: "Several accounts",
        short: "Keep each broker, retirement account or family member apart, and still see everything together.",
        how: [
          "Open Portfolio, then Trades. Under Accounts, add one and say whose it is, if not yours.",
          "Choose the account when you add a trade, a file or cash.",
          "At the top of the page, choose everything, one person or one account.",
          "If a broker moved shares, use Move shares to another account. Do not enter a sale.",
        ],
        read: [
          "Moved shares keep their purchase date, cost and dividends, and take them to the new account. So an account's past can include shares from before they arrived.",
          "The accounts add up to the total.",
          "Only an empty account can be deleted. This is a view on your own computer: nobody you add gets access.",
        ],
        kind: "real",
        words: ["family", "household", "broker", "retirement", "IRA", "401(k)", "transfer", "move shares"],
        open: { to: "/portfolio?view=trades", label: "Set up accounts" },
      },
      {
        id: "overview",
        title: "Portfolio overview",
        short: "What your shares are worth, what you gained, and what the same money would be worth in a fund that follows the market.",
        why: "It answers the question that brokers rarely do: was picking stocks worth it?",
        read: [
          "Ahead or behind compares you with a fund that got the same payments on the same days.",
          "Under Compare with, choose the S&P 500 (500 large US companies), the NASDAQ (its 100 largest, mostly technology) or the Dow (30 well-known ones). The funds are SPY, QQQ and DIA.",
          "Yearly return counts when you put money in, so it is fair to large and small payments. It appears after one year.",
          "Total gain includes dividends and fees, before tax.",
        ],
        kind: "real",
        words: ["gain", "yearly return", "XIRR", "benchmark"],
        covers: ["overview", "Portfolio"],
        open: { to: "/portfolio", label: "Open your portfolio" },
      },
      {
        id: "whole",
        title: "Everything together",
        short: "All you have, divided into stocks, funds, cash, crypto, gold and the rest, with a warning when one thing is a large part.",
        why: "Most people who lost a fortune had too much in one place.",
        read: [
          "A warning appears when one company or gold is a fifth of your money, or crypto a tenth. A fund gets none, because it holds many companies.",
          "A home is left out of those percentages. It would make everything else look small.",
          "A warning is a reason to think, not advice to sell.",
        ],
        kind: "real",
        words: ["net worth", "allocation", "asset mix", "concentration", "diversification", "too much in one stock"],
        open: { to: "/portfolio", label: "See yours" },
      },
      {
        id: "falls",
        title: "What if it falls?",
        short: "Takes the shares you own today through the falls of 2008, 2020 and 2022, and shows what you would have lost.",
        why: "It is better to find out now how large a fall you can stand than in the middle of one.",
        how: ["Choose a year.", "Look at the dollar amount, and ask whether you would have kept your shares."],
        read: [
          "It uses the real prices from those years, with dividends.",
          "What was not there yet, such as Bitcoin in 2008, is marked as an estimate. It follows the S&P 500, by as much as the share usually moves with it.",
          "The next fall will have another cause and will hit other companies.",
        ],
        kind: "estimate",
        words: ["crash", "stress test", "2008", "2020", "2022", "covid", "recession"],
        covers: ["risk"],
        open: { to: "/portfolio?view=risk", label: "Test your shares" },
      },
      {
        id: "really-own",
        title: "What you really own",
        short: "Opens up your funds and adds the companies inside them to the shares you own directly.",
        why: "Owning Apple and an S&P 500 fund means owning Apple twice.",
        read: [
          "The dark part of a bar is owned directly, and the light part sits inside your funds.",
          "Funds publish their lists some weeks late, so the weights are brought up to today with price moves since.",
        ],
        kind: "estimate",
        words: ["overlap", "holdings", "look-through"],
        open: { to: "/portfolio?view=risk", label: "Open it" },
      },
      {
        id: "fund-costs",
        title: "What your funds cost",
        short: "The yearly fee of each fund you own, in dollars, and how much less you may have after 10 or 20 years because of it.",
        why: "No bill ever comes for a fund's fee, so few people know what they pay. Small differences grow large over the years.",
        read: [
          "A fee of 0.1% takes $1 a year from every $1,000. It is already in the fund's price, so your gain is what is left after it.",
          "The figures for 10 and 20 years assume that the fund grows by 6% a year before the fee, and that you add nothing.",
          "It also names two funds you own that hold mostly the same companies. This needs the full lists that funds file with the SEC.",
          "Selling a fund to buy a cheaper one can cost tax. Sell check shows the gain first.",
        ],
        kind: "estimate",
        words: ["expense ratio", "fund fee", "overlap between funds", "index fund cost", "TER"],
        open: { to: "/portfolio?view=risk", label: "See your funds" },
      },
      {
        id: "spread",
        title: "How spread out it is",
        short: "Your largest holding, and how your money is divided between kinds of business.",
        read: ["One stock above a fifth of your money, or one kind of business above half, deserves a second thought."],
        kind: "real",
        words: ["sector", "diversification", "largest holding"],
        open: { to: "/portfolio?view=risk", label: "Open it" },
      },
      {
        id: "income",
        title: "Dividend calendar",
        short: "What your shares should pay you over the next year, month by month.",
        read: [
          "Announced means that the company has set the date. Everything else is expected.",
          "Expected payments repeat the past year at the newest amount. One-off extras are left out.",
          "A company can raise, cut or stop a dividend at any time.",
        ],
        kind: "estimate",
        words: ["dividend calendar", "passive income", "announced", "expected"],
        covers: ["dividends"],
        open: { to: "/portfolio?view=dividends", label: "See your calendar" },
      },
      {
        id: "new-money",
        title: "Where should new money go?",
        short: "Choose how you want your money divided, type an amount, and see how to split it to come closer, without selling.",
        why: "Prices push a portfolio away from its plan. Adding where you are short brings it back without a sale, which can cost tax.",
        how: [
          "Open Portfolio, then Buying. Give each kind a percentage until they add up to 100, and save.",
          "Type how much you want to add.",
        ],
        read: [
          "The kinds are funds, stocks, bonds, cash, gold and crypto. A home and other things are left out.",
          "The kind that is furthest short gets the most. Cash you typed in counts as money you have, not as new money.",
          "MMI does not know what mix suits you, so it never suggests one. This is arithmetic, not advice.",
        ],
        kind: "real",
        words: ["rebalance", "rebalancing", "asset allocation", "target mix", "how to invest new money"],
        covers: ["buying"],
        open: { to: "/portfolio?view=buying", label: "Divide new money" },
      },
      {
        id: "sell-check",
        title: "Sell check",
        short: "What to know before you sell: your gain, how long you held the shares, the dates coming up, and why you bought them.",
        why: "Most regretted sales are made in a hurry. This takes ten seconds.",
        how: ["Choose the stock and how many shares.", "Read your own reason, and ask whether it is still true."],
        read: [
          "Over a year and A year or less matter for US tax. If waiting a few weeks changes that, it tells you the date.",
          "The oldest shares count as sold first, as most brokers do unless you choose others. Each account is counted by itself.",
          "In the US, long-held gold can be taxed more than shares. For mutual funds, many brokers use your average cost.",
          "In a US retirement account, a sale is usually not taxed. Mark the account as one, and the tax notes change.",
          "It never says whether to sell.",
        ],
        kind: "real",
        words: ["selling", "tax", "wash sale", "long-term gain", "cost basis"],
        covers: ["selling"],
        open: { to: "/portfolio?view=selling", label: "Check a sale" },
      },
      {
        id: "your-year",
        title: "Your year",
        short: "One calendar year on one page: what you gained, what it came from, your dividends and what you sold.",
        how: ["Open Portfolio and choose Your year on one page. Pick a year at the top.", "Choose Print or save as PDF to keep it."],
        read: [
          "The gain counts price moves, dividends and fees, on shares you kept and on shares you sold. The years add up to your total gain.",
          "Sales are split into shares held over a year and a year or less, because US tax treats them differently.",
          "It is not a tax form. A broker can count a dividend in another year or use another cost. For a tax return, use the forms your broker sends.",
        ],
        kind: "real",
        words: ["annual summary", "print", "PDF", "realised gain", "capital gains", "yearly report", "tax"],
        covers: ["Your year"],
        open: { to: "/portfolio/year", label: "See your year" },
      },
    ],
  },
  {
    id: "practice",
    title: "Practice",
    about: "Test an idea on the past, or trade with pretend money from today. Both are kept apart from the shares you really own.",
    entries: [
      {
        id: "practice",
        title: "Practising with pretend money",
        short: "Buy and sell US stocks and funds with money that does not exist, at the prices that do. Nothing reaches a broker.",
        why: "It is the cheapest way to learn how orders work and how a fall feels.",
        how: [
          "Open Practice, and choose how much to start with.",
          "Find a stock, choose dollars or shares, and place the order.",
          "Leave it alone for some months, then compare yourself with the S&P 500 fund on the same page.",
        ],
        read: [
          "Practice trades never mix with your real ones. They have their own page and their own file.",
          "Doing well with pretend money is easier, because it does not hurt to lose it.",
        ],
        kind: "practice",
        words: ["paper trading", "pretend money", "practice"],
        covers: ["Practice"],
        open: { to: "/practice", label: "Start practising" },
      },
      {
        id: "orders",
        title: "Market and limit orders",
        short: "A market order buys at the next real price. A limit order waits until the price is as good as the one you chose.",
        read: [
          "Placed while the market is closed, a market order gets the next opening price, which can differ from the one you saw.",
          "A limit order may never be filled. In practice it lapses after 90 days.",
          "You buy a little above the last price and sell a little below it. That gap is an estimate, and it is larger for small companies.",
        ],
        kind: "practice",
        words: ["market order", "limit order", "spread", "opening price"],
      },
      {
        id: "tester",
        title: "Testing an idea",
        short: "Shows how a simple rule would have done over the past years: saving every month, waiting for a fall, or trading in and out.",
        why: "Almost any rule looks good on the past it was made from. Few survive years that they were not made for.",
        how: [
          "Open Practice, then Test an idea.",
          "Press the Ticker box to look through every US stock and fund, or type a name. Then choose a rule and press Run test.",
          "Buy every month spends the same amount each month. Buy after a fall saves that amount until the price is as far below its highest of the past year as you choose.",
        ],
        read: [
          "The first sentence is the result. Compare it with the other line on the chart. Most rules that trade in and out lose to holding.",
          "Details has the tables. Those that show every size or setting use hindsight, so do not pick a rule because it won there.",
        ],
        kind: "real",
        words: ["strategy tester", "backtest", "every month", "dollar-cost averaging", "wait for a dip", "breakout", "trend following", "trading rule", "buy and hold"],
        covers: ["Test an idea"],
        open: { to: "/practice/test", label: "Test a rule" },
      },
      {
        id: "rules",
        title: "Practising a rule",
        short: "Follow up to three rules from today with pretend money. Each says when to buy or sell, and you decide.",
        why: "A rule is easy to like on a chart of the past. Following it for months shows whether you would really stick to it.",
        how: [
          "Test an idea, then press Practise this rule under the result.",
          "When a rule wants something, a number appears next to Practice in the menu, and it is in your notifications.",
          "Press Buy or Sell to agree, or Not this time to pass. Nothing is ordered until you agree.",
        ],
        read: [
          "Each rule has its own pretend account, apart from your practice account and your real shares.",
          "Rules look at closing prices, so they can only change their mind once a day, after the market closes.",
          "Breakout, trend and dip rules keep the settings that were best over the three years before you started. The test picks new ones every six months, so the two can differ.",
        ],
        kind: "practice",
        words: ["signal", "follow a rule", "strategy", "three rules"],
        covers: ["Your rules"],
        open: { to: "/practice/rules", label: "See your rules" },
      },
      {
        id: "side-by-side",
        title: "You, a rule and the S&P 500",
        short: "One chart with your own practice trades, a rule and an S&P 500 fund, as what each $100 became.",
        why: "If neither you nor the rule beats a simple fund after a year or more, the fund is the easier choice.",
        read: [
          "It counts per $100, because each account holds a different amount.",
          "In the first three months MMI does not judge a rule. A few weeks are mostly luck.",
          "After that, it says how the rule does next to its past test. 8 in 10 stretches as long as yours ended inside the range shown.",
          "Even a good result over some months proves little. A year says more.",
        ],
        kind: "practice",
        words: ["compare", "too early", "luck", "benchmark"],
        covers: ["Side by side"],
        open: { to: "/practice/rules", label: "Compare yourself" },
      },
    ],
  },
  {
    id: "research",
    title: "Digging deeper",
    about: "Two tools for when a company page is not enough.",
    entries: [
      {
        id: "changes",
        title: "What changed",
        short: "Compares a company's newest report with the one before, and highlights only the sentences that are new, gone or reworded.",
        why: "Reports are over 100 pages and mostly repeat last year's words. The new sentences are where the news is.",
        how: ["Pick a company under What changed in their reports, in your Watchlist or Portfolio, or open it from a company's page.", "Start with the passages at the top. Lawsuits, debt and similar subjects come first."],
        read: ["New wording is not always a new risk. Companies also rewrite for clarity."],
        kind: "real",
        words: ["annual report", "quarterly report", "risk factors", "10-K", "10-Q"],
        covers: ["What changed", "Annual report", "Quarterly report", "Numbers"],
        open: { to: "/changes", label: "Compare two reports" },
      },
      {
        id: "compare",
        title: "Compare",
        short: "Up to five companies side by side, over ten years.",
        read: ["Compare companies in the same business. A bank and a software company have little to compare."],
        kind: "real",
        words: ["side by side", "peers", "competitors"],
        covers: ["Compare"],
        open: { to: "/compare", label: "Compare companies" },
      },
    ],
  },
  {
    id: "words",
    title: "Words",
    about: "The terms that appear most often, in plain English.",
    entries: [
      {
        id: "company-value",
        title: "Company value",
        short: "The share price times the number of shares: what it would cost to buy the whole company. Also called market cap.",
        read: ["It says how large a company is. The price of one share does not."],
        words: ["market cap", "market capitalisation", "size"],
      },
      {
        id: "pe",
        title: "Price to earnings",
        short: "What you pay for each $1 of the company's yearly profit. At 20, you pay $20 for $1.",
        why: "It is the quickest way to tell whether a price is high or low.",
        read: [
          "Large US companies have mostly been between 15 and 25.",
          "High often means that people expect profit to grow. Low often means that they expect trouble.",
          "Press the text below the figure to compare it with the company's own past and with similar companies.",
          "Without a profit there is no such figure.",
        ],
        words: ["P/E", "PE ratio", "multiple", "is that normal"],
      },
      {
        id: "eps",
        title: "Earnings per share",
        short: "The company's profit divided by its number of shares: your part of the profit for each share you own.",
        words: ["EPS", "profit per share"],
      },
      {
        id: "bond",
        title: "Government bond",
        short: "A loan to the US government that pays a known rate. It is close to safe, so any stock should be expected to do better.",
        read: ["MMI uses the yield of the 10-year bond as the lowest return that is worth taking a risk for."],
        words: ["treasury", "10-year", "yield", "interest rate"],
      },
      {
        id: "ticker",
        title: "Ticker",
        short: "The short code of a stock on an exchange, such as AAPL for Apple.",
        words: ["symbol", "exchange", "Nasdaq", "NYSE"],
      },
      {
        id: "split",
        title: "Stock split",
        short: "One share becomes several smaller ones. You own more shares, each worth less, and nothing else changes.",
        read: ["MMI restates old trades and prices for splits, so your gain stays right."],
        words: ["reverse split", "spin-off"],
      },
    ],
  },
  {
    id: "app",
    title: "The app itself",
    about: "Finding your way, making it yours, and knowing what to trust.",
    entries: [
      {
        id: "real-or-not",
        title: "Real, estimated and pretend",
        short: "Real figures carry no mark. Estimates and pretend money always do.",
        why: "A guess that looks like a fact is worse than no answer.",
        read: [
          "Real: prices, company accounts, filings and your own trades, as their source gives them. Real can still be delayed or wrong.",
          "Estimate: a figure that MMI works out about the future, or about what might have been. It carries a dashed mark that says estimate or expected.",
          "Practice: real prices, but pretend money. It stays on the Practice page, under a mark that says pretend money. Messages about it say so too.",
          "The public website shows no share prices. Its map and charts use what companies told the SEC.",
        ],
        words: ["accuracy", "estimate", "expected", "pretend", "trust"],
      },
      {
        id: "starting",
        title: "Starting and updating MMI",
        short: "Double-click Start MMI in the folder you downloaded. It opens in your browser and runs only on your own computer.",
        how: [
          "Keep the small window that opens. Closing it stops MMI.",
          "Once, add your name and email under Settings, then SEC filings. The SEC asks every program for them, and gives its filings for free.",
          "A note at the top says when a new version is out. To update, download it and start that copy. Your trades and notes are kept outside the folder, so they stay.",
        ],
        read: [
          "Once a day, MMI asks GitHub for the number of the newest version. It sends nothing about you and installs nothing. You can turn this off in Settings, under Updates.",
          "Prices are read while MMI runs. Alerts need it running too, unless you set up the background check described in the README.",
        ],
        words: ["install", "update", "new version", "download", "start", "stop", "SEC contact", "setup"],
        covers: ["SEC filings", "Get the live app", "Updates"],
      },
      {
        id: "sources",
        title: "Where the data comes from",
        short: "Prices, dividends and forecasts come from Yahoo Finance. Company accounts and filings come from the US regulator, the SEC.",
        how: ["Open Data status, at the bottom of every page, to see when each source last worked."],
        read: [
          "Each price shows when it is from. An old one is marked as out of date.",
          "Accounts link to the filing they come from, so you can check any of them.",
          "The list of companies and funds you can search comes from public lists. Newly listed ones are added every day.",
          "Your trades and notes stay on the computer that runs MMI. Your privacy, in this chapter, says what is sent out.",
        ],
        words: ["Yahoo Finance", "SEC", "delayed", "data status"],
        covers: ["Data status"],
      },
      {
        id: "backups",
        title: "Backups",
        short: "MMI copies your trades, cash and other things, notes, practice accounts, alerts, watchlist and saved screens by itself, so that a mistake can be undone.",
        why: "Years of trades are slow to type in again.",
        how: [
          "Open Settings, then Backups. Restore puts one back. What you had is backed up first, so you can go back.",
          "Choose Save a backup now and then, and move the file to a USB drive. The others are lost if this computer is.",
          "On a new computer, choose Restore from a file.",
        ],
        read: [
          "One is made each day MMI runs, and one before an import, a deletion, a restore or a new version. The last 10 of each are kept.",
          "A backup leaves out your SEC contact, your alert keys, and the colours and other choices kept in the browser. Set those up again on a new computer.",
          "Restoring never sends an old alert again.",
        ],
        words: ["restore", "undo", "copy", "USB", "new computer", "lost trades"],
        covers: ["Backups"],
        open: { to: "/settings", label: "Open Settings" },
      },
      {
        id: "disk-space",
        title: "Disk space",
        short: "MMI keeps copies of the SEC files it has read, so that pages open faster. They take 300 MB at most.",
        how: ["Open Settings, then Disk space, to see how much they take. Clear deletes them."],
        read: [
          "The oldest are deleted by themselves when there are too many.",
          "Clearing never touches your trades, notes, settings or backups. MMI downloads a file again when it needs it, so some pages open more slowly the next time.",
        ],
        words: ["storage", "cache", "full disk", "clear", "delete files"],
        covers: ["Disk space"],
        open: { to: "/settings", label: "Open Settings" },
      },
      {
        id: "privacy",
        title: "Your privacy",
        short: "Your trades and notes are files on your own computer. MMI has no account, and does not collect how you use it.",
        read: [
          "Tickers go to Yahoo Finance to get prices, but never how much you have. Settings, then Privacy, lists everything that is sent.",
          "Alerts pass through Telegram or your email provider, if you set them up.",
          "Other accounts on the computer cannot open the files, but whoever signs in as you can.",
        ],
        words: ["private", "security", "data", "tracking", "password"],
        covers: ["Privacy"],
        open: { to: "/settings", label: "Open Settings" },
      },
      {
        id: "finding",
        title: "Finding things",
        short: "Press ⌘K, or Ctrl K, on any page to find a company, a fund, a page or an entry in this guide.",
        words: ["search", "shortcut", "keyboard"],
      },
      {
        id: "settings",
        title: "Settings",
        short: "Choose the colours, light or dark, text size, spacing, the clock, and which page opens first.",
        how: [
          "Pick a ready-made theme or any colour on the wheel. MMI keeps text readable whatever you choose.",
          "The clock at the top right can show up to four places. Stock times always stay on New York time.",
          "Under Personalisation, you can hide the small ? marks once you no longer need them.",
        ],
        words: ["theme", "dark mode", "clock", "time zone", "text size", "colour blind", "accessibility"],
        covers: ["Settings", "Appearance", "Personalisation", "Clock", "Accessibility"],
        open: { to: "/settings", label: "Open Settings" },
      },
      {
        id: "name",
        title: "Why Monarch",
        short: "Where the name comes from, and what a butterfly has to do with markets.",
        covers: ["Why Monarch"],
        open: { to: "/name", label: "Read the story" },
      },
      {
        id: "limits",
        title: "What MMI cannot do",
        short: "It cannot see the future, does not know your situation, and never places a real trade.",
        read: [
          "Nothing here is advice to buy or sell.",
          "Sources can be late or wrong. Before a large decision, check the figure at its source.",
          "It covers US-listed stocks and funds, in dollars. Your portfolio can also hold mutual funds, Bitcoin, Ether and gold.",
        ],
        words: ["advice", "disclaimer", "limits"],
      },
    ],
  },
];

export const ENTRIES = CHAPTERS.flatMap((c, i) => c.entries.map((e, j) => ({ ...e, chapter: c, number: `${i + 1}.${j + 1}` })));
export type Numbered = (typeof ENTRIES)[number];
export const entry = (id: string) => ENTRIES.find((e) => e.id === id);

/** Everything in an entry that can be searched. */
const text = (e: Entry) =>
  [e.title, e.short, e.why, ...(e.how ?? []), ...(e.read ?? []), ...(e.words ?? [])].join(" ").toLowerCase();

/** Entries that contain every word, those with the words in their title or index words first. */
export function find(query: string): Numbered[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return ENTRIES;
  const near = (e: Entry) => {
    const names = [e.title, ...(e.words ?? [])].join(" ").toLowerCase();
    return words.every((w) => e.title.toLowerCase().includes(w)) ? 0 : words.every((w) => names.includes(w)) ? 1 : 2;
  };
  return ENTRIES.filter((e) => words.every((w) => text(e).includes(w))).sort((a, b) => near(a) - near(b));
}

/** Titles and other words from A to Z, each with the entries it leads to. */
export function index(): { word: string; at: Numbered[] }[] {
  const found = new Map<string, { word: string; at: Numbered[] }>();
  for (const e of ENTRIES) {
    for (const word of [e.title, ...(e.words ?? [])]) {
      const key = word.toLowerCase();
      const old = found.get(key);
      if (!old) found.set(key, { word: word[0].toUpperCase() + word.slice(1), at: [e] });
      else if (!old.at.includes(e)) old.at.push(e);
    }
  }
  return [...found.values()].sort((a, b) => a.word.localeCompare(b.word));
}
