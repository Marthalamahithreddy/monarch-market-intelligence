import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { PractisedRule, Progress } from "../lib/api";
import { day } from "../lib/format";
import { Help } from "./Help";
import { LineChart, type Series } from "./LineChart";
import { Segments } from "./Segments";

const hundred = (v: number) => `$${v.toFixed(2)}`;
/** What $100 is after a gain or loss in percent */
const became = (gain: number) => `$${Math.round(100 + gain)}`;
const LINES = [
  { key: "fund", name: "S&P 500 fund", color: "--second" },
  { key: "own", name: "Your trades", color: "--edge" },
  { key: "rule", name: "The rule", color: "--main-line" },
] as const;

/** How a rule does next to its own past. Nothing is judged in the first months. */
export function HowItGoes({ of }: { of: Progress }) {
  if (!of.days || of.now == null) return null;
  if (of.early) {
    return (
      <p className="fine">
        Too early to judge, because luck still matters more than the rule. Look again after {day(of.judge_from)}.
      </p>
    );
  }
  if (!of.past) return <p className="fine">Its past test is too short to compare with, or could not be read right now.</p>;
  const { low, high, place } = of.past;
  const says = {
    alike: "Going as its past test would suggest",
    better: "Going better than in most of its past test",
    worse: "Going worse than in most of its past test",
  }[place];
  return (
    <p className="prose">
      <strong>
        {says}: each $100 has become {became(of.now)}.
      </strong>{" "}
      In the test, 8 in 10 stretches this long ended between {became(low)} and {became(high)}.
    </p>
  );
}

/** One chart: the user's own choices, a rule, and an S&P 500 fund. */
export function SideBySide({ rules, progress }: { rules: { rule: PractisedRule; title: string }[]; progress: Progress[] }) {
  const [picked, setPicked] = useState<string>();
  const known = rules.filter(({ rule }) => progress.some((p) => p.id === rule.id));
  const key = known.some(({ rule }) => String(rule.id) === picked) ? picked! : String(known[0]?.rule.id);
  const found = progress.find((p) => String(p.id) === key);
  // The chart is drawn again only when a value in it has changed.
  const points = JSON.stringify(found?.curve ?? []);
  const series = useMemo<Series[]>(() => {
    const curve = JSON.parse(points) as Progress["curve"];
    return LINES.filter((l) => curve[0]?.[l.key] != null).map((l) => ({
      name: l.name,
      color: l.color,
      points: curve.map((p) => ({ date: p.date, value: p[l.key]! })),
    }));
  }, [points]);
  if (!found) return null;
  return (
    <section>
      <h2>
        Side by side <Help id="side-by-side" />
      </h2>
      {known.length > 1 && (
        <div className="against">
          <Segments
            label="Rule to compare"
            options={Object.fromEntries(known.map(({ rule }, i) => [String(rule.id), `${i + 1}. ${rule.symbol}`]))}
            names={Object.fromEntries(known.map(({ rule, title }) => [String(rule.id), title]))}
            value={key}
            onChange={setPicked}
          />
        </div>
      )}
      {found.curve.length > 1 ? (
        <>
          <LineChart label="What each $100 became" series={series} format={hundred} height={280} />
          <p className="fine">
            Counted from the close on {day(found.since!)}
            {found.own && ", the first day that both you and the rule were practising"}. Money that arrives later does not
            count as a gain.
            {found.early && " So far this is mostly luck."}
          </p>
        </>
      ) : (
        <p>The chart starts after the next trading day.</p>
      )}
      {!found.own && (
        <p className="fine">
          <Link to="/practice">Make a practice trade of your own</Link> to see yourself here too.
        </p>
      )}
    </section>
  );
}
