import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Failed, Loading } from "../components/Bits";
import { LineChart, type Series } from "../components/LineChart";
import { More } from "../components/More";
import { dollars } from "../components/Owned";
import { PickTicker } from "../components/PickTicker";
import { PracticeHead, TestKinds } from "../components/PracticeHead";
import { YearTable } from "../components/YearTable";
import { type MixTest, request } from "../lib/api";
import { day, number, percent } from "../lib/format";

type Row = { key: number; symbol: string; percent: string };
type Mine = { parts: { symbol: string; percent: number }[]; smaller: number; other: boolean };
const MOST = 20;
const READY: [string, string][] = [
  ["60% stocks, 40% bonds", "SPY:60,AGG:40"],
  ["80% stocks, 20% bonds", "SPY:80,AGG:20"],
  ["Stocks, bonds and gold", "SPY:50,AGG:30,GLD:20"],
];

let made = 0;
const read = (parts: string): Row[] =>
  parts.split(",").map((p) => {
    const [symbol, share] = p.split(":");
    return { key: ++made, symbol, percent: share ?? "" };
  });
const share = (v: number) => percent(v, Number.isInteger(v) ? 0 : 1);

function called(t: MixTest): string {
  const all = [...t.parts.map((p) => `${share(p.percent)} ${p.symbol}`), ...(t.cash > 0 ? [`${share(t.cash)} cash`] : [])];
  return all.length > 3 ? "This mix" : all.join(all.length === 3 ? ", " : " and ").replace(/, ([^,]*)$/, " and $1");
}

