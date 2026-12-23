import { useEffect, useRef } from "react";
import type { Hours } from "./api";

/** Runs something again and again while the market is open and the page can be seen, and once it has opened. */
export function useWhileOpen(hours: Hours | undefined, every: number, run: () => void) {
  const latest = useRef(run);
  latest.current = run;
  const { open, opens } = hours ?? {};
  useEffect(() => {
    if (!opens) return;
    const check = () => {
      if (!document.hidden && (open || Date.now() >= Date.parse(opens))) latest.current();
    };
    const timer = setInterval(check, every);
    document.addEventListener("visibilitychange", check);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [open, opens, every]);
}
