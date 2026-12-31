import { type CSSProperties, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Change, Failed, Loading } from "../components/Bits";
import { LineChart, type Series } from "../components/LineChart";
import { dollars } from "../components/Owned";
import { PracticeHead } from "../components/PracticeHead";
import { Segments } from "../components/Segments";
import { type ReplayBusiness, type Replayed, type ReplayRound, request, useApi } from "../lib/api";
import { day, number, percent } from "../lib/format";

type Part = "0" | "50" | "100";
const PARTS: Record<Part, string> = { "0": "Nothing", "50": "Half", "100": "Everything" };
const price = (v: number) => `$${number(v, 0)}`;
const IN: Record<number, string> = { 0: "none of your money", 50: "half of your money", 100: "all of your money" };
const START = Date.UTC(2003, 0, 6);
const WEEK = 7 * 864e5;
/** The chart needs dates. The real ones are not known here, so these only count the weeks. */
const madeUp = (week: number) => new Date(START + week * WEEK).toISOString().slice(0, 10);
const weekOf = (date: string) => Math.round((Date.parse(date) - START) / WEEK);

function Prices({ round: r }: { round: ReplayRound }) {
  const [series, when] = useMemo((): [Series[], ((date: string) => string) | undefined] => {
    const dates = r.reveal?.dates ?? r.prices.map((_, i) => madeUp(i - r.before));
    // Bought or sold right after the week whose price led to it.
    const markers = r.trades.map((t) => ({ date: dates[r.before + t.week - 1], side: t.side }));
    const points = r.prices.map((value, i) => ({ date: dates[i], value }));
    const name = (date: string) => {
      const week = weekOf(date);
      return week ? `Week ${number(week, 0)}` : "Start";
    };
    return [[{ name: r.reveal?.symbol ?? "The price", color: "--main-line", area: true, points, markers }], r.reveal ? undefined : name];
  }, [r]);
  return <LineChart label="$100 at the start" series={series} format={price} when={when} height={320} />;
}

/** A cell for each week, filled as far as the money was in the stock. */
function Tape({ round: r }: { round: ReplayRound }) {
  return (
    <div className="tape" aria-hidden="true">
      {Array.from({ length: r.weeks }, (_, i) => (
        <i
          key={i}
          className={r.reveal?.best.week === i + 1 ? "rose" : r.reveal?.worst.week === i + 1 ? "fell" : i < r.week ? "done" : undefined}
          style={{ "--part": `${r.parts[i] ?? 0}%` } as CSSProperties}
        />
      ))}
    </div>
  );
}

function Known({ round: r }: { round: ReplayRound }) {
  const { data, loading } = useApi<ReplayBusiness>(`/practice/replay/business?at=${r.id}-${r.week}`);
  const [last, setLast] = useState<ReplayBusiness>();
  useEffect(() => {
    if (data) setLast(data);
  }, [data]);
  const b = data ?? (last?.id === r.id ? last : undefined);
  const now = r.prices.at(-1)!;
  const ago = (weeks: number) => (now / r.prices[r.prices.length - 1 - weeks] - 1) * 100;
  const high = Math.max(...r.prices.slice(-53));
  const nothing = b && b.pe === null && b.growth === null && b.margin === null;
  return (
    <aside className="known">
      <h2>What you know</h2>
      <dl>
        <div>
          <dt>Kind of business</dt>
          <dd>{r.sector ?? "Not known"}</dd>
        </div>
        <div>
          <dt>Past 4 weeks</dt>
          <dd>
            <Change value={ago(4)} digits={0} />
          </dd>
        </div>
        <div>
          <dt>Past year</dt>
          <dd>
            <Change value={ago(52)} digits={0} />
          </dd>
        </div>
        <div>
          <dt>Below its highest of the past year</dt>
          <dd>{percent((1 - now / high) * 100, 0)}</dd>
        </div>
        {b && !nothing && (
          <>
            <div>
              <dt>Sales growth in its last annual report</dt>
              <dd>{percent(b.growth, 0)}</dd>
            </div>
            <div>
              <dt>Profit from each $100 of sales in that report</dt>
              <dd>{b.margin === null ? "Not known" : `${b.margin <= -0.5 ? "\u2212" : ""}$${number(Math.abs(b.margin), 0)}`}</dd>
            </div>
            <div>
              <dt>Price to earnings of its last four quarters</dt>
              <dd>{b.pe === null ? (b.loss ? "It made a loss" : "Not known") : number(b.pe, 0)}</dd>
            </div>
          </>
        )}
      </dl>
      {loading && !b && <Loading>Reading the reports it had out by then.</Loading>}
      {nothing && <p className="fine">Its reports from that time cannot be read, so the price is all there is.</p>}
    </aside>
  );
}

