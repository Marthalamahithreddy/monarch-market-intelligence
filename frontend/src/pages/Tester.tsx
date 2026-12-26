import { type ReactNode, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Change, Failed, Loading } from "../components/Bits";
import { LineChart, type Series } from "../components/LineChart";
import { ManyStocks } from "../components/ManyStocks";
import { More } from "../components/More";
import { SavingResults } from "../components/SavingResults";
import { badYears, YearTable } from "../components/YearTable";
import { type Backtest, request, type SavingTest, type Strategy, useApi } from "../lib/api";
import { day, money, number, percent } from "../lib/format";
import { PickTicker } from "../components/PickTicker";
import { PractiseRule } from "../components/PractiseRule";
import { PracticeHead, TestKinds } from "../components/PracticeHead";

const FIRST = "SPY";
const dollars = (v: number) => `$${number(v, 0)}`;

function heat(value: number | null): string {
  if (value == null) return "flat";
  const step = Math.min(3, Math.floor(Math.abs(value) / 0.3));
  return step === 0 ? "flat" : `${value > 0 ? "up" : "down"}${step}`;
}

function verdict(symbol: string, label: string, t: Backtest): string {
  if (!t.trades.length) return `${label} never bought ${symbol} in the years it was tested on.`;
  const end = t.curve.at(-1)!;
  return `${label} would have turned $10,000 into ${dollars(end.strategy)}. Just holding ${symbol} made it ${dollars(end.hold)}.`;
}

function drops(symbol: string, { result, hold }: Backtest): string {
  const [rule, held] = [result, hold].map((s) => percent(Math.abs(s.max_drawdown), 0));
  return `On the way it once fell ${rule} from its highest point, and ${symbol} itself fell ${held}.`;
}

