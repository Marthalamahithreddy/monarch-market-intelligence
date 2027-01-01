import { useEffect, useState } from "react";
import { readPlain } from "./plain";

/** True on the public website, which has no server: saved SEC data, and no prices. */
export const SITE = import.meta.env.MODE === "site";

export type Row = {
  symbol: string;
  name: string;
  sector: string;
  industry: string;
  price: number | null;
  change_pct: number | null;
  market_cap: number | null;
  pe: number | null;
  vs_sma50: number | null;
  vs_sma200: number | null;
  rsi14: number | null;
  rel_volume: number | null;
  from_high: number | null;
  /** About the business, from its yearly reports. Growth and margins are in percent. */
  sales_growth: number | null;
  sales_growth_3y: number | null;
  margin: number | null;
  /** Years with a profit in a row, 10 at most */
  profit_run: number | null;
  cash_margin: number | null;
  /** Debt in years of the cash that the business brings in */
  debt_years: number | null;
  on_map: boolean;
};
/** `rows` are the S&P 500, `others` the rest of the US-listed companies worth over $50 million. */
export type Market = {
  as_of: string;
  old?: boolean;
  /** These are the prices from before, and newer ones are on their way. */
  renewing?: boolean;
  market_open: boolean;
  rows: Row[];
  others: Row[];
  /** Whether the yearly figures of all companies are there. "contact" means that the SEC contact is missing. */
  strength: { state: "ready" | "coming" | "failed" | "contact"; made: string | null };
};
export type Filters = {
  /** Missing from screens saved before v1.6, which were about the S&P 500. */
  scope?: "sp500" | "all" | "every";
  sectors: string[];
  ranges: Record<string, { min?: number | null; max?: number | null }>;
};
export type Screen = {
  id: number;
  name: string;
  filters: Filters;
  matches: string[];
  entered: string[];
  departed: string[];
  changed_at: string | null;
};
export type About = {
  lead: string;
  /** "founded", "incorporated" and so on */
  began: string | null;
  year: number | null;
  base: string | null;
  former: string | null;
  renamed: string | null;
  topics: { label: string | null; items: string[] }[];
};
export type Profile = {
  symbol: string;
  name: string;
  /** Missing from copies saved before v1.4 */
  exchange?: string | null;
  sector: string | null;
  industry: string | null;
  about: About | null;
  fund?: boolean;
  employees?: number | null;
  website?: string | null;
  /** Of its reports. Enbridge's are in Canadian dollars, and its shares trade in US dollars. */
  currency: string | null;
  /** Missing from copies saved before v2.4 */
  price_currency?: string | null;
  price: number;
  price_time?: number | null;
  price_source?: string;
  old?: boolean;
  change_pct: number | null;
  market_cap: number | null;
  pe: number | null;
  high_52w: number | null;
  low_52w: number | null;
  news: { title: string; url: string; publisher: string | null; published: string | null }[];
};
/** How a company's headline numbers compare. Each part is null when it cannot be worked out. */
export type Normal = {
  /** The middle half of its price to earnings over the past years. */
  past: { low: number; high: number; place: "low" | "usual" | "high"; above: number; years: number; gaps: boolean } | null;
  similar: { name: string; typical: number; count: number } | null;
  day: { typical: number; big: boolean } | null;
  dip?: { below: number; times: number; days: number | null } | null;
  /** By company value, within the S&P 500. */
  rank: number | null;
  loss: boolean;
};
export type BigWeeks = { weeks: number; usual: number; typical: number };
export type Driver = "oil" | "rates" | "dollar";
export type Drivers = {
  years: number | null;
  market: { times: number; sure: boolean; fall: number; bad: BigWeeks } | null;
  /** Null where there is no clear link */
  links: Partial<
    Record<Driver, { with: boolean; rose: BigWeeks; fell: BigWeeks; big: number; reason: string | null; month: number } | null>
  >;
};
type Cases = { low: number; middle: number; high: number };
type Guesses = { growth: number; later: number };
export type Outlook = {
  guess: {
    lean: "bullish" | "neutral" | "bearish";
    confidence: "low" | "medium";
    doubts: string[];
    years: number;
    /** Percent a year, with dividends */
    yearly: Cases;
    price: Cases;
    /** The numbers used here, and the app's own */
    used: Guesses;
    ours: Guesses;
    own: boolean;
    now: number;
    pays: number;
    safe: number;
    usual_return: number;
    from: {
      ahead: number | null;
      past: number | null;
      past_years: number;
      usual: number | null;
      alike: number | null;
      alike_name: string | null;
    };
  } | null;
  why_not: "fund" | "loss" | "property" | "figures" | null;
  reasons: { up: boolean; text: string }[];
  risks: string[];
  /** How far the price is from its 200-day average, in percent */
  trend: number | null;
};
export type Dividends = {
  /** null for a company that never paid any. */
  pays: {
    years: { year: number; regular: number; extra: number }[];
    last12: number;
    last12_extra: number;
    yield: number | null;
    times: number;
    last: { day: string; amount: number };
    since: number;
    stopped: boolean;
    /** False when payments change every time, so a lower one is not a cut. */
    steady: boolean;
    raised: number;
    raised_more: boolean;
    cuts: { day: string; before: number; after: number; spun: boolean }[];
    paused: { after: string; until: string } | null;
  } | null;
  /** The first day on which buying is too late for the next payment. */
  next: string | null;
  cover: {
    kind: "spare" | "profit" | "operating";
    /** In percent. null when there was nothing to pay it from. */
    share: number | null;
    paid: number;
    of: number;
    currency?: string;
    years: number;
    period_end: string;
    url: string | null;
  } | null;
};
export type Line =
  | "revenue"
  | "revenue_growth"
  | "gross_profit"
  | "gross_margin"
  | "operating_income"
  | "operating_margin"
  | "net_income"
  | "net_margin"
  | "eps"
  | "operating_cash_flow"
  | "capex"
  | "free_cash_flow"
  | "dividends_paid"
  | "assets"
  | "liabilities"
  | "equity"
  | "cash"
  | "debt"
  | "shares"
  | "return_on_equity";
