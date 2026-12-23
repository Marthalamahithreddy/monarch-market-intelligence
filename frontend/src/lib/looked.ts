import type { NewsItem } from "./api";

const KEY = "mmi-looked";
const VISIT = 30 * 60 * 1000; // coming back sooner continues the same visit, so a reload loses nothing
const DAY = 864e5;
const MOST = 500;
type Looked = { at: number; since: number | null; seen: string[]; shown: string[] };

function read(): Looked | null {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "null");
    return Array.isArray(saved?.seen) && Array.isArray(saved.shown) && typeof saved.at === "number" ? saved : null;
  } catch {
    return null;
  }
}
function write(looked: Looked) {
  try {
    localStorage.setItem(KEY, JSON.stringify({ ...looked, seen: looked.seen.slice(-MOST) }));
  } catch {
    // Without storage every visit is the first.
  }
}

/** What was not there on earlier visits, and when the last of those was. `until` is the day the list ends. */
export function sinceLastLook(items: NewsItem[], until: string): { fresh: NewsItem[]; since: number | null } {
  const now = Date.now();
  let looked = read() ?? { at: now, since: null, seen: [], shown: [] };
  if (now - looked.at > VISIT) looked = { at: now, since: looked.at, seen: [...looked.seen, ...looked.shown], shown: [] };
  const seen = new Set(looked.seen);
  // Older items can still appear, when a stock was only just added. They are not news since the last visit.
  const from = looked.since === null ? Date.parse(until) - 7 * DAY : looked.since - 2 * DAY;
  const fresh = items.filter((i) => !seen.has(i.id) && Date.parse(i.at.slice(0, 10)) >= from);
  write({ ...looked, at: now, shown: [...new Set([...looked.shown, ...fresh.map((i) => i.id)])] });
  return { fresh, since: looked.since };
}

export function markSeen() {
  const looked = read();
  if (looked) write({ at: Date.now(), since: Date.now(), seen: [...looked.seen, ...looked.shown], shown: [] });
}