function Results({ symbol, info, test, onward }: { symbol: string; info: Strategy; test: Backtest; onward: ReactNode }) {
  const [equity, trades] = useMemo((): [Series[], Series[]] => {
    const line = (key: "strategy" | "hold" | "price") => test.curve.map((p) => ({ date: p.date, value: p[key] }));
    return [
      [
        { name: "Buy and hold", color: "--second", points: line("hold") },
        { name: info.label, color: "--main-line", points: line("strategy") },
      ],
      [
        {
          name: symbol,
          color: "--edge",
          points: line("price"),
          markers: test.trades
            .flatMap((t) => [
              { date: t.entry_date, side: "buy" as const },
              { date: t.exit_date, side: "sell" as const },
            ])
            .sort((a, b) => a.date.localeCompare(b.date)),
        },
      ],
    ];
  }, [test, info, symbol]);
  const rows: [string, (s: Backtest["result"]) => string][] = [
    ["Total return", (s) => percent(s.total_return, 1, true)],
    ["Return per year", (s) => percent(s.annual_return, 1, true)],
    ["Worst drop", (s) => percent(s.max_drawdown)],
    ["Return above cash for the risk (Sharpe)", (s) => number(s.sharpe)],
  ];
  return (
    <>
      <section>
        <h2 className="verdict">{verdict(symbol, info.label, test)}</h2>
        <p className="prose">
          {test.trades.length > 0 && `${drops(symbol, test)} `}
          This is from {day(test.curve[1].date)} to {day(test.curve.at(-1)!.date)}. The next years will be different.
        </p>
        {onward}
        <LineChart label="Growth of $10,000" series={equity} format={dollars} height={300} />
      </section>
      <More>
        <section>
          <p className="prose">
            The test used only settings picked from earlier years. {test.trades.length} trades
            {test.win_rate != null && `, ${percent(test.win_rate, 0)} made money`}. Each buy and sell cost{" "}
            {percent(test.fee_pct, 2)}.{" "}
            {test.interest == null
              ? "Money outside the market earned nothing here, because the interest rates could not be loaded."
              : `Money outside the market earned what US Treasury bills paid, ${percent(test.interest, 1)} a year.`}
          </p>
          <div className="scroll">
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Unseen years</th>
                  <th scope="col">{info.label}</th>
                  <th scope="col">Buy and hold</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(([label, show]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    <td>{show(test.result)}</td>
                    <td>{show(test.hold)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section>
          <h2>Year by year</h2>
          <p className="prose">{badYears(test.years, "the rule", `Holding ${symbol}`)}</p>
          <YearTable years={test.years} names={{ rule: info.label, other: "Buy and hold" }} />
        </section>
        <section>
          <h2>Every trade</h2>
          <LineChart label="Price, adjusted for dividends. Up arrows are buys, down arrows are sells" series={trades} format={money} height={280} />
          <details>
            <summary>List all {test.trades.length} trades</summary>
            <div className="scroll">
              <table className="ledger narrow">
                <thead>
                  <tr>
                    <th scope="col">Bought</th>
                    <th scope="col">Sold</th>
                    <th scope="col">Buy price</th>
                    <th scope="col">Sell price</th>
                    <th scope="col">Result after fees</th>
                  </tr>
                </thead>
                <tbody>
                  {test.trades.map((t) => (
                    <tr key={t.entry_date + t.exit_date}>
                      <th scope="row">{day(t.entry_date)}</th>
                      <td>{day(t.exit_date)}</td>
                      <td>{money(t.entry)}</td>
                      <td>{money(t.exit)}</td>
                      <td>
                        <Change value={t.return_pct} digits={1} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>
        <section>
          <h2>Which settings it used, and when</h2>
          <p className="prose">
            Every six months the test looks back three years, picks the best of {test.tested} combinations, then trades the
            next six months with it. Settings that keep changing are a sign the strategy has no stable edge.
          </p>
          <div className="scroll">
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Traded from</th>
                  <th scope="col">To</th>
                  <th scope="col">{info.setting_label}</th>
                  <th scope="col">Stop loss</th>
                  <th scope="col">Profit target</th>
                  <th scope="col">Result</th>
                </tr>
              </thead>
              <tbody>
                {test.windows.map((w) => (
                  <tr key={w.start}>
                    <th scope="row">{day(w.start)}</th>
                    <td>{day(w.end)}</td>
                    <td>{w.setting}</td>
                    <td>{w.stop} ATR</td>
                    <td>{w.target ? `${w.target} ATR` : "None"}</td>
                    <td>
                      <Change value={w.return_pct} digits={1} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="fine">One ATR is the stock's typical daily move when the trade began.</p>
        </section>
        <section>
          <h2>All settings, with hindsight</h2>
          <p className="prose">
            Sharpe ratio over the whole history. This is not a result you could have earned, because nobody knew the best cell
            in advance. Look for a broad patch of similar cells: one good cell among bad ones is usually luck.
          </p>
          <div className="scroll">
            <table className="heat">
              <thead>
                <tr>
                  <th scope="col">{info.setting_label}</th>
                  {test.heatmap.stops.map((s) => (
                    <th key={s} scope="col">
                      Stop at {s} ATR
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {test.heatmap.settings.map((s, i) => (
                  <tr key={s}>
                    <th scope="row">{s}</th>
                    {test.heatmap.sharpe[i].map((v, j) => (
                      <td key={test.heatmap.stops[j]} className={`tile ${heat(v)}`}>
                        {number(v)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="fine">Each cell is the middle result of the three profit targets.</p>
        </section>
      </More>
    </>
  );
}

export function Tester() {
  const { data: strategies, error: listError, reload } = useApi<Record<string, Strategy>>("/strategies");
  const [params, setParams] = useSearchParams();
  const [symbol, setSymbol] = useState(params.get("symbol") ?? FIRST);
  const [name, setName] = useState(params.get("strategy") ?? "monthly");
  const [fee, setFee] = useState(params.get("fee") ?? "0.05");
  const [amount, setAmount] = useState(params.get("amount") ?? "100");
  const [fall, setFall] = useState(params.get("fall") ?? "10");
  const [state, setState] = useState<{ busy?: boolean; error?: string; symbol?: string; test?: Backtest | SavingTest }>({});

  useEffect(() => {
    document.title = "Test an idea | MMI";
  }, []);

  // The address holds the test, so a link or the back button reproduces it.
  const own = new URLSearchParams(params);
  own.delete("many"); // the same rule on other stocks, which does not change this test
  const ready = own.get("strategy") ? own.toString() : null;
  useEffect(() => {
    if (!ready) return;
    const p = new URLSearchParams(ready);
    const body = {
      symbol: p.get("symbol") ?? FIRST,
      strategy: p.get("strategy"),
      fee_pct: Number(p.get("fee") ?? 0.05),
      amount: Number(p.get("amount") ?? 100),
      fall: Number(p.get("fall") ?? 10),
    };
    const abort = new AbortController();
    setSymbol(body.symbol);
    setName(body.strategy!);
    setFee(String(body.fee_pct));
    setAmount(String(body.amount));
    setFall(String(body.fall));
    setState({ busy: true });
    request<Backtest | SavingTest>("/backtest", { method: "POST", body: JSON.stringify(body), signal: abort.signal })
      .then((test) => setState({ test, symbol: body.symbol }))
      .catch((e: Error) => e.name !== "AbortError" && setState({ error: e.message }));
    return () => abort.abort();
  }, [ready]);

  if (listError) return <Failed message={listError} retry={reload} />;
  const shown = state.test && strategies?.[state.test.strategy];
  const chosen = strategies?.[name];
  const options = (saves: boolean) =>
    Object.entries(strategies ?? {})
      .filter(([, s]) => !!s.saves === saves)
      .map(([key, s]) => (
        <option key={key} value={key}>
          {s.label}
        </option>
      ));
  const onward = state.test && <PractiseRule key={ready} symbol={state.symbol!} test={state.test} />;
  return (
    <>
      <PracticeHead part="test">
        See how a simple rule would have done over the past years, before you put real money behind it.
      </PracticeHead>
      <TestKinds kind="rule" />
      <form
        className="filters"
        onSubmit={(e) => {
          e.preventDefault();
          setParams({
            symbol: symbol.trim().toUpperCase(),
            strategy: name,
            fee,
            ...(chosen?.saves && { amount }),
            ...(name === "fall" && { fall }),
          });
        }}
      >
        <PickTicker value={symbol} onChange={setSymbol} />
        <label>
          Rule
          <select value={name} onChange={(e) => setName(e.target.value)}>
            <optgroup label="Save every month">{options(true)}</optgroup>
            <optgroup label="Trade in and out">{options(false)}</optgroup>
          </select>
        </label>
        {chosen?.saves && (
          <label>
            Every month, $
            <input type="number" min="1" max="1000000" step="any" value={amount} onChange={(e) => setAmount(e.target.value)} required />
          </label>
        )}
        {name === "fall" && (
          <label>
            Wait for a fall of, %
            <input type="number" min="1" max="90" step="any" value={fall} onChange={(e) => setFall(e.target.value)} required />
          </label>
        )}
        <label>
          Fee per trade, %
          <input type="number" min="0" max="1" step="0.01" value={fee} onChange={(e) => setFee(e.target.value)} required />
        </label>
        <button type="submit" className="primary" disabled={state.busy}>
          {state.busy ? "Testing" : "Run test"}
        </button>
      </form>
      {chosen && <p className="prose rule">{chosen.rule}</p>}
      {state.busy && <Loading>Testing. The first run after starting the app takes about 10 seconds.</Loading>}
      {state.error && <Failed message={state.error} />}
      {shown &&
        ("paid" in state.test! ? (
          <SavingResults symbol={state.symbol!} test={state.test} onward={onward} />
        ) : (
          <Results symbol={state.symbol!} info={shown} test={state.test!} onward={onward} />
        ))}
      {shown && state.test!.strategy !== "monthly" && (
        <ManyStocks
          key={state.test!.strategy}
          info={shown}
          asked={{
            strategy: state.test!.strategy,
            fee_pct: state.test!.fee_pct,
            amount: ("paid" in state.test! && state.test.amount) || 100,
            fall: ("paid" in state.test! && state.test.fall) || 10,
          }}
        />
      )}
    </>
  );
}
