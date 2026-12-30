import { useEffect, useRef } from "react";
import { useLocation, useNavigationType } from "react-router-dom";

/** How far down each visited page was, by its place in the browser's history. */
const places = new Map<string, number>();
const PATIENCE = 10_000; // the parts of a page load one after another

export const wasHere = (key: string) => places.has(key);

/** Calls `go` each time the page grows, until the reader touches it. Returns a way to stop. */
export function whileLoading(go: () => void, ended?: () => void): () => void {
  const watch = new ResizeObserver(go);
  const touched = ["wheel", "touchmove", "keydown", "pointerdown"];
  const stop = () => {
    watch.disconnect();
    clearTimeout(late);
    for (const kind of touched) removeEventListener(kind, stop);
    ended?.();
    ended = undefined;
  };
  const late = setTimeout(stop, PATIENCE);
  for (const kind of touched) addEventListener(kind, stop, { passive: true });
  go();
  watch.observe(document.getElementById("main")!);
  return stop;
}

/** A new page starts at its top. Going back to one returns to where you were. */
export function useScroll() {
  const { pathname, key } = useLocation();
  const back = useNavigationType() === "POP";
  const last = useRef<string>(undefined);
  useEffect(() => {
    history.scrollRestoration = "manual"; // the browser would try before the page has its height
  }, []);
  useEffect(() => {
    const before = last.current;
    last.current = pathname;
    let waiting = false; // a page that is still short would replace the place with a smaller one
    const save = () => {
      if (!waiting) places.set(key, scrollY);
    };
    addEventListener("scroll", save, { passive: true });
    const place = back ? places.get(key) : undefined;
    let stop: (() => void) | undefined;
    if (place) {
      waiting = true;
      stop = whileLoading(
        () => window.scrollTo({ top: place, behavior: "instant" }),
        () => {
          waiting = false;
        },
      );
    } else if (before !== pathname) window.scrollTo(0, 0);
    return () => {
      removeEventListener("scroll", save);
      stop?.();
    };
  }, [key]);
}