export type Year = { period_end: string; filed: string; sources: Partial<Record<Line, string>> } & Record<
  Line,
  number | null
>;
export type Financials = {
  source: "sec" | "yahoo";
  note: string | null;
  /** The last ten years, oldest first. */
  annual: Year[];
  /** The years before those. The website's saved figures lack them. */
  earlier?: Year[];
  valuation: { date: string; pe: number | null; ev_sales: number | null }[];
  quarter: {
    period_end: string;
    url: string | null;
    lines: { line: Line; now: number; year_ago: number | null }[];
  } | null;
  filings: { form: string; filed: string; events: string[]; url: string }[];
  /** Null without debt or without figures for it. The website's figures saved before v2.4 lack it. */
  debt_due?: DebtDue | null;
  /** What it does give when nothing says what is due. The website's saved figures lack it. */
  debt_known?: DebtKnown | null;
  /** Of its reports. The website's saved figures lack it. */
  currency?: string | null;
};
export type DebtKnown = {
  date: string;
  url: string;
  /** All of its debt, or null if it names none */
  debt: number | null;
  kind: "convertible" | "leases" | "all" | "later" | null;
  /** Everything it owes, also unpaid bills */
  owed: number | null;
  cash: number | null;
  /** The part of all it has that belongs to its owners, in percent */
  own_pct: number | null;
  lender: boolean;
  currency: string;
};
/** How the newest annual report splits its sales. */
export type SalesParts = {
  symbol: string;
  /** Null without a US annual report. */
  report: {
    until: string | null;
    now: number | null;
    before: number | null;
    /** Two years before */
    earlier?: number | null;
    splits: Partial<Record<"products" | "parts" | "regions", SalesPart[]>>;
    /** What each part of the business earned. Null if the report does not give it, or if it does not add up. */
    profits?: PartProfits | null;
    /** Whether there were yearly sales to check it against. */
    checked: boolean;
    /** Years whose debt moved a lot since the report before, with the report's own sentences about it, if any */
    debt?: { until: string; said: string[]; /** Only about credit lines, not about what was borrowed */ limit?: boolean }[] | null;
    /** Loans due within a year that the company marks with a name of its own, so that the SEC's data lacks them */
    own_loans?: { name: string; amount: number; date: string }[];
    /** The same from the report that says what is due now, which can be a quarterly one */
    own_now?: { name: string; amount: number; date: string }[];
    url: string;
  } | null;
};
type ThreeYears = Record<"now" | "before" | "earlier", number | null>;
export type PartProfits = {
  kind: "operating" | "ebitda" | "own" | "pretax" | "net" | "gross";
  /** The company's own name for it */
  called: string;
  together: number;
  /** What the whole company earned, if that is another amount */
  whole: number | null;
  /** Whether the report has a total that the parts add up to */
  checked: boolean;
  /** "sales" can include what a part sells to the others */
  rows: ({ name: string; sales: ThreeYears } & ThreeYears)[];
};
export type SalesPart = {
  name: string;
  now: number | null;
  before: number | null;
  /** Two years before. Missing if the rows of that year do not add up to all sales. */
  earlier?: number | null;
  /** Two letters, for a region that is one country */
  country?: string;
  /** Not a part, but what is taken off or added so that it all fits */
  correction?: boolean;
};
export type DebtDue = {
  /** From the newest balance sheet that gives it. */
  now: {
    due: number;
    cash: number | null;
    /** What pays for it: the cash, with a year of free cash flow on top, or not even both. Null when it cannot be told. */
    covered: "cash" | "year" | "neither" | null;
    /** A loan that may be due within a year too: nothing in the SEC's data says when */
    perhaps?: number | null;
    quarterly: boolean;
    /** The day of a newer report, which does not give this figure */
    newer?: string | null;
    date: string;
    url: string;
  } | null;
  /** From the annual report. */
  by_year: {
    /** "before" is what the report a year earlier gave for the same year. The website's older figures lack it. */
    years: { until: string; amount: number | null; before?: number | null; moved?: boolean }[];
    later: number | null;
    /** Debt that the report gives no year for */
    rest: number | null;
    /** Loans for less than a year, on top of the rest */
    short: number | null;
    date: string;
    url: string;
    /** The report a year earlier, if it gave some of the same years */
    before?: { date: string; url: string } | null;
  } | null;
  /** Last year's free cash flow */
  spare: number | null;
  /** A bank, a broker or an insurer */
  lender: boolean;
  currency: string;
  /** What is due are convertible notes, and nothing says when the rest is. */
  notes?: boolean;
  /** What each part owes, at a company that gives its debt only by part, such as Ford. The figures above are their sums. */
  parts?: {
    name: string;
    /** It lends money to customers, so they pay back much of its debt */
    lends: boolean;
    due: number;
    /** For the same years as above. Null if not every part has such a table */
    years: (number | null)[] | null;
    later: number | null;
  }[];
  /** Up to ten annual reports, newest first. Null if fewer than three say what was due. */
  over_years?: {
    reports: { date: string; url?: string; due: number | null; cash?: number | null }[];
    /** Years whose debt went up from report to report, oldest report first */
    rising: { until: string; reports: { date: string; amount: number }[] }[];
  } | null;
};
export type Intraday = {
  /** Seconds since 1970, at the end of each step. */
  points: { at: number; price: number }[];
  /** The close before the first day. */
  start: number | null;
};
export type Returns = { market: string; rows: { label: string; stock: number; market: number }[] };
/** A hundred results in percent, from worst to best, and how many of them were gains. */
export type Spread = { dots: number[]; up: number; worst: number; usual: number; best: number };
export type Past = {
  dates: string[];
  /** Closes with dividends put back in. */
  stock: number[];
  /** null for the S&P 500 fund itself, and on the days before the fund began */
  market: (number | null)[] | null;
  market_name: string;
  /** null when the stock has not been listed for twice that long */
  waits: { label: string; stock: Spread | null; market: Spread | null }[];
  /** The first day that counts for them */
  waits_since: string;
};
export type Dollar = {
  years: { year: string; sales: number; costs: { name: string; cents: number }[]; left: number; other: number }[];
  why: "bank" | "missing" | null;
};
/** `volume` is missing for what has no such number, such as a mutual fund, and null for a day that is not over. */
export type Price = { date: string; close: number; drawdown: number; volume?: number | null };
export type NewsItem = {
  id: string;
  kind: "reason" | "sign" | "report" | "filing" | "insider" | "move";
  symbol: string;
  text: string;
  /** A day, or an exact time. */
  at: string;
  url: string | null;
};
export type News = { until: string; items: NewsItem[]; complete: boolean };
export type NextResults = {
  symbol: string;
  name: string;
  fund: boolean;
  /** null when no date is known. */
  date: string | null;
  confirmed: boolean;
  /** Only given for a confirmed date. */
  time: "before" | "after" | null;
  checked: string;
  /** Not checked for a day, because the source failed. */
  old: boolean;
};
export type Upcoming = {
  items: NextResults[];
  /** The first date after the 30 days, when nothing is due before. */
  later: NextResults | null;
  unknown: string[];
  failed: string[];
  /** null when the Fed's website never loaded. */
  fed: Fed | null;
};
export type Fed = {
  /** The next decision. null when the calendar lists none yet. */
  date: string | null;
  confirmed: boolean;
  /** `action` is null when the statement could not be read for certain. */
  last: { date: string; url: string; action: "raised" | "cut" | "kept" | null; low: number | null; high: number | null } | null;
  /** The day of a decision that should be out but has not loaded. */
  missing: string | null;
  calendar: string;
  checked: string;
  old: boolean;
};
/** `newer` is the version to get, or null when this is the newest or the check is off. */
export type Updating = {
  /** null while nothing is going on */
  step: "backup" | "download" | "packages" | "trial" | "restart" | null;
  problem: string | null;
  /** Why this copy cannot update itself. null if it can */
  why_not: string | null;
  /** The last version that did not start, so that MMI went back */
  failed: string | null;
};
export type Opening = {
  icon: boolean;
  sign_in: boolean;
  path: string;
  /** False for a copy that was started with a command. */
  can_stop: boolean;
  /** In its own place, and not in a folder that the user downloaded. */
  installed: boolean;
  /** The folder with what the user saved. */
  data: string;
};
export type Newer = { version: string; ask: boolean; newer: string | null };
export type FundCosts = {
  funds: { symbol: string; name: string; value: number; fee: number; yearly: number; later: number[] }[];
  yearly: number;
  /** In percent. null when no fee is known. */
  fee: number | null;
  later: { years: number; amount: number }[];
  growth: number;
  unknown: string[];
  alike: { funds: [string, string]; same: number }[];
};
export type MixKind = "fund" | "stock" | "bond" | "cash" | "gold" | "crypto";
export type NewMoney = {
  amount: number;
  /** False until a mix has been saved. */
  chosen: boolean;
  rows: { kind: MixKind; value: number; now: number; wanted: number; add: number; after: number }[];
  /** New money that would reach the mix. null when only a sale could. */
  exact: number | null;
  left_out: number;
};
/** In one month, as in 2029-06. More than zero comes in, less than zero goes out. In today's money. */
export type OneSum = { month: string; amount: number; name: string };
export type Goal = {
  id: number;
  name: string;
  /** In today's money. `set` is what was typed in on the day it began */
  amount: number;
  set: number;
  /** A month, as in 2032-06 */
  until: string;
  /** What is added each month by now. It rises by `rise` percent a year, counted from the day the plan began */
  monthly: number;
  rise: number;
  /** Those still ahead */
  sums: OneSum[];
  /** The month of a one-time sum has come since what there is was typed in */
  missed: boolean;
  /** Percent. What is neither counts as cash */
  stocks: number;
  bonds: number;
  /** "typed", "all" or the number of an account */
  counts: string;
  saved: number;
  /** Percent a year that funds take, and percent of the gain that goes to tax at the end */
  fee: number;
  tax: number;
  /** The day `saved` was typed in */
  noted: string;
  /** The day the plan began. null until a missing price is back */
  began: string | null;
  /** null when a price is missing */
  have: number | null;
  /** What the plan would have come to by now after a middling past. null in its first month */
  expected: number | null;
  /** null when a price is missing. "there" has enough now, and "over" ran out of time */
  standing: "ahead" | "even" | "behind" | "there" | "over" | null;
  months: number;
  result: {
    /** Percent of past starts from which the plan got there */
    reached: number;
    /** Percent of past starts from which there was not enough for a one-time sum */
    short: number;
    worst: number;
    poor: number;
    middle: number;
    good: number;
    put_in: number;
    starts: number;
    /** Stretches of this length that do not overlap */
    separate: number;
    /** What would get there from `safe` percent of the starts: this much a month, this month, or this amount */
    monthly: number;
    later: string | null;
    count_on: number;
    curve: { month: string; poor: number; middle: number; good: number }[];
  } | null;
};
/** For other pages: without the lines of the chart. */
export type CheckedGoal = Omit<Goal, "result"> & { result: Omit<NonNullable<Goal["result"]>, "curve"> | null };
export type Goals = {
  goals: Goal[];
  sources: { counts: string; name: string; value: number | null; stocks: number | null; bonds: number | null }[];
  /** More than one goal counts the same money. */
  twice: boolean;
  safe: number;
  first: string;
  last: string;
};
/** How long money would have lasted in the past while someone lives from it. All in today's money. */
export type Lasting = {
  now: number;
  spending: number;
  /** The same with the tax on it */
  taken: number;
  /** Percent a year that funds take, and percent of what is taken out that goes to tax */
  fee: number;
  tax: number;
  years: number;
  stocks: number;
  bonds: number;
  /** Those still ahead */
  sums: OneSum[];
  /** Percent of past starts that `spend` and `have` are for */
  safe: number;
  first: string;
  last: string;
  starts: number;
  /** From how many of them it lasted */
  lasted: number;
  separate: number;
  /** What the first year takes, as a percent of the money */
  rate: number;
  worst: { start: string; months: number };
  /** From 1 in 10 starts it was gone by then. null if it lasted */
  poor_months: number | null;
  poor: number;
  middle: number;
  good: number;
  /** Each month from what there is, or to begin with for what is taken out */
  spend: number;
  have: number;
  /** Each month, from every start there was */
  always: number;
  curve: { month: number; poor: number; middle: number; good: number }[];
};
/** What was taken off when gains are after inflation. `until` is the last month counted, as in 2026-11. */
export type Inflation = { rose: number | null; cost: number; until: string };
export type YearReport =
  | { years: []; year: number }
  | {
      years: number[];
      year: number;
      until: string;
      over: boolean;
      start: number;
      end: number;
      bought: number;
      sold: number;
      fees: number;
      dividends: number;
      gain: number;
      market: { name: string; gain: number | null } | null;
      /** null when the amounts are plain dollars */
      inflation: Inflation | null;
      note: string | null;
      holdings: { symbol: string; name: string; start: number; end: number; dividends: number; gain: number }[];
      sales: {
        symbol: string;
        name: string;
        day: string;
        account: string;
        shares: number;
        value: number;
        gain: number;
        long: number;
        short: number;
      }[];
      /** Outside retirement accounts */
      realised: { long: number; short: number };
      retirement: number | null;
    };