function Ending({ round: r, again, busy }: { round: ReplayRound; again: () => void; busy: boolean }) {
  const end = r.reveal!;
  const series = useMemo((): Series[] => {
    const line = (values: number[]) => values.map((value, i) => ({ date: end.dates[r.before + i], value }));
    return [
      { name: "S&P 500 fund", color: "--edge", dashed: true, points: line(end.fund) },
      { name: `Holding ${end.symbol}`, color: "--second", points: line(end.held) },
      { name: "You", color: "--main-line", points: line(r.worth) },
    ];
  }, [r, end]);
  const [you, held, fund] = [r.worth, end.held, end.fund].map((v) => v.at(-1)!);
  const close = Math.abs(you / held - 1) < 0.005;
  return (
    <>
      <section>
        <h2 className="verdict">
          It was {end.name}, from {day(end.start, "month")} to {day(end.end, "month")}. You{" "}
          {close ? "ended level with holding it" : you > held ? "did better than holding it" : "would have done better by holding it"}.
        </h2>
        <p className="prose">
          Your $10,000 became {dollars(you)}. In {end.symbol} all year, it would have been {dollars(held)}, and in an S&amp;P 500 fund {dollars(fund)}.
        </p>
        <p className="prose">
          The stock's best week was {percent(end.best.move, 0, true)}, and you had {IN[end.best.part]} in it. Its worst was {percent(end.worst.move, 0, true)}, with{" "}
          {IN[end.worst.part]} in it.
          {end.after !== null && ` In the year after, the stock ${end.after < 0 ? "fell" : "rose"} ${percent(Math.abs(end.after), 0)}.`}
        </p>
        <p className="actions after">
          <button type="button" className="primary" disabled={busy} onClick={again}>
            {busy ? "Finding a stock" : "Play another"}
          </button>
          <Link to={`/company/${end.symbol}`}>See {end.symbol} today</Link>
        </p>
        <LineChart label="What $10,000 became" series={series} format={dollars} height={280} />
      </section>
      <section>
        <h2>The stock</h2>
        <Prices round={r} />
        <Tape round={r} />
        <p className="fine">
          Arrows show when you bought and sold. Below, each cell is a week, filled as far as your money was in the stock. The best week and the worst are in colour. Dividends are put back into the price.
          {!r.interest && " Waiting money earned nothing here, because the interest rates could not be loaded."}
        </p>
      </section>
    </>
  );
}

