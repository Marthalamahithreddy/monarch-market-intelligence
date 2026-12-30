import { useSyncExternalStore } from "react";

type Offer = { text: string; undo: () => Promise<unknown> };
let offer: Offer | null = null;
const listeners = new Set<() => void>();

/** Says what was just taken away and offers to put it back. A newer offer replaces an older one. */
export function offerUndo(text: string, undo: () => Promise<unknown>) {
  set({ text, undo });
}
export function set(to: Offer | null) {
  offer = to;
  for (const tell of listeners) tell();
}
export const useOffer = () =>
  useSyncExternalStore(
    (tell) => {
      listeners.add(tell);
      return () => listeners.delete(tell);
    },
    () => offer,
  );
