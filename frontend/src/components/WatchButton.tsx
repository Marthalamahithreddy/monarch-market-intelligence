import { useState } from "react";
import { useWatchlist } from "../lib/watch";

export function WatchButton({ symbol }: { symbol: string }) {
  const { data, busy, change } = useWatchlist();
  const [problem, setProblem] = useState<string | null>(null);
  if (!data) return null;
  const watching = data.stocks.some((s) => s.symbol === symbol);
  return (
    <>
      <button
        type="button"
        className={watching ? "watch on" : "watch"}
        disabled={busy}
        onClick={async () => setProblem(await change(`/watchlist/${symbol}`, watching ? "DELETE" : "PUT"))}
      >
        <i aria-hidden="true" />
        {watching ? "Remove from watchlist" : "Add to watchlist"}
      </button>
      {problem && <span role="alert">{problem}</span>}
    </>
  );
}
