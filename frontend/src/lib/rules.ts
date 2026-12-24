import { useEffect, useState } from "react";
import { request, SITE } from "./api";

const CHANGED = "mmi-rules";
const EVERY = 5 * 60 * 1000;

/** Call after anything that can change what the rules say. */
export const rulesChanged = () => window.dispatchEvent(new Event(CHANGED));

/** How many practised rules want an answer. */
export function useRulesWaiting(): number {
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (SITE) return;
    const check = () =>
      request<{ count: number }>("/practice/rules/waiting")
        .then((d) => setCount(d.count))
        .catch(() => {}); // the page itself says what went wrong
    check();
    const timer = setInterval(check, EVERY);
    window.addEventListener(CHANGED, check);
    return () => {
      clearInterval(timer);
      window.removeEventListener(CHANGED, check);
    };
  }, []);
  return count;
}
