import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { type Strategy, request } from "../lib/api";
import { day, number, percent } from "../lib/format";
import { Failed } from "./Bits";
import { dollars } from "./Owned";
import { Segments } from "./Segments";

type Which = "spread" | "mine";
type One = { symbol: string; since: string; rule: number; other: number; rule_drop?: number; other_drop?: number };
type Row = { symbol: string; found?: One; problem?: string };
export type Asked = { strategy: string; fee_pct: number; amount: number; fall: number };

const NAMES: Record<Which, string> = { spread: "30 S&P 500 companies", mine: "What I own or watch" };

const middle = (values: number[]) => {
  const s = [...values].sort((a, b) => a - b);
  return (s[Math.floor((s.length - 1) / 2)] + s[Math.ceil((s.length - 1) / 2)]) / 2;
};

/** The same rule on many stocks, one after another, because one good result can be luck. */
export function ManyStocks({ info, asked }: { info: Strategy; asked: Asked }) {
  const [params, setParams] = useSearchParams();
  const which = params.get("many") as Which | null;
  const [state, setState] = useState<{ rows: Row[]; count: number; of: number; error?: string } | null>(null);
  const [again, setAgain] = useState(0);
  const body = JSON.stringify(asked);

  useEffect(() => {
    setState(null);
    if (which !== "spread" && which !== "mine") return;
    const abort = new AbortController();
    (async () => {
      const { symbols, of } = await request<{ symbols: string[]; of: number }>(`/backtest/stocks?which=${which}`, { signal: abort.signal });
      const rows: Row[] = [];
      setState({ rows, count: symbols.length, of });
      for (const symbol of symbols) {
        try {
          const found = await request<One>("/backtest/one", {
            method: "POST",
            body: JSON.stringify({ ...JSON.parse(body), symbol }),
            signal: abort.signal,
          });
          rows.push({ symbol, found });
        } catch (e) {
          if (abort.signal.aborted) return;
          rows.push({ symbol, problem: (e as Error).message });
        }
        if (abort.signal.aborted) return;
        setState({ rows: [...rows], count: symbols.length, of });
      }
    })().catch((e: Error) => !abort.signal.aborted && setState({ rows: [], count: 0, of: 0, error: e.message }));
    return () => abort.abort();
  }, [which, body, again]);

  const choose = (to: Which) => setParams((old) => ({ ...Object.fromEntries(old), many: to }), { replace: true });
  const link = (symbol: string) => {
    const to = new URLSearchParams(params);
    to.delete("many");
    to.set("symbol", symbol);
    return `/practice/test?${to}`;
  };

  const waits = asked.strategy === "fall";
  const rows = state?.rows ?? [];
  const found = rows.flatMap((r) => (r.found ? [r.found] : [])).sort((a, b) => b.rule / b.other - a.rule / a.other);
  if (!waits) found.sort((a, b) => b.rule - b.other - (a.rule - a.other));
  const failed = rows.filter((r) => r.problem);
  const done = !!state && !state.error && rows.length === state.count;
  const ahead = found.filter((r) => r.rule > r.other).length;
  const other = waits ? "buying every month" : "holding";
  const label = waits ? `Waiting for a ${number(asked.fall, Number.isInteger(asked.fall) ? 0 : 1)}% fall` : info.label;
  const show = (v: number) => (waits ? dollars(v) : percent(v, 1, true));
  const gap = found.length ? middle(found.map((r) => (r.rule / r.other - 1) * 100)) : 0;
  const calmer = found.filter((r) => (r.rule_drop ?? 0) > (r.other_drop ?? 0)).length;

  return (
    <section className="many">
      <h2>{done && found.length ? `${label} beat ${other} in ${ahead || "none"} of ${found.length} stocks` : "Was it luck?"}</h2>
      {!state && <p className="prose">One stock proves little. Try the same rule on up to 30 others. The first time takes about a minute.</p>}
      {which ? (
        <Segments label="Which stocks" options={{ spread: "30 companies", mine: "My stocks" }} names={NAMES} value={which} onChange={choose} />
      ) : (
        <p className="actions">
          {(Object.keys(NAMES) as Which[]).map((key) => (
            <button key={key} type="button" onClick={() => choose(key)}>
              {NAMES[key]}
            </button>
          ))}
        </p>
      )}
      <div role="status">
        {state && !state.error && !done && (
          <p>
            Tested {rows.length} of {state.count}. You can keep reading.
          </p>
        )}
      </div>
      {state?.error && <Failed message={state.error} retry={() => setAgain(again + 1)} />}
      {done && !state.count && <p>You don't own or watch any stocks yet. Add some, or choose the 30 companies.</p>}
      {done && found.length > 0 && (
        <p className="prose">
          {waits
            ? `In the middle of the list, waiting ended ${percent(Math.abs(gap), 1)} ${gap < 0 ? "behind" : "ahead"}.`
            : `In the middle of the list, the rule made ${show(middle(found.map((r) => r.rule)))} a year and holding ${show(middle(found.map((r) => r.other)))}. Its worst drop was smaller than the stock's own in ${calmer} of ${found.length}.`}{" "}
          {which === "spread"
            ? "The companies come from every sector and were not chosen by how they did. But all of them are still in the index, so failures are missing."
            : "You may have picked these because they did well, which flatters holding them."}
          {state.of > state.count && ` These are the first ${state.count} of your ${state.of}.`}
        </p>
      )}
      {found.length > 0 && (
        <details>
          <summary>List {found.length === 1 ? "the one stock" : `all ${found.length} stocks`}</summary>
          <div className="scroll">
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Stock</th>
                  <th scope="col">{waits ? "Waiting" : `${info.label}, a year`}</th>
                  <th scope="col">{waits ? "Every month" : "Holding, a year"}</th>
                  <th scope="col">Tested since</th>
                </tr>
              </thead>
              <tbody>
                {found.map((r) => (
                  <tr key={r.symbol}>
                    <th scope="row">
                      <Link to={link(r.symbol)}>{r.symbol}</Link>
                    </th>
                    <td>{r.rule > r.other ? <strong>{show(r.rule)}</strong> : show(r.rule)}</td>
                    <td>{show(r.other)}</td>
                    <td>{day(r.since)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="fine">The rule's figure is bold where it did better. Stocks often rise and fall together, so 30 stocks are not 30 separate proofs.</p>
        </details>
      )}
      {done && failed.length > 0 && (
        <p className="fine">
          Left out: {failed.map((r) => r.symbol).join(", ")}. Their price history is too short or could not be loaded.
        </p>
      )}
    </section>
  );
}