export type Reminders = { remind: boolean; reason: boolean; fed: boolean; month: boolean; month_sent: boolean; channels: string[] };
export type MonthMessage = { title: string; text: string };
export type Earnings = {
  reports: {
    at: string;
    url: string | null;
    day: number | null;
    market_day: number | null;
    /** null while the 21 trading days are not over. */
    month: number | null;
    market_month: number | null;
  }[];
  rose: number;
  typical: number | null;
  market: string;
  /** Oldest first. The last one can be the next results, which have no reported figure yet. */
  forecasts: { date: string; expected: number; reported: number | null }[];
};
export type Signs = {
  /** False for funds and foreign companies, whose filings cannot show these signs. */
  covered: boolean;
  /** The day a year ago. Older signs are shown on request. */
  year: string | null;
  since: string | null;
  signs: {
    id: string;
    title: string;
    words: string | null;
    filed: string;
    good: boolean;
    settled: { text: string; date: string; url: string } | null;
    url: string;
  }[];
  /** False when the latest annual report could not be read. */
  complete: boolean;
};
/** Companies saved under a name, to compare them again. */
export type Rivals = { id: number; name: string; symbols: string[] };
/** Companies that asked to join the market. `registered` is when they registered with the exchange, the last step. */
export type ListedSoon = {
  items: {
    name: string;
    industry: string | null;
    exchange: string;
    /** The ticker it wants, if it said so. */
    symbol: string | null;
    low: number | null;
    high: number | null;
    first: string;
    newest: string;
    registered: string | null;
    url: string;
  }[];
  near: number;
  days: number;
  unread: number;
};
export type Listings = {
  items: {
    symbol: string;
    name: string;
    industry: string | null;
    joined: string;
    /** What the first shares were sold for. null when none were sold, or when it is not clear. */
    price: number | null;
    now: number | null;
    change: number | null;
    /** What all shares in the first sale cost together. */
    raised: number | null;
    url: string;
  }[];
  shells: number;
  unread: string[];
  days: number;
  priced: boolean;
};
export type Investor = { id: string; name: string; known_for: string };
export type InvestorReport = Investor & {
  /** The day the holdings are from. */
  date: string;
  /** The report it is compared with. */
  before: string | null;
  filed: string;
  url: string;
  value: number;
  count: number;
  top: { symbol: string | null; name: string; part: number; value: number; new?: boolean; change?: number | null }[];
  gone: { symbol: string | null; name: string }[];
  gone_count: number;
  yours: { symbol: string; name: string; part: number }[];
  /** True when the investor has not reported for longer than a quarter. */
  late: boolean;
};
export type Holders = {
  holders: { name: string; part: number; change: number | null; date: string }[];
  date: string | null;
};
export type InsiderTrade = {
  id: string;
  name: string;
  role: string;
  days: string[];
  shares: number;
  price: number;
  value: number;
  filed: string;
  planned: boolean;
  url: string;
};
export type Insiders = {
  since: string;
  buys: InsiderTrade[];
  /** Without a plan set in advance. Missing in the website's saved figures. */
  sales?: InsiderTrade[];
  buyers: number;
  bought: number;
  sellers: number;
  sold: number;
  /** Purchases whose reported price does not match the market's, so they cannot be trusted. */
  left_out: number;
  /** Filings that could not be read. */
  unread: number;
};
export type Compared = Partial<Profile> & {
  symbol: string;
  name: string;
  annual: Year[];
  earlier?: Year[];
  source?: "sec" | "yahoo";
  /** What one unit of its reporting currency is worth. Null for US dollars. */
  in_dollars?: number | null;
  error: string | null;
};
type OverTime = { since: string; lines: Dated[]; results: Record<string, Grown> };
type Dated = { date: string } & Record<string, number | string>;
/** What $1,000 became, with dividends. `a_year` is null for a year or less. */
export type Grown = { worth: number; gain: number; a_year: number | null; fall: number };
export type ComparedPast = {
  fund: string;
  market: string;
  now: Record<string, { yield: number | null; usual_pe: number | null }>;
  /** Without past prices */
  missing: string[];
  /** Only those that every company was there for */
  periods: Partial<Record<"year" | "1y" | "5y" | "10y" | "20y" | "all", OverTime>>;
  years: ({ year: number } & Record<string, number | null>)[];
  alike: { weeks: number; pairs: { a: string; b: string; same: number }[] } | null;
  youngest: string | null;
};
type Moment = { week: number; move: number; part: number };
/** Replay the past. Nothing that would name the company is here before the end. */
export type ReplayRound = {
  id: number;
  week: number;
  weeks: number;
  before: number;
  sector: string | null;
  /** One a week, 100 at the start of the round */
  prices: number[];
  /** The percentage of the money that was in the stock, for each week played */
  parts: number[];
  worth: number[];
  trades: { week: number; side: "buy" | "sell" }[];
  interest: boolean;
  reveal: {
    symbol: string;
    name: string;
    start: string;
    end: string;
    dates: string[];
    held: number[];
    fund: number[];
    market: string;
    after: number | null;
    best: Moment;
    worst: Moment;
  } | null;
};
type Scored = { yours: number; held: number; fund: number };
/** Why someone buys in Practice, chosen with the order. */
export type Why = "report" | "fell" | "rose" | "news" | "tip" | "years";
export type Lessons = {
  /** The newest first. */
  purchases: { id: number; symbol: string; day: string; why: Why | null; paid: number; gain: number; gain_pct: number; fund_pct: number | null; held: boolean }[];
  lessons: string[];
  reasons: { why: Why | null; count: number; gain_pct: number; fund_pct: number | null }[];
  /** Stocks without prices, which are left out. */
  missing: string[];
  few: boolean;
};
export type Replayed = {
  round: ReplayRound | null;
  score: (Scored & { played: number; beat_held: number; beat_fund: number; last: (Scored & { symbol: string; start: string })[] }) | null;
};
export type ReplayBusiness = { id: number; week: number; pe: number | null; loss: boolean; growth: number | null; margin: number | null };
export type Watchlist = {
  threshold: number;
  stocks: {
    symbol: string;
    name: string;
    price: number | null;
    change_pct: number | null;
    month_pct: number | null;
    /** Nothing with this ticker trades any more. */
    gone: boolean;
    /** Daily closes over the past month, ending with the latest price. */
    month: number[];
    market_cap: number | null;
    day: string | null;
    price_time?: number | null;
    price_source?: string | null;
    old?: boolean;
    big: boolean;
    fund?: boolean;
  }[];
  moves: { symbol: string; name: string; date: string; change_pct: number; close: number }[];
  /** The user's own groups. A stock can be in several, or in none. */
  groups: { id: number; name: string; symbols: string[] }[];
  /** The prices waited for, by ticker, also of stocks that are not watched */
  alerts: Record<string, string[]>;
};
export type Filing = { id: string; symbol: string; form: string; events: string[]; accepted: string; url: string };
export type Reason = {
  /** null when the SEC could not be reached, which is not the same as no filings. */
  filings: Filing[] | null;
  news: Profile["news"];
  market_pct: number | null;
  sector: string | null;
  sector_pct: number | null;
};
export type Events = { reasons: Record<string, Reason>; filings: Filing[] };
export type Passage = {
  heading: string | null;
  new_heading: boolean;
  pieces: [string, boolean][];
  words: number;
  /** Only for what is gone */
  topics?: string[];
  /** Only for what is new: its sentences worth a line each, shortened, in the order of the report */
  lines?: string[];
  /** How something in those lines ended, if the passage says so further on */
  later?: string | null;
  /** "general" mostly warns or explains, and "repeat" says nothing that another passage has not */
  place?: "first" | "general" | "repeat";
  /** Among accounting policies: the company says that it does something in another way */
  otherwise?: boolean;
};
/** What is written off over other years than before, with the shortest and the longest time */
export type Life = { kind: string; now: [number, number]; before: [number, number] };
export type ChangedSection = {
  name: string;
  /** "first" and "gone": only one of the two reports has a debt footnote. */
  status: "compared" | "missing" | "short" | "unreliable" | "first" | "gone";
  text?: string;
  /** Read from the notes to the accounts, because the section itself only points there. */
  from_note: boolean;
  unchanged_pct: number | null;
  /** By how many percent a legal or debt footnote grew, if that is a lot. */
  grown_pct?: number | null;
  lives?: Life[];
  added: Passage[];
  removed: Passage[];
  reworded: { heading: string | null; before: string; after: string; pieces: [string, boolean][] }[];
  added_total: number;
  removed_total: number;
  reworded_total: number;
  /** Sentences in which a figure or a due date moved, also if every word is the same. Older comparisons lack them. */
  figures?: MovedFigure[];
};
export type MovedFigure = {
  what: "figure" | "date";
  now: string;
  before: string;
  sentence: string;
  sentence_before: string;
  pieces: [string, boolean][];
};
/** One of the company's own figures, such as adjusted EBITDA, that names other things than before */
export type OwnFigure = { name: string; added: string[]; gone: string[]; pairs: { before: string; pieces: [string, boolean][] }[] };
/** A claim that the new report no longer makes. `now` is the closest it says, `first` a place that only one can have. */
/** `phrase` holds the few words that make the claim, to look for in older reports. */
export type Boast = { before: string; now: string | null; first: boolean; phrase?: string | null };
/** In which annual reports a phrase is, the newest first. `there` is null if the SEC's search does not hold the report. */
export type PhraseYears = {
  symbol: string;
  phrase: string;
  shorter: boolean;
  signs: boolean;
  own_since?: string | null;
  reports: { period_end: string; url: string | null; accession: string | null; there: boolean | null }[];
};
/** The sentence with the phrase: what is before it, the phrase, and what is after it. */
export type PhraseSentence = { pieces: [string, string, string] | null; count: number; url: string };
type ReportInfo = { form: "10-K" | "10-Q"; filed: string; period_end: string | null; url: string };
export type NumberChange = {
  line: Line;
  unit: "percent" | "points";
  now: number;
  before: number;
  change: number | null;
  notable: boolean;
  url: string | null;
};
export type Numbers = { period_end: string; before_end: string; lines: NumberChange[]; currency?: string };
/** One big customer's share of all sales, or that of a few together. The name is there only if the report gives it. */
export type Share = { percent: number; name: string | null; group: boolean };
export type Customers = {
  now: Share[];
  before: Share[];
  /** The company's own sentences about it */
  words: string[];
  /** The company says that no customer is that large. */
  none: boolean;
  before_none: boolean;
};
export type Report = {
  now: ReportInfo;
  before: ReportInfo | null;
  sections: ChangedSection[];
  numbers: Numbers | null;
  /** Missing if a quarterly report leaves the subject to the annual one */
  customers?: Customers | null;
  /** Older comparisons lack both. Quarterly reports have no boasts. */
  measures?: OwnFigure[];
  boasts?: Boast[];
};
/** `own_since` is the day of its first report, if its number at the SEC was another company's before. */
export type Changes = { symbol: string; own_since?: string | null; reports: Report[] };
export type Trade = {
  id: number;
  symbol: string;
  day: string;
  side: "buy" | "sell";
  shares: number;
  price: number;
  fee: number;
  /** Missing in the practice portfolio */
  account?: number;
  /** The company that these shares were split off from */
  source?: string | null;
};
/** Shares the user may have received when a company they own split off a part. `symbol` is null if MMI does not know it. */
export type SpinOff = {
  from: string;
  day: string;
  account: number;
  held: number;
  worth: number;
  symbol: string | null;
  shares: number | null;
  /** No prices are left, so it cannot be valued */
  gone: boolean;
  /** A purchase the user typed in for it before */
  typed: { day: string; shares: number; price: number } | null;
};
export type Account = { id: number; name: string; owner: string; retirement: boolean };
export type Holding = {
  symbol: string;
  name: string;
  shares: number;
  average_cost: number | null;
  price: number;
  price_time: number;
  /** null if there is only the user's own trade to go by */
  price_source: string | null;
  old: boolean;
  /** No longer trades, or its ticker is another company's now. It counts at the last price there is. */
  left: "gone" | "other" | null;
  change_pct: number | null;
  value: number;
  dividends: number;
  gain: number;
  /** null if the shares cost nothing in the account shown */
  gain_pct: number | null;
  weight?: number | null;
  sector?: string;
  group?: Group;
  kind: AssetKind;
};
export type AssetKind = "share" | "crypto" | "gold";
export type Group = "stock" | "fund" | "unknown" | "gold" | OwnKind;
export type Against = "sp500" | "nasdaq" | "dow";
/** A company, or all crypto or gold, that is a large part of the money */
export type Large = { group: "stock" | "crypto" | "gold"; name: string | null; value: number; weight: number };
export type OwnKind = "cash" | "bond" | "property" | "crypto" | "other";
/** Cash and other things, with a value the user typed in */
export type Thing = { id: number; account: number; kind: OwnKind; name: string; value: number; day: string };
/** The user's own portfolio, which can be spread over accounts. The practice one has a single account. */
export type Portfolio = Owned & {
  /** null when the gains are plain dollars */
  inflation: Inflation | null;
  /** null while a price is missing, or when nothing is owned */
  today: LastDay | null;
  accounts: Account[];
  scope: string;
  own: Thing[];
  /** With cash and other things. null while a price is missing. */
  together: number | null;
  /** Everything by kind, the largest first. Empty while a price is missing. */
  split: { group: Group; value: number; weight: number }[];
  /** Weights without a home */
  large: Large[];
  moves: { id: number; symbol: string; day: string; shares: number; source: number; target: number }[];
  /** Each account shown, if there is more than one. null when a price is missing. */
  parts: { id: number; own: number; value: number | null; gain: number | null; day_change: number | null }[];
};
/** The last trading day. `late` names holdings without a price from that day. */
export type LastDay = {
  day: string;
  now: boolean;
  change: number;
  pct: number;
  market: { name: string; pct: number } | null;
  rows: { symbol: string; name: string; change: number; pct: number; day: string }[];
  late: string[];
};
export type Owned = {
  trades: Trade[];
  holdings: Holding[];
  sold: Holding[];
  sectors: { name: string; weight: number }[];
  curve: { date: string; value: number; market: number | null }[];
  notes: string[];
  /** null when a price is missing, because a partial total would be wrong. */
  total: {
    value: number;
    day_change: number;
    gain: number;
    dividends: number;
    yearly: number | null;
    since: string;
  } | null;
  /** `why` there is no value: the fund started later, or more was taken out than it would have held */
  market: { name: string; value: number | null; yearly: number | null; why?: "late" | "taken" | null } | null;
};
/** What the money is really in, once the funds are opened up. null without a fund. */
export type Inside = {
  companies: {
    symbol: string | null;
    name: string;
    weight: number;
    direct: number;
    through: { symbol: string; weight: number }[];
  }[];
  count: number;
  rest: number;
  /** Without a filed list, only a fund's ten largest companies are known, and there is no date. */
  funds: { symbol: string; date: string | null; url: string | null; full: boolean }[];
  unread: string[];
  bonds: number;
  other: number;
  /** False when some of the money could not be followed, so the figures are the least it can be. */
  full: boolean;
} | null;
/** Today's holdings taken through a past market fall. null without any. */
export type Falls = {
  value: number;
  falls: Record<
    "2000" | "2008" | "2020" | "2022",
    {
      from: string;
      low: { day: string; pct: number };
      lost: number;
      /** From the start until nothing was lost any more. null when that has not happened. */
      months: number | null;
      market: { pct: number; months: number | null };
      points: { date: string; value: number; market: number }[];
      /** stand_in: what a share that was not listed yet follows, such as "technology stocks" */
      holdings: { symbol: string; pct: number; lost: number; stand_in: string | null }[];
      /** The part of the money whose share was not listed yet, in percent */
      estimated: number;
    }
  >;
} | null;
export type Income = {
  total: number;
  yield: number | null;
  months: { month: string; amount: number }[];
  payments: { symbol: string; day: string; each: number; announced: boolean; amount: number }[];
  none: string[];
  failed: string[];
} | null;
export type SalePart = { shares: number; cost: number; value: number; gain: number };
/** What was sold, and what it would be now. `fund` is null when there is nothing to compare with. */
export type Sold = {
  sales: { symbol: string; name: string; day: string; shares: number; got: number; kept: number; fund: number | null }[];
  /** `rose` counts the sales after which the shares became worth more than the money. */
  total: { got: number; kept: number; fund: number | null; rose: number } | null;
  /** "an S&P 500 fund" */
  fund: string | null;
  /** Without a price now, and sold for a price that cannot be right */
  no_price: string[];
  odd_price: string[];
};
export type SellCheck = {
  symbol: string;
  name: string;
  kind: AssetKind;
  owned: number;
  price: number;
  price_time: number;
  sale: SalePart & {
    /** Held for more than a year, and for less */
    long: SalePart | null;
    short: SalePart | null;
    all_long_on: string | null;
    loss: boolean;
    bought_lately: string | null;
  };
  account: number;
  retirement: boolean;
  /** The accounts shown that own it, the largest first */
  accounts: { id: number; name: string; shares: number }[];
  spun_off: string | null;
  /** The cost was divided between the old and the new company */
  divided: boolean;
  reason: Note | null;
  coming: { kind: "dividend" | "results"; day: string; confirmed: boolean }[];
};
export type Order = {
  id: number;
  symbol: string;
  side: Trade["side"];
  shares: number | null;
  dollars: number | null;
  limit_price: number | null;
  /** A sale's stop loss. Its limit is then the target. */
  stop_price: number | null;
  /** What a purchase sets up once it is filled */
  then_stop: number | null;
  then_target: number | null;
  placed: string;
  status: "waiting" | "filled" | "cancelled" | "refused" | "ended";
  at: string | null;
  price: number | null;
  filled: number | null;
  reason: string | null;
};
export type PractisedRule = {
  id: number;
  symbol: string;
  strategy: string;
  label: string;
  /** Every month if `monthly`, and otherwise once */
  amount: number;
  monthly: boolean;
  fall: number | null;
  started: string;
  /** What to do now. `id` names it, so that an answer cannot be taken for another. */
  says: { id: string; side: Trade["side"]; dollars: number | null; shares: number | null; why: string } | null;
  note: string | null;
  error: string | null;
  account: Practice;
};
export type Progress = {
  id: number;
  /** Trading days practised so far */
  days: number;
  /** Too soon to say anything about the rule */
  early: boolean;
  judge_from: string;
  /** Percent gained since the start, whatever money arrived */
  now: number | null;
  /** How stretches of the same length ended in the test, in percent */
  past: { low: number; usual: number; high: number; place: "worse" | "alike" | "better" } | null;
  own: boolean;
  since: string | null;
  /** What each $100 became */
  curve: { date: string; rule: number; fund: number; own?: number }[];
};
export type Rules = { most: number; rules: PractisedRule[] };
export type Hours = { open: boolean; opens: string };
export type Practice =
  | { started: null }
  | (Owned &
      Hours & {
        started: string;
        start: number;
        cash: number;
        /** Cash that no waiting order needs. */
        free: number | null;
        /** `coming` is what this month has earned so far, paid on `on`. `rate` is in percent a year. */
        interest: { paid: number; coming: number | null; on: string; rate: number | null };
        waiting: Order[];
        failed: Order[];
      });
