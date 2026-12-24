import { useWatchlist } from "../lib/watch";

/** Turns messages on the screen on or off. The browser asks for permission the first time. */
export function NotifyButton({ failed }: { failed: (problem: string | null) => void }) {
  const { notify, canNotify, setNotify } = useWatchlist();
  if (!canNotify) return null;
  return (
    <button type="button" aria-pressed={notify} onClick={async () => failed(await setNotify(!notify))}>
      {notify ? "Turn off notifications" : "Turn on notifications"}
    </button>
  );
}