function Score({ of: s }: { of: NonNullable<Replayed["score"]> }) {
  const times = (n: number) => (n === s.played ? "all of them" : n === 0 ? "none" : String(n));
  const [stock, fund] = [s.beat_held > 0, s.beat_fund > 0];
  const once = stock === fund ? `${stock ? "beat both" : "beat neither"} holding the stock ${stock ? "and" : "nor"} the S&P 500 fund` : stock ? "beat holding the stock, but not the S&P 500 fund" : "beat the S&P 500 fund, but not holding the stock";
  return (
    <section>
      <h2>Your score</h2>
      <p className="prose">
        {s.played === 1
          ? `You have played one round, and ${once}.`
          : `You have played ${s.played} rounds. You beat holding the stock in ${times(s.beat_held)}, and the S&P 500 fund in ${times(s.beat_fund)}.`}{s.played < 20 && " With so few rounds, that is mostly luck."}
      </p>
      <div className="scroll" tabIndex={0} role="region" aria-label="Your rounds">
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">Round</th>
              <th scope="col">You</th>
              <th scope="col">Holding it</th>
              <th scope="col">S&amp;P 500 fund</th>
            </tr>
          </thead>
          <tbody>
            {s.last.map((r) => (
              <tr key={`${r.symbol} ${r.start}`}>
                <th scope="row">
                  <strong>{r.symbol}</strong> {day(r.start, "month")}
                </th>
                <td>
                  <Change value={r.yours} digits={1} />
                </td>
                <td>
                  <Change value={r.held} digits={1} />
                </td>
                <td>
                  <Change value={r.fund} digits={1} />
                </td>
              </tr>
            ))}
            {s.played > 1 && (
              <tr>
                <th scope="row">Average of all {s.played}</th>
                <td>
                  <Change value={s.yours} digits={1} />
                </td>
                <td>
                  <Change value={s.held} digits={1} />
                </td>
                <td>
                  <Change value={s.fund} digits={1} />
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function Replay() {
  const first = useApi<Replayed>("/practice/replay");
  const [later, setLater] = useState<Replayed>();
  const [part, setPart] = useState<Part>("0");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const data = later ?? first.data;
  const r = data?.round ?? null;

  useEffect(() => {
    document.title = "Replay the past | MMI";
  }, []);
  useEffect(() => {
    if (r) setPart(String(r.parts.at(-1) ?? 0) as Part);
  }, [r?.id]);

  async function send(path: string, body?: object) {
    setBusy(true);
    setProblem(null);
    setAsking(false);
    try {
      setLater(await request<Replayed>(path, { method: "POST", ...(body && { body: JSON.stringify(body) }) }));
    } catch (e) {
      setProblem((e as Error).message);
    }
    setBusy(false);
  }
  const begin = () => send("/practice/replay");
  const go = (weeks: number) => r && send("/practice/replay/weeks", { round: r.id, week: r.week, part: Number(part), weeks });
  const worth = r?.worth.at(-1) ?? 10_000;
  const left = r ? r.weeks - r.week : 0;

  return (
    <>
      <PracticeHead part="replay">A real stock from a real year, with its name and dates hidden. Play one year, week by week, then see what it was.</PracticeHead>
      {first.error && !data && <Failed message={first.error} retry={first.reload} />}
      {first.loading && <Loading>Looking for your round.</Loading>}
      {problem && <Failed message={problem} />}
      {data && !r && (
        <section className="invite">
          <h2 className="verdict">Would you have held on, or sold?</h2>
          <p className="prose">
            You get $10,000 of pretend money and two years of a stock's prices. Each week, choose how much of your money is in it. After 52 weeks, you see which
            company it was, and whether you did better than someone who just held it.
          </p>
          <button type="button" className="primary" disabled={busy} onClick={begin}>
            {busy ? "Finding a stock" : "Start a round"}
          </button>
        </section>
      )}
      {r && !r.reveal && (
        <div className="desk">
          <div>
            <p className="replay-now" aria-live="polite">
              <strong>{r.week === 0 ? "Before week 1" : `Week ${r.week} of ${r.weeks}`}</strong>
              <span>
                You have {dollars(worth)} <Change value={(worth / 10_000 - 1) * 100} digits={1} />
              </span>
              {r.week > 0 && (
                <span>
                  The stock this week <Change value={(r.prices.at(-1)! / r.prices.at(-2)! - 1) * 100} digits={1} />
                </span>
              )}
            </p>
            <Prices round={r} />
            <Tape round={r} />
            <div className="replay-choice">
              <div>
                <h2 id="replay-part">How much of your money should be in it?</h2>
                <Segments label="How much of your money should be in the stock" options={PARTS} value={part} onChange={setPart} />
              </div>
              <p className="actions">
                <button type="button" className="primary" disabled={busy} onClick={() => go(1)}>
                  Next week
                </button>
                {left > 4 && (
                  <button type="button" disabled={busy} onClick={() => go(4)}>
                    4 weeks on
                  </button>
                )}
                {left > 1 && (
                  <button type="button" disabled={busy} onClick={() => go(left)}>
                    To the end
                  </button>
                )}
              </p>
            </div>
            <p className="fine">
              You trade at the first price of the next week. Money outside the stock earns interest.{" "}
              {asking ? (
                <>
                  This round will not count.{" "}
                  <button type="button" className="link" disabled={busy} onClick={begin}>
                    Drop it and start another
                  </button>{" "}
                  or{" "}
                  <button type="button" className="link" onClick={() => setAsking(false)}>
                    keep playing
                  </button>
                </>
              ) : (
                <button type="button" className="link" disabled={busy} onClick={() => setAsking(true)}>
                  Try a different stock
                </button>
              )}
            </p>
          </div>
          <Known round={r} />
        </div>
      )}
      {r?.reveal && <Ending round={r} again={begin} busy={busy} />}
      {data?.score && <Score of={data.score} />}
    </>
  );
}