export type Ticket = Hours & {
  symbol: string;
  name: string;
  price: number;
  price_time: number;
  change_pct: number | null;
  /** What a share costs to buy, and brings when sold. */
  buy: number;
  sell: number;
  owned: number;
  /** Shares that a waiting sale keeps */
  kept: number;
  free: number;
};
/** A trade read from a file. `add` is a suggestion, and `why` says what to look at. */
export type Found = Omit<Trade, "id"> & {
  line: number;
  kind: "new" | "same" | "near" | "short";
  add: boolean;
  why: string | null;
};
export type Import = {
  trades: Found[];
  problems: string[];
  /** The sheets of an Excel file that hold trades, and the one that was read */
  sheets: string[];
  sheet: string | null;
  /** How many of them another account already has */
  elsewhere: number;
};
export type Every = "week" | "fortnight" | "month" | "dividend";
/** The same amount put into one thing again and again, or its dividends, which MMI asks about when more is due */
export type Regular = {
  id: number;
  symbol: string;
  account: number;
  amount: number;
  every: Every;
  since: string;
  due: Found[];
  /** Null for dividends, whose next day only the company knows */
  next: string | null;
};
/** Something that could explain why the broker shows another number of shares */
export type Cause = {
  kind: "split" | "twice" | "spin-off" | "due" | "reinvested" | "account" | "purchase" | "sale" | "unknown";
  /** It accounts for the whole difference */
  fits: boolean;
  say: string;
  trades?: number[];
  since?: string;
  shares?: number | null;
};
export type Matched = {
  symbol: string;
  shown: number;
  ours: number | null;
  state: "same" | "close" | "more" | "less" | "unknown";
  why: Cause[];
};
export type ConditionKind =
  | "debt"
  | "revenue"
  | "operating_margin"
  | "net_margin"
  | "free_cash_flow"
  | "shares"
  | "price_below"
  | "price_above";
