import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { type Backtest, request, type SavingTest } from "../lib/api";
import { rulesChanged } from "../lib/rules";
import { Failed } from "./Bits";

/** From a test of the past to practising the same rule from today, or trading the stock by one's own choice. */
export function PractiseRule({ symbol, test }: { symbol: string; test: Backtest | SavingTest }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  async function start() {
    setBusy(true);
    const { strategy, fee_pct } = test;
    // A rule that trades in and out starts with what it was tested with.
    const money = "paid" in test ? { amount: test.amount, ...(test.fall && { fall: test.fall }) } : { amount: 10_000 };
    try {
      await request("/practice/rules", { method: "POST", body: JSON.stringify({ symbol, strategy, fee_pct, ...money }) });
      rulesChanged();
      navigate("/practice/rules");
    } catch (e) {
      setProblem((e as Error).message);
      setBusy(false);
    }
  }
  return (
    <div className="onward">
      <p className="actions">
        <button type="button" className="primary" disabled={busy} onClick={start}>
          {busy ? "Starting" : "Practise this rule"}
        </button>
        <Link to={`/practice?symbol=${encodeURIComponent(symbol)}`}>Or trade {symbol} yourself with pretend money</Link>
      </p>
      <div role="status">{problem && <Failed message={problem} />}</div>
    </div>
  );
}
