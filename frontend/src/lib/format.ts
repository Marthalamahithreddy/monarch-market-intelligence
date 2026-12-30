import type { Line } from "./api";

const MINUS = "\u2212";
const DASH = "-";
/** Uses a real minus sign, and drops it when the number rounds to zero. */
const signed = (text: string) => (/[1-9]/.test(text) ? text.replace("-", MINUS) : text.replace("-", ""));

/** 3240000000000 becomes 3.24T. */
export function compact(value: number | null | undefined, currency = ""): string {
  if (value == null) return DASH;
  const size = Math.abs(value);
  const [divide, unit] =
    size >= 1e12 ? [1e12, "T"] : size >= 1e9 ? [1e9, "B"] : size >= 1e6 ? [1e6, "M"] : size >= 1e3 ? [1e3, "K"] : [1, ""];
  const scaled = size / divide;
  const text = scaled.toFixed(scaled >= 100 ? 0 : scaled >= 10 ? 1 : 2);
  return `${value < 0 ? MINUS : ""}${currency}${text}${unit}`;
}

/** Never a bare "$" for another country's dollars. */
const SIGNS: Record<string, string> = { USD: "$", CAD: "C$", AUD: "A$", HKD: "HK$", EUR: "€", GBP: "£" };
export const sign = (currency: string | null | undefined) => (currency ? (SIGNS[currency] ?? `${currency} `) : "$");
const NAMES: Record<string, string> = { USD: "US dollars", CAD: "Canadian dollars", EUR: "euros", GBP: "British pounds", CNY: "Chinese yuan", JPY: "Japanese yen" };
export const moneyName = (currency: string) => NAMES[currency] ?? currency;

export function percent(value: number | null | undefined, digits = 1, plus = false): string {
  if (value == null) return DASH;
  const text = Math.abs(value) < 1000 ? signed(value.toFixed(digits)) : number(value, digits);
  return `${plus && value > 0 && /[1-9]/.test(text) ? "+" : ""}${text}%`;
}

export function number(value: number | null | undefined, digits = 2): string {
  if (value == null) return DASH;
  return signed(value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits }));
}

export function money(value: number | null | undefined): string {
  return value == null ? DASH : `$${number(value)}`;
}

/** June 2032, from 2032-06 */
export const monthName = (of: string) =>
  new Date(`${of}-15T12:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", month: "long", year: "numeric" });

/** 66 months, as 5 years and 6 months. */
export const span = (months: number) => {
  const [y, m] = [Math.floor(months / 12), months % 12];
  return [y && `${y} ${y === 1 ? "year" : "years"}`, m && `${m} ${m === 1 ? "month" : "months"}`].filter(Boolean).join(" and ");
};

/** Reads YYYY-MM-DD as a calendar day, so time zones cannot move it. */
export function day(date: string, style: "full" | "month" = "full"): string {
  return new Date(`${date.slice(0, 10)}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    year: "numeric",
    month: "short",
    ...(style === "full" ? { day: "numeric" } : {}),
  });
}

/** Thu, Jan 14 */
export function weekday(date: string): string {
  return new Date(`${date.slice(0, 10)}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "short",
    month: "short",
    day: "numeric",
  });
}

/** A price or event time, in New York, where the market is. */
export function moment(time: string | number): string {
  const text = new Date(typeof time === "number" ? time * 1000 : time).toLocaleString("en-US", {
    timeZone: "America/New_York",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
  return `${text} New York time`;
}

/** A time within the trading day in New York: 3:55 PM */
export function hour(time: number): string {
  return new Date(time * 1000).toLocaleTimeString("en-US", { timeZone: "America/New_York", hour: "numeric", minute: "2-digit" });
}

export const LINES: Record<Line, { label: string; kind: "money" | "percent" | "count" | "each" }> = {
  revenue: { label: "Revenue", kind: "money" },
  revenue_growth: { label: "Revenue growth", kind: "percent" },
  gross_profit: { label: "Gross profit", kind: "money" },
  gross_margin: { label: "Gross margin", kind: "percent" },
  operating_income: { label: "Operating income", kind: "money" },
  operating_margin: { label: "Operating margin", kind: "percent" },
  net_income: { label: "Net income", kind: "money" },
  net_margin: { label: "Net margin", kind: "percent" },
  eps: { label: "Earnings per share", kind: "each" },
  operating_cash_flow: { label: "Operating cash flow", kind: "money" },
  capex: { label: "Capital spending", kind: "money" },
  free_cash_flow: { label: "Free cash flow", kind: "money" },
  dividends_paid: { label: "Dividends paid", kind: "money" },
  assets: { label: "Total assets", kind: "money" },
  liabilities: { label: "Total liabilities", kind: "money" },
  equity: { label: "Shareholder equity", kind: "money" },
  cash: { label: "Cash", kind: "money" },
  debt: { label: "Debt", kind: "money" },
  shares: { label: "Share count", kind: "count" },
  return_on_equity: { label: "Return on equity", kind: "percent" },
};

/** With a currency, amounts of money carry its sign. */
export function lineValue(line: Line, value: number | null | undefined, currency?: string | null): string {
  const { kind } = LINES[line];
  const before = currency && value != null ? sign(currency) : "";
  return kind === "percent" ? percent(value) : kind === "each" ? (value != null && value < 0 ? MINUS : "") + before + number(value == null ? value : Math.abs(value)) : compact(value, kind === "money" ? before : "");
}