export type Note = {
  symbol: string;
  text: string;
  written: string;
  conditions: {
    id: number;
    kind: ConditionKind;
    value: number;
    text: string;
    now: number | null;
    period_end: string | null;
    met: boolean | null;
    met_since: string | null;
  }[];
};
export type Status = {
  feeds: { name: string; ok_at: string | null; failed_at: string | null; error: string | null; working: boolean }[];
  alerts: string[];
  backup: boolean;
  sec: boolean;
  /** Where the SEC contact is kept. */
  contact: "env" | "app" | null;
};
/** `saves` marks the rules that put money in every month. The others have settings that the test picks. */
export type Strategy = { label: string; rule: string; saves?: boolean; settings?: number[]; setting_label?: string };
type Saved = { value: number; gain: number; lowest: number; buys: number; waiting: number };
/** What a rule and what it is compared with gained in one calendar year, in percent. */
type YearPair = { year: number; rule: number | null; other: number | null };
export type SavingTest = {
  strategy: "monthly" | "fall";
  fee_pct: number;
  /** Percent a year on waiting money. Null if the rates could not be had. */
  interest: number | null;
  years: YearPair[];
  amount: number;
  fall: number | null;
  paid: number;
  result: Saved;
  against: Saved;
  curve: { date: string; mine: number; other: number; paid: number; price: number }[];
  buys: { date: string; spent: number; price: number }[];
  sizes: { fall: number; value: number; buys: number; waiting: number }[];
};
export type Stats = {
  total_return: number;
  annual_return: number;
  max_drawdown: number;
  sharpe: number;
};
type MixLine = { value: number; annual_return: number; fall: number; high: string; low: string; back: string | null };
type MixLines<T> = { mix: T; alone: T; fund: T };
export type MixTest = MixLines<MixLine> & {
  parts: { symbol: string; percent: number; now: number }[];
  cash: number;
  interest: number | null;
  /** The part, or the fund, whose prices begin last. */
  youngest: string;
  fee_pct: number;
  years: (MixLines<number> & { year: number })[];
  curve: (MixLines<number> & { date: string })[];
};

