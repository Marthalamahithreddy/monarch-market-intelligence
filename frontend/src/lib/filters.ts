/** The screener's filters: what can be filtered, how a range reads, and how it is kept in the address. */
import type { Filters, Row } from "./api";

export type Range = { min: number | null; max: number | null };
type Step = Range & { label: string };
export type Field = {
  key:
    | "market_cap"
    | "pe"
    | "change_pct"
    | "vs_sma50"
    | "vs_sma200"
    | "rsi14"
    | "rel_volume"
    | "from_high"
    | "sales_growth"
    | "sales_growth_3y"
    | "margin"
    | "profit_run"
    | "cash_margin"
    | "debt_years";
  label: string;
  help: string;
  /** What stands before and after the number someone types. */
  before?: string;
  after?: string;
  /** Row value for each 1 typed: company value is typed in billions, and "10% below" is stored as -10. */
  scale: number;
  steps: Step[];
};

const step = (label: string, min: number | null, max: number | null): Step => ({ label, min, max });
const AVERAGE = [
  step("20% or more below", null, -20),
  step("10% or more below", null, -10),
  step("5% or more below", null, -5),
  step("Below", null, 0),
  step("Above", 0, null),
  step("5% or more above", 5, null),
  step("10% or more above", 10, null),
  step("20% or more above", 20, null),
];

/** About the price. */
export const PRICE: Field[] = [
  {
    key: "market_cap",
    label: "Company value",
    help: "Share price times the number of shares.",
    before: "$",
    after: "B",
    scale: 1e9,
    steps: [
      step("Under $300M", null, 0.3),
      step("$300M to $2B", 0.3, 2),
      step("$2B to $10B", 2, 10),
      step("Under $10B", null, 10),
      step("$10B to $20B", 10, 20),
      step("$20B to $30B", 20, 30),
      step("$30B to $50B", 30, 50),
      step("$50B to $100B", 50, 100),
      step("$100B to $200B", 100, 200),
      step("$200B to $500B", 200, 500),
      step("$500B to $1T", 500, 1000),
      step("Over $1T", 1000, null),
    ],
  },
  {
    key: "pe",
    label: "Price to earnings",
    help: "What you pay for $1 of the last year's profit. Companies that made a loss have none.",
    scale: 1,
    steps: [
      step("Under 10", null, 10),
      step("10 to 15", 10, 15),
      step("15 to 20", 15, 20),
      step("20 to 25", 20, 25),
      step("25 to 30", 25, 30),
      step("30 to 40", 30, 40),
      step("40 to 60", 40, 60),
      step("Over 60", 60, null),
    ],
  },
  {
    key: "change_pct",
    label: "Today",
    help: "Change since the previous close. Type a fall with a minus, such as -2.",
    after: "%",
    scale: 1,
    steps: [
      step("Down 5% or more", null, -5),
      step("Down 3% or more", null, -3),
      step("Down 2% or more", null, -2),
      step("Down 1% or more", null, -1),
      step("Up 1% or more", 1, null),
      step("Up 2% or more", 2, null),
      step("Up 3% or more", 3, null),
      step("Up 5% or more", 5, null),
    ],
  },
  {
    key: "vs_sma50",
    label: "vs 50-day",
    help: "Price against its average of the last 50 trading days. Type a minus for below.",
    after: "%",
    scale: 1,
    steps: AVERAGE,
  },
  {
    key: "vs_sma200",
    label: "vs 200-day",
    help: "Price against its average of the last 200 trading days. Type a minus for below.",
    after: "%",
    scale: 1,
    steps: AVERAGE,
  },
  {
    key: "rsi14",
    label: "Momentum",
    help: "RSI, from 0 to 100. Under 30 means it fell unusually fast, over 70 that it rose unusually fast.",
    scale: 1,
    steps: [
      step("Under 30", null, 30),
      step("30 to 40", 30, 40),
      step("40 to 50", 40, 50),
      step("50 to 60", 50, 60),
      step("60 to 70", 60, 70),
      step("Over 70", 70, null),
    ],
  },
  {
    key: "rel_volume",
    label: "Volume",
    help: "Shares traded today against a usual day, which is 1x.",
    after: "x",
    scale: 1,
    steps: [
      step("Under 0.5x", null, 0.5),
      step("0.5x to 1x", 0.5, 1),
      step("1x to 1.5x", 1, 1.5),
      step("Over 1.5x", 1.5, null),
      step("Over 2x", 2, null),
      step("Over 3x", 3, null),
    ],
  },
  {
    key: "from_high",
    label: "Below high",
    help: "How far the price is under its highest point of the last year.",
    after: "%",
    scale: -1,
    steps: [
      step("Within 2%", null, 2),
      step("Within 5%", null, 5),
      step("Within 10%", null, 10),
      step("10% to 20%", 10, 20),
      step("20% to 30%", 20, 30),
      step("30% to 50%", 30, 50),
      step("50% or more", 50, null),
    ],
  },
];

