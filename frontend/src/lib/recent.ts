import { readPlain } from "./plain";

/** `alike`: only a guess, because the name is spelled alike. */
export type Company = { symbol: string; name: string; alike?: boolean };
const KEY = "mmi-recent";
const MOST = 5;

/** Companies opened lately, newest first. Kept only in this browser. */
export function recent(): Company[] {
  try {
    const saved = readPlain(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(saved) ? saved.filter((c) => typeof c?.symbol === "string" && typeof c?.name === "string") : [];
  } catch {
    return [];
  }
}
export function remember({ symbol, name }: Company) {
  try {
    const others = recent().filter((c) => c.symbol !== symbol);
    localStorage.setItem(KEY, JSON.stringify([{ symbol, name }, ...others].slice(0, MOST)));
  } catch {
    // Without storage there is simply no recent list.
  }
}
export function forget() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // Nothing was stored.
  }
}