export type Backtest = {
  strategy: string;
  fee_pct: number;
  /** Percent a year on money outside the market. Null if the rates could not be had. */
  interest: number | null;
  years: YearPair[];
  result: Stats;
  hold: Stats;
  win_rate: number | null;
  curve: { date: string; strategy: number; hold: number; price: number }[];
  trades: { entry_date: string; exit_date: string; entry: number; exit: number; return_pct: number }[];
  windows: {
    start: string;
    end: string;
    setting: number;
    stop: number;
    target: number | null;
    return_pct: number;
  }[];
  heatmap: { settings: number[]; stops: number[]; sharpe: (number | null)[][] };
  tested: number;
};

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  if (SITE) {
    const { siteRequest } = await import("./site");
    const data = (await siteRequest(path)) as T;
    options.signal?.throwIfAborted();
    return data;
  }
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: options.body ? { "Content-Type": "application/json" } : undefined,
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new Error("The app's server is not running. Start it, then reload this page.");
  }
  if (response.status === 204) return undefined as T;
  const body = (await response.text().then(readPlain).catch(() => null)) as { detail?: unknown } | null;
  if (!response.ok) {
    const detail = typeof body?.detail === "string" ? body.detail : null;
    throw new Error(detail ?? "The data provider did not respond. Try again in a minute.");
  }
  return body as T;
}

/** Loads a path, cancels when it changes, and never shows the previous path's data. */
/** The last answers of the main pages, so that going back to one shows it at once. Newer ones then replace them. */
const seen = new Map<string, unknown>();
const MOST = 40;

function keep(path: string, data: unknown) {
  seen.delete(path);
  seen.set(path, data);
  if (seen.size > MOST) seen.delete(seen.keys().next().value!);
}

/** `remember` is for pages that only show something. A form would start with values that may have changed since. */
export function useApi<T>(path: string | null, remember = false) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path: null });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!path) return;
    const abort = new AbortController();
    request<T>(path, { signal: abort.signal })
      .then((data) => {
        if (remember) keep(path, data);
        setState({ path, data });
      })
      .catch((e: Error) => e.name !== "AbortError" && setState({ path, error: e.message }));
    return () => abort.abort();
  }, [path, attempt, remember]);
  const before = remember && path ? (seen.get(path) as T | undefined) : undefined;
  const current = state.path === path ? state : { data: before, error: undefined };
  return {
    data: current.data,
    error: current.error,
    loading: path !== null && current.data === undefined && !current.error,
    reload: () => setAttempt((n) => n + 1),
  };
}
