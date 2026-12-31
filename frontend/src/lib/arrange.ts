/** The order of the sections on a company's page, and which are put away. One order holds for every company. */
import { useEffect, useSyncExternalStore } from "react";
import { request } from "./api";

/** Every section by the name on its tab, in the usual order. */
export const SECTIONS = {
  price: "Price",
  signs: "Warning signs",
  outlook: "Outlook",
  market: "Against the market",
  financials: "Financials",
  debt: "Debt",
  sales: "Sales parts",
  valuation: "Valuation",
  quarter: "Latest quarter",
  words: "Its words",
  filings: "Filings",
  tryit: "Try it",
  drivers: "What moves it",
  results: "After earnings",
  dividends: "Dividends",
  insiders: "Insider buying",
  holders: "Biggest holders",
  reason: "Your reason",
  headlines: "Headlines",
  about: "About",
} as const;
export type Section = keyof typeof SECTIONS;
const USUAL = Object.keys(SECTIONS) as Section[];

type Saved = { sections: string[]; away: string[] };
/** `sections` has all of them, so that one that is brought back returns to its old place. */
export type Order = { sections: Section[]; away: Section[] };

/** What was saved, with the sections that a later version added after the one they usually follow. */
function complete({ sections, away }: Saved): Order {
  const known = (id: string): id is Section => id in SECTIONS;
  const order = sections.filter(known);
  if (!order.length) return { sections: USUAL, away: [] };
  USUAL.forEach((id, i) => {
    if (!order.includes(id)) order.splice(i ? order.indexOf(USUAL[i - 1]) + 1 : 0, 0, id);
  });
  return { sections: order, away: away.filter(known) };
}

/** Both lists in words, for an order that comes from a file. */
export function orderWords(saved: Saved): string {
  const { sections, away } = complete(saved);
  const names = (of: Section[]) => of.map((id) => SECTIONS[id]).join(", ");
  return `${names(sections.filter((id) => !away.includes(id)))}.${away.length ? ` Put away: ${names(away)}.` : ""}`;
}

const isUsual = (o: Order) => !o.away.length && o.sections.every((id, i) => id === USUAL[i]);

type State = { order: Order; ready: boolean; problem: string | null };
let state: State = { order: { sections: USUAL, away: [] }, ready: false, problem: null };
let changes = 0; // a slow answer must not undo what was changed since
let saving: Promise<unknown> = Promise.resolve();
const listeners = new Set<() => void>();

function set(change: Partial<State>) {
  state = { ...state, ...change };
  for (const tell of listeners) tell();
}
const subscribe = (tell: () => void) => {
  listeners.add(tell);
  return () => listeners.delete(tell);
};

/** The page follows at once. If it cannot be saved, it goes back to what it was. */
export function arrange(order: Order) {
  const before = state.order;
  const mine = ++changes;
  set({ order, problem: null });
  const body = JSON.stringify(isUsual(order) ? { sections: [], away: [] } : order);
  saving = saving
    .then(() => request("/page-order", { method: "PUT", body }))
    .catch((e: Error) => set(mine === changes ? { order: before, problem: e.message } : { problem: e.message }));
  return saving;
}
export const toUsual = () => arrange({ sections: USUAL, away: [] });

/** The order as it is now. */
export function useOrder() {
  const now = useSyncExternalStore(subscribe, () => state);
  return { ...now, usual: isUsual(now.order) };
}

/** Asks for the order on each visit, because another tab can have changed it. True once it is known. */
export function useOrderReady(): boolean {
  const { ready } = useOrder();
  useEffect(() => {
    const asked = changes;
    request<Saved>("/page-order")
      .then((saved) => set(asked === changes ? { order: complete(saved), ready: true } : { ready: true }))
      .catch(() => set({ ready: true })); // the usual order is better than no page
  }, []);
  return ready;
}

/** The order after moving a section one place or to the top, past those that are put away. */
export function moved({ sections, away }: Order, id: Section, to: "up" | "down" | "top"): Order {
  const shown = sections.filter((s) => !away.includes(s));
  const at = shown.indexOf(id);
  const beside = to === "top" ? shown[0] : shown[at + (to === "up" ? -1 : 1)];
  if (!beside || beside === id) return { sections, away };
  const rest = sections.filter((s) => s !== id);
  rest.splice(rest.indexOf(beside) + (to === "down" ? 1 : 0), 0, id);
  return { sections: rest, away };
}
