import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { request, useApi } from "../lib/api";
import { day } from "../lib/format";
import { Setting, Switch } from "../settings/Setting";
import { Failed } from "./Bits";
import { Help } from "./Help";
import { Segments } from "./Segments";

export type Matters = { debt: number | null; figures: number | null; claims: boolean; own: boolean };
type Rules = Matters & { tell: boolean };
type Saved = Rules & { symbols: string[]; channels: string[] };
type Tried = { symbol: string; reports: { form: "10-K" | "10-Q"; filed: string; text: string | null }[] };

type Size = "0" | "10" | "25" | "50";
const SIZES: Record<Size, string> = { "0": "Off", "10": "10%", "25": "25%", "50": "50%" };
const NAMES: Record<Size, string> = { "0": "Off", "10": "By 10% or more", "25": "By 25% or more", "50": "By 50% or more" };
const size = (v: number | null) => String(v ?? 0) as Size;

/** What the rules would have said about the newest reports, one company after the other, to go easy on the computer. */
function TryIt({ symbols, rules }: { symbols: string[]; rules: string }) {
  const [found, setFound] = useState<Tried[]>([]);
  const [reading, setReading] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const round = useRef(0);
  // Another rule or leaving the page ends the reading, and what the old rules said goes.
  useEffect(() => {
    setFound([]);
    setReading(null);
    setDone(false);
    return () => {
      round.current++;
    };
  }, [rules]);
  async function start() {
    const mine = ++round.current;
    setFound([]);
    setDone(false);
    for (const symbol of symbols) {
      setReading(symbol);
      const one = await request<Tried>(`/alerts/reports/try/${encodeURIComponent(symbol)}`).catch(() => null); // a fund has no reports
      if (round.current !== mine) return;
      if (one) setFound((old) => [...old, one]);
    }
    setReading(null);
    setDone(true);
  }
  const told = found.flatMap((f) => f.reports.filter((r) => r.text).map((r) => ({ ...r, symbol: f.symbol })));
  const read = found.reduce((n, f) => n + f.reports.length, 0);
  return (
    <>
      <p className="actions">
        <button type="button" onClick={start} disabled={reading != null}>
          {reading ? `Reading ${reading}` : "Try it on their latest reports"}
        </button>
        <span className="fine" role="status">
          {done && (read ? `${told.length} of ${read} ${read === 1 ? "report" : "reports"} would have brought a message.` : "None of them has two reports to compare.")}
        </span>
      </p>
      {told.length > 0 && (
        <ul className="plain notices">
          {told.map((r) => (
            <li key={r.symbol + r.form}>
              <strong>{r.symbol}</strong>{" "}
              <span className="fine">
                {r.form === "10-K" ? "Annual" : "Quarterly"} report of {day(r.filed)}
              </span>
              <br />
              {r.text} <Link to={`/changes/${r.symbol}`}>See what moved</Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** "Debt from 25%, figures from 25%, claims that are gone" */
export function inWords(r: Matters): string {
  const said = [r.debt && `debt from ${r.debt}%`, r.figures && `figures from ${r.figures}%`, r.claims && "claims that are gone", r.own && "own figures that count something else"];
  const text = said.filter(Boolean).join(", ");
  return text ? `${text[0].toUpperCase()}${text.slice(1)}.` : "Nothing is chosen, so no report will bring a message.";
}

/** The user's own rules for what is worth a message when a company they follow or own files a report. */
export function ReportAlerts() {
  const { data, error, reload } = useApi<Saved>("/alerts/reports");
  const [mine, setMine] = useState<Rules | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  // Whoever presses the bell wants the notifications below, so what was chosen before takes one line.
  const [open, setOpen] = useState(false);
  const rules = mine ?? data;
  async function save(next: Partial<Rules>) {
    if (!rules) return;
    const { tell, debt, figures, claims, own } = { ...rules, ...next };
    const all = { tell, debt, figures, claims, own };
    setMine(all);
    try {
      await request("/alerts/reports", { method: "PUT", body: JSON.stringify(all) });
      setProblem(null);
    } catch (e) {
      setMine(null);
      setProblem((e as Error).message);
      reload();
    }
  }
  const nothing = rules && !rules.debt && !rules.figures && !rules.claims && !rules.own;
  return (
    <section>
      <h2 data-part="New reports">
        New reports <Help id="report-alerts" />
      </h2>
      {error && <Failed message={error} retry={reload} />}
      {problem && <Failed message={`That was not saved. ${problem}`} />}
      {data && rules && (
        <>
          <Switch
            title="Tell me what moved in a new report"
            hint={`When a company you follow or own files one, MMI compares it with the one before. You get a message here${data.channels.length ? ` and by ${data.channels.join(" and ")}` : ""} if it finds something you choose below.`}
            on={rules.tell}
            onChange={(tell) => {
              setOpen(tell);
              save({ tell });
            }}
          />
          {rules.tell && (
            <p className="actions">
              <span>{inWords(rules)}</span>
              <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>
                {open ? "Hide the choices" : "Change what counts"}
              </button>
            </p>
          )}
          {rules.tell && open && (
            <>
              <Setting title="The debt due in one year changed by" hint="If the change is also a tenth or more of the next five years' debt. Only annual reports give this.">
                <Segments label="The debt due in one year changed by" options={SIZES} names={NAMES} value={size(rules.debt)} onChange={(v) => save({ debt: Number(v) || null })} />
              </Setting>
              <Setting title="A figure in its text changed by" hint="Such as how much it can still borrow. A due date that moved counts too.">
                <Segments label="A figure in its text changed by" options={SIZES} names={NAMES} value={size(rules.figures)} onChange={(v) => save({ figures: Number(v) || null })} />
              </Setting>
              <Switch title="A claim is gone" hint="It called itself the leader, for example, and no longer does. Only in annual reports." on={rules.claims} onChange={(claims) => save({ claims })} />
              <Switch title="One of its own figures counts something else" hint="Such as adjusted EBITDA, when it now leaves out one more cost." on={rules.own} onChange={(own) => save({ own })} />
              {nothing ? null : data.symbols.length ? (
                <TryIt symbols={data.symbols} rules={JSON.stringify(rules)} />
              ) : (
                <p className="notice">
                  You do not follow or own a company yet. <Link to="/watchlist">Add one to your watchlist</Link>, and its next report counts.
                </p>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