const GROWTH = [
  step("Falling", null, 0),
  step("0% to 5%", 0, 5),
  step("5% to 10%", 5, 10),
  step("Over 5%", 5, null),
  step("Over 10%", 10, null),
  step("Over 15%", 15, null),
  step("Over 25%", 25, null),
  step("Over 50%", 50, null),
];
const OF_SALES = [
  step("Below $0", null, 0),
  step("$0 to $5", 0, 5),
  step("$5 to $10", 5, 10),
  step("Over $5", 5, null),
  step("Over $10", 10, null),
  step("Over $20", 20, null),
  step("Over $30", 30, null),
];

/** About the business, from its yearly reports to the SEC. */
export const BUSINESS: Field[] = [
  {
    key: "sales_growth",
    label: "Sales growth",
    help: "Sales in the last full year against the year before. Buying another company counts too.",
    after: "%",
    scale: 1,
    steps: GROWTH,
  },
  {
    key: "sales_growth_3y",
    label: "Growth over 3 years",
    help: "How much sales grew a year, on average over the last three years. One good year counts less here.",
    after: "%",
    scale: 1,
    steps: GROWTH,
  },
  {
    key: "margin",
    label: "Profit",
    help: "What is left of each $100 of sales after all costs and tax, in the last full year.",
    before: "$",
    scale: 1,
    steps: OF_SALES,
  },
  {
    key: "profit_run",
    label: "Years of profit",
    help: "Years in a row with a profit, up to the last full one. It counts to 10. Newer companies have fewer.",
    scale: 1,
    steps: [step("None last year", null, 0), step("3 or more", 3, null), step("5 or more", 5, null), step("All of the last 10", 10, null)],
  },
  {
    key: "cash_margin",
    label: "Spare cash",
    help: "Cash left of each $100 of sales after running the business and paying for buildings and machines. Banks and insurers have none here.",
    before: "$",
    scale: 1,
    steps: OF_SALES,
  },
  {
    key: "debt_years",
    label: "Debt",
    help: "Years of the cash its business brings in that it would take to pay back all debt. Banks and insurers have none here, nor do companies that bring in no cash.",
    after: " years",
    scale: 1,
    steps: [
      step("No debt", null, 0),
      step("Under 1 year", null, 1),
      step("Under 2 years", null, 2),
      step("Under 3 years", null, 3),
      step("3 to 5 years", 3, 5),
      step("Over 5 years", 5, null),
    ],
  },
];
export const FIELDS = [...PRICE, ...BUSINESS];

/** Whether a filter about the business is on. */
export const aboutBusiness = ({ ranges }: Filters) => BUSINESS.some((f) => f.key in ranges);

type List = { name: string; means: string; ranges: Filters["ranges"] };
/** Good places to start looking. Every one is made of the filters above, so each can be changed afterwards. */
export const LISTS: List[] = [
  {
    name: "Steady earners",
    means: "A profit in each of the last 10 years, at least $10 of it from each $100 of sales, and little debt.",
    ranges: { profit_run: { min: 10, max: null }, margin: { min: 10, max: null }, debt_years: { min: null, max: 2 } },
  },
  {
    name: "Growing and profitable",
    means: "Sales grew by 15% or more a year for three years and also last year, with a profit and spare cash of $10 or more from each $100.",
    ranges: {
      sales_growth_3y: { min: 15, max: null },
      sales_growth: { min: 15, max: null },
      margin: { min: 10, max: null },
      cash_margin: { min: 10, max: null },
    },
  },
  {
    name: "Profit without debt",
    means: "No debt, and a profit and spare cash of $5 or more from each $100 of sales, for at least five years of profit in a row.",
    ranges: {
      debt_years: { min: null, max: 0 },
      margin: { min: 5, max: null },
      cash_margin: { min: 5, max: null },
      profit_run: { min: 5, max: null },
    },
  },
  {
    name: "Low price for steady profit",
    means: "A price of 15 times the profit or less, with a profit in each of the last 10 years and debt that is not high.",
    ranges: { pe: { min: null, max: 15 }, profit_run: { min: 10, max: null }, debt_years: { min: null, max: 3 } },
  },
  {
    name: "Strong, but far below its high",
    means: "A profit in each of the last 10 years and growing sales, but the price is 30% or more under its high of the past year.",
    ranges: { from_high: { min: null, max: -30 }, profit_run: { min: 10, max: null }, sales_growth: { min: 5, max: null } },
  },
];

const sameRanges = (a: Filters["ranges"], b: Filters["ranges"]) => {
  const keys = Object.keys(a);
  return (
    keys.length === Object.keys(b).length &&
    keys.every((k) => k in b && (a[k].min ?? null) === (b[k].min ?? null) && (a[k].max ?? null) === (b[k].max ?? null))
  );
};
/** The ready-made list that the filters are, whatever the sector. */
export const listOf = (filters: Filters) => LISTS.find((l) => sameRanges(l.ranges, filters.ranges));

export const sameRange = (a: Range, b: Range) => a.min === b.min && a.max === b.max;
const EMPTY: Range = { min: null, max: null };
export const isEmpty = (range: Range) => sameRange(range, EMPTY);