function Outcome({ test: t, mine }: { test: MixTest; mine: boolean }) {
  const series = useMemo((): Series[] => {
    const line = (key: "mix" | "alone" | "fund") => t.curve.map((p) => ({ date: p.date, value: p[key] }));
    return [
      { name: "S&P 500 fund", color: "--edge", points: line("fund") },
      { name: "Left alone", color: "--second", points: line("alone") },
      { name: "Your mix", color: "--main-line", points: line("mix") },
    ];
  }, [t]);
  const single = t.parts.length === 1 && t.cash === 0;
  const gap = (t.mix.value / t.alone.value - 1) * 100;
  const grown = [...t.parts].sort((a, b) => b.now - b.percent - (a.now - a.percent))[0];
  const bad = t.years.filter((y) => y.fund < 0);
  const better = bad.filter((y) => y.mix > y.fund).length;
  const rows: [string, (s: MixTest["mix"]) => string][] = [
    ["Worth now", (s) => dollars(s.value)],
    ["Return per year", (s) => percent(s.annual_return, 1, true)],
    ["Worst fall", (s) => percent(s.fall, 0)],
    ["From", (s) => day(s.high)],
    ["To its lowest on", (s) => day(s.low)],
    ["Back where it was", (s) => (s.back ? day(s.back) : "Not yet")],
  ];
  return (
    <>
      <section>
        <h2 className="verdict">
          {called(t)} would have turned $10,000 into {dollars(t.mix.value)}. An S&P 500 fund made it {dollars(t.fund.value)}.
        </h2>
        <p className="prose">
          At its worst, the mix was down {percent(Math.abs(t.mix.fall), 0)}, and the fund {percent(Math.abs(t.fund.fall), 0)}.
          {bad.length > 0 && ` The fund lost money in ${bad.length} of these years, and the mix did better in ${better === bad.length && better > 1 ? "all of them" : `${better} of them`}.`}{" "}
          This is from {day(t.curve[0].date)}, the first day with a price for {t.youngest}, to {day(t.curve.at(-1)!.date)}. The next years will be different.
          {mine && " You own these because you chose them, perhaps after they rose, which flatters the mix."}
        </p>
        {!single && (
          <p className="prose">
            Putting it back to these parts every January ended{" "}
            {Math.abs(gap) < 0.5 ? "about the same as leaving it alone" : `${percent(Math.abs(gap), 0)} ${gap > 0 ? "ahead of" : "behind"} leaving it alone`}.
            {grown.now - grown.percent >= 1 && ` Left alone, ${grown.symbol} would have grown from ${share(grown.percent)} of it to ${percent(grown.now, 0)}.`} Its
            worst fall was then {percent(Math.abs(t.alone.fall), 0)}.
          </p>
        )}
        <LineChart label="Growth of $10,000" series={series} format={dollars} height={300} />
      </section>
      <More>
        <section>
          <div className="scroll">
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Same money</th>
                  <th scope="col">Your mix</th>
                  <th scope="col">Left alone</th>
                  <th scope="col">S&P 500 fund</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(([label, show]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    <td>{show(t.mix)}</td>
                    <td>{show(t.alone)}</td>
                    <td>{show(t.fund)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="fine">
            With dividends put back in, before tax. Each purchase and sale cost {percent(t.fee_pct, 2)}.
            {t.cash > 0 && (t.interest == null ? " Cash earned nothing here, because the interest rates could not be loaded." : ` Cash earned what US Treasury bills paid, ${percent(t.interest, 1)} a year.`)}
            {!single && " Selling to put it back in line can cost tax outside a retirement account."}
          </p>
        </section>
        <section>
          <h2>Year by year</h2>
          <YearTable years={t.years} names={{ mix: "Your mix", alone: "Left alone", fund: "S&P 500 fund" }} />
        </section>
      </More>
    </>
  );
}

export function Mix() {
  const [params, setParams] = useSearchParams();
  const asked = params.get("parts");
  const asksFee = params.get("fee") ?? "0.05";
  const own = params.get("own") === "1";
  const [rows, setRows] = useState<Row[]>(() => read(asked ?? READY[0][1]));
  const [fee, setFee] = useState(asksFee);
  const [note, setNote] = useState<string | null>(null);
  const [state, setState] = useState<{ busy?: boolean; error?: string; test?: MixTest }>({});

  useEffect(() => {
    document.title = "Test a mix | MMI";
  }, []);

  // The address holds the test, so a link or the back button reproduces it.
  useEffect(() => {
    if (!asked) return;
    const abort = new AbortController();
    const parts = read(asked);
    setRows(parts);
    setFee(asksFee);
    setState({ busy: true });
    request<MixTest>("/backtest/mix", {
      method: "POST",
      body: JSON.stringify({ parts: parts.map((p) => ({ symbol: p.symbol, percent: Number(p.percent) })), fee_pct: Number(asksFee) }),
      signal: abort.signal,
    })
      .then((test) => setState({ test }))
      .catch((e: Error) => !abort.signal.aborted && setState({ error: e.message }));
    return () => abort.abort();
  }, [asked, asksFee]);

  const go = (parts: string, mine = false) => setParams({ parts, fee, ...(mine && { own: "1" }) });
  const change = (key: number, to: Partial<Row>) => setRows((old) => old.map((r) => (r.key === key ? { ...r, ...to } : r)));
  const total = rows.reduce((sum, r) => sum + (Number(r.percent) || 0), 0);
  const rest = Math.round((100 - total) * 100) / 100;

  async function useMine() {
    setNote(null);
    try {
      const { parts, smaller, other } = await request<Mine>("/backtest/mix/mine");
      if (!parts.length) return setNote("You have no stocks or funds in your portfolio yet.");
      const out = [smaller > 0 && `your ${smaller} smallest holdings`, other && "things without a daily price, such as a home"].filter(Boolean);
      if (out.length) setNote(`Left out: ${out.join(", and ")}.`);
      go(parts.map((p) => `${p.symbol}:${p.percent}`).join(","), true);
    } catch (e) {
      setNote((e as Error).message);
    }
  }

  return (
    <>
      <PracticeHead part="test" help="mix-test">See how a whole mix would have done over the past years, and how far it would have fallen.</PracticeHead>
      <TestKinds kind="mix" />
      <p className="actions">
        {READY.map(([name, parts]) => (
          <button
            key={name}
            type="button"
            onClick={() => {
              setNote(null);
              go(parts);
            }}
          >
            {name}
          </button>
        ))}
        <button type="button" onClick={useMine}>
          What I own
        </button>
      </p>
      <form
        className="blend"
        onSubmit={(e) => {
          e.preventDefault();
          setNote(null);
          go(rows.map((r) => `${r.symbol.trim().toUpperCase()}:${Number(r.percent)}`).join(","));
        }}
      >
        {rows.map((r, i) => (
          <div className="filters blend-row" key={r.key}>
            <PickTicker value={r.symbol} onChange={(symbol) => change(r.key, { symbol })} />
            <label>
              Part, %
              <input type="number" min="0.1" max="100" step="any" value={r.percent} onChange={(e) => change(r.key, { percent: e.target.value })} required />
            </label>
            {rows.length > 1 && (
              <button type="button" aria-label={`Remove ${r.symbol || `line ${i + 1}`}`} onClick={() => setRows(rows.filter((x) => x.key !== r.key))}>
                Remove
              </button>
            )}
          </div>
        ))}
        <p role="status">
          {rest < -0.005
            ? `That is ${number(-rest, rest % 1 ? 1 : 0)}% too much. The parts can add up to 100% at most.`
            : rest > 0.005
              ? `The other ${number(rest, rest % 1 ? 1 : 0)}% is cash.`
              : "That adds up to 100%."}
        </p>
        <div className="filters">
          <label>
            Fee per trade, %
            <input type="number" min="0" max="1" step="0.01" value={fee} onChange={(e) => setFee(e.target.value)} required />
          </label>
          {rows.length < MOST && (
            <button type="button" onClick={() => setRows([...rows, { key: ++made, symbol: "", percent: rest > 0 ? String(rest) : "" }])}>
              Add another
            </button>
          )}
          <button type="submit" className="primary" disabled={state.busy || rest < -0.005 || rows.some((r) => !r.symbol.trim())}>
            {state.busy ? "Testing" : "Test this mix"}
          </button>
        </div>
      </form>
      {note && <p className="notice">{note}</p>}
      {state.busy && <Loading>Testing. The first time takes a few seconds.</Loading>}
      {state.error && <Failed message={state.error} />}
      {state.test && <Outcome test={state.test} mine={own} />}
    </>
  );
}
