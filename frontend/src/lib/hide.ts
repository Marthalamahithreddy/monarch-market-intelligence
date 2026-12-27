import { useSyncExternalStore } from "react";

const KEY = "mmi-hide-amounts";
/** Always the same length, so that it does not give away the size. */
export const DOTS = "\u2022\u2022\u2022";
const asking = new Set<() => void>();

function saved(): boolean {
  try {
    return localStorage.getItem(KEY) === "yes";
  } catch {
    return false;
  }
}
let hidden = saved();

function change(to: boolean) {
  hidden = to;
  for (const tell of asking) tell();
}
// Another tab with MMI follows at once.
window.addEventListener("storage", (e) => {
  if (e.key === KEY || e.key === null) change(saved());
});

export function hideAmounts(to: boolean) {
  try {
    if (to) localStorage.setItem(KEY, "yes");
    else localStorage.removeItem(KEY);
  } catch {
    // It still counts until the page is closed.
  }
  change(to);
}

/** Whether the user's own amounts are hidden. A page that shows some calls this, so that it changes at once. */
export const useHidden = () =>
  useSyncExternalStore(
    (tell) => {
      asking.add(tell);
      return () => asking.delete(tell);
    },
    () => hidden,
  );

/** Practice money is not the user's own, so only the pages of the real portfolio hide amounts. */
export const isHidden = () => hidden && window.location.pathname.startsWith("/portfolio");

/** For a sentence that was written with amounts in it. */
export const hideIn = (text: string) => (hidden ? text.replace(/\$\d[\d,]*(\.\d+)?/g, `$${DOTS}`) : text);