/** A range as typed becomes one the rows can be compared with. The other way round when `back` is set. */
function convert({ scale }: Field, { min, max }: Range, back = false): Range {
  const one = (n: number | null) => (n === null ? null : Number((back ? n / scale : n * scale).toPrecision(12)) + 0);
  return scale < 0 ? { min: one(max), max: one(min) } : { min: one(min), max: one(max) };
}

/** The range on a field, in the numbers a person types. */
export function rangeOf(field: Field, filters: Filters): Range {
  const range = filters.ranges[field.key];
  return range ? convert(field, { min: range.min ?? null, max: range.max ?? null }, true) : EMPTY;
}

export function withRange(field: Field, filters: Filters, range: Range): Filters {
  const { [field.key]: _, ...ranges } = filters.ranges;
  return { ...filters, ranges: isEmpty(range) ? ranges : { ...ranges, [field.key]: convert(field, range) } };
}

export function describe(field: Field, range: Range): string {
  const known = field.steps.find((s) => sameRange(s, range));
  if (known) return known.label;
  const { before = "", after = "" } = field;
  const show = (n: number) =>
    after === "B" && Math.abs(n) >= 1000 ? `${before}${n / 1000}T` : `${n < 0 ? "\u2212" : ""}${before}${Math.abs(n)}${after}`;
  if (range.min === null) return `${show(range.max!)} or less`;
  if (range.max === null) return `${show(range.min)} or more`;
  return `${show(range.min)} to ${show(range.max)}`;
}

/** A whole set of filters, as in "All US companies, Energy, P/E: 15 or less". */
export function inWords(filters: Filters): string {
  const where = { sp500: "S&P 500", all: "All US companies", every: "All US companies of any size" }[filters.scope ?? "sp500"];
  const set = FIELDS.map((f) => [f, rangeOf(f, filters)] as const).filter(([, r]) => !isEmpty(r));
  return [where, ...filters.sectors, ...set.map(([f, r]) => `${f.label}: ${describe(f, r)}`)].join(", ");
}

/** Kept in the address as 10..50, 10.. or ..50, so a filtered page can be bookmarked. */
export function toParams(filters: Filters): URLSearchParams {
  const params = new URLSearchParams(filters.sectors.map((s) => ["sector", s]));
  if (filters.scope !== "all") params.set("list", filters.scope ?? "sp500");
  for (const field of FIELDS) {
    const { min, max } = rangeOf(field, filters);
    if (min !== null || max !== null) params.set(field.key, `${min ?? ""}..${max ?? ""}`);
  }
  return params;
}

const NUMBER = "(-?\\d*\\.?\\d+(?:e[+-]?\\d+)?)?";
const RANGE = new RegExp(`^${NUMBER}\\.\\.${NUMBER}$`);
export function toFilters(params: URLSearchParams): Filters {
  const list = params.get("list");
  let filters: Filters = { scope: list === "sp500" || list === "every" ? list : "all", sectors: [...new Set(params.getAll("sector"))], ranges: {} };
  for (const field of FIELDS) {
    const found = RANGE.exec(params.get(field.key) ?? "");
    if (!found) continue;
    const [min, max] = [found[1], found[2]].map((n) => (n === undefined ? null : Number(n)));
    filters = withRange(field, filters, { min, max });
  }
  return filters;
}

const SMALL = 5e7; // dollars. The same line as in market.py

/** The companies to look through. The smallest ones only when they are asked for. */
export function inScope({ rows, others }: { rows: Row[]; others: Row[] }, scope: Filters["scope"]): Row[] {
  if (scope === "every") return [...rows, ...others];
  return scope === "all" ? [...rows, ...others.filter((r) => (r.market_cap ?? 0) >= SMALL)] : rows;
}

/** Companies that pass every filter. One without a value for a filtered field does not pass. */
export function matching(rows: Row[], { sectors, ranges }: Filters): Row[] {
  const wanted = Object.entries(ranges);
  return rows.filter(
    (row) =>
      (!sectors.length || sectors.includes(row.sector)) &&
      wanted.every(([field, { min, max }]) => {
        if (min == null && max == null) return true;
        const value = row[field as keyof Row] as number | null;
        return value != null && (min == null || value >= min) && (max == null || value <= max);
      }),
  );
}

/** One filter that is on, and the filters without it. */
export type Active = { key: string; label: string; value: string; without: Filters };
export function active(filters: Filters): Active[] {
  const { sectors } = filters;
  const out: Active[] = sectors.length
    ? [
        {
          key: "sector",
          label: "Sector",
          value: sectors.length === 1 ? sectors[0] : `${sectors.length} sectors`,
          without: { ...filters, sectors: [] },
        },
      ]
    : [];
  for (const field of FIELDS) {
    const range = rangeOf(field, filters);
    if (isEmpty(range)) continue;
    out.push({
      key: field.key,
      label: field.label,
      value: describe(field, range),
      without: withRange(field, filters, EMPTY),
    });
  }
  return out;
}
