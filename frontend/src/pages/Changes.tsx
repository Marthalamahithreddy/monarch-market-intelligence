import { useEffect } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Failed, Loading } from "../components/Bits";
import { Search } from "../components/Search";
import {
  type Changes as Data,
  type ChangedSection,
  type NumberChange,
  type Passage,
  type Report,
  useApi,
} from "../lib/api";
import { day, LINES, lineValue, number, percent } from "../lib/format";
import { useWatchlist } from "../lib/watch";

const FORM = { "10-K": "annual report", "10-Q": "quarterly report" };

function Pieces({ pieces }: { pieces: [string, boolean][] }) {
  return pieces.map(([text, changed], i) =>
    text === "\n" ? <br key={i} /> : changed ? <mark key={i}>{text} </mark> : <span key={i}>{text} </span>,
  );
}

function Passages({ title, passages, total, gone }: { title: string; passages: Passage[]; total: number; gone?: boolean }) {
  if (!passages.length) return null;
  return (
    <details className={gone ? "gone" : undefined} open={!gone}>
      <summary>
        {title} ({total})
      </summary>
      <ol className="passages">
        {passages.map((p, i) => (
          <li key={i}>
            {p.heading && (
              <h4>
                {p.new_heading && <span className="tag">{gone ? "Topic removed" : "New topic"}</span>} {p.heading}
              </h4>
            )}
            <p>
              <Pieces pieces={p.pieces} />
            </p>
          </li>
        ))}
      </ol>
      {total > passages.length && <p className="fine">The {passages.length} longest of {total} are shown.</p>}
    </details>
  );
}

function Section({ section, report }: { section: ChangedSection; report: Report }) {
  const annual = report.now.form === "10-K";
  const nothing = !section.added_total && !section.removed_total && !section.reworded_total;
  return (
    <section className="changed">
      <h3>{section.name}</h3>
      {section.status === "missing" && <p className="fine">This report has no such section that could be read.</p>}
      {section.status === "unreliable" && (
        <p className="fine">The two versions could not be compared reliably. Open both reports to read this section.</p>
      )}
      {section.status === "short" && (
        <p className="prose">
          The section is short. In full: <q>{section.text}</q>
        </p>
      )}
      {section.status === "compared" && (
        <>
          <p>
            {nothing
              ? "No new wording."
              : section.unchanged_pct != null
                ? `${number(section.unchanged_pct, 0)}% of the text is in sentences that did not change.${
                    section.unchanged_pct < 50 ? " Much of the section was rewritten, so many changes may only be style." : ""
                  }`
                : "Compared with the previous quarter and the latest annual report."}
          </p>
          <Passages title={annual ? "New this year" : "New this quarter"} passages={section.added} total={section.added_total} />
          <Passages title="No longer there" passages={section.removed} total={section.removed_total} gone />
          {section.reworded.length > 0 && (
            <details>
              <summary>Reworded ({section.reworded_total})</summary>
              <ol className="passages">
                {section.reworded.map((r, i) => (
                  <li key={i}>
                    <p className="fine">Before: {r.before}</p>
                    <p>
                      Now: <Pieces pieces={r.pieces} />
                    </p>
                  </li>
                ))}
              </ol>
              {section.reworded_total > section.reworded.length && (
                <p className="fine">The {section.reworded.length} with the most new words are shown.</p>
              )}
            </details>
          )}
        </>
      )}
    </section>
  );
}

function sentence(l: NumberChange): string {
  const [was, now] = [lineValue(l.line, l.before), lineValue(l.line, l.now)];
  const size =
    l.change == null
      ? ""
      : l.unit === "points"
        ? ` (${percent(l.change, 1, true).replace("%", "")} points)`
        : ` (${percent(l.change, 1, true)})`;
  return `${was} to ${now}${size}`;
}

function Numbers({ numbers }: { numbers: NonNullable<Data["numbers"]> }) {
  return (
    <section>
      <h2>The numbers</h2>
      <p className="fine">
        Year to {day(numbers.period_end)}, against the year to {day(numbers.before_end)}. Large changes are in bold.
      </p>
      <div className="scroll" tabIndex={0} role="region" aria-label="Changes in the numbers">
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">Line</th>
              <th scope="col">Change</th>
            </tr>
          </thead>
          <tbody>
            {numbers.lines.map((l) => {
              const text = l.notable ? <strong>{sentence(l)}</strong> : sentence(l);
              return (
                <tr key={l.line}>
                  <th scope="row">{LINES[l.line].label}</th>
                  <td>
                    {l.url ? (
                      <a href={l.url} target="_blank" rel="noreferrer">
                        {text}
                      </a>
                    ) : (
                      text
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Pick() {
  const navigate = useNavigate();
  const { data } = useWatchlist();
  return (
    <>
      <header className="page-head">
        <h1>What changed</h1>
        <p>Companies repeat most of each report word for word. See only the parts that are new.</p>
      </header>
      <div className="picker">
        <Search label="Choose a company" placeholder="Company or ticker" onPick={(s) => navigate(`/changes/${s}`)} />
      </div>
      {data && data.stocks.length > 0 && (
        <section>
          <h2>From your watchlist</h2>
          <ul className="plain">
            {data.stocks.map((s) => (
              <li key={s.symbol}>
                <Link to={`/changes/${s.symbol}`}>
                  <strong>{s.symbol}</strong> {s.name}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

function Compared({ symbol }: { symbol: string }) {
  const { data, error, reload } = useApi<Data>(`/company/${encodeURIComponent(symbol)}/changes`);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Reading and comparing the latest reports. The first time can take up to a minute.</Loading>;
  return (
    <>
      <header className="page-head">
        <h1>What changed at {symbol}</h1>
        <p className="actions">
          <Link to={`/company/${symbol}`}>Company page</Link>
          <Link to="/changes">Choose another company</Link>
        </p>
      </header>
      {data.numbers && <Numbers numbers={data.numbers} />}
      {data.reports.map((r) => (
        <section key={r.now.url}>
          <h2>In the latest {FORM[r.now.form]}</h2>
          <p className="fine">
            <a href={r.now.url} target="_blank" rel="noreferrer">
              Filed {day(r.now.filed)}
            </a>
            {r.before && (
              <>
                , compared with the one{" "}
                <a href={r.before.url} target="_blank" rel="noreferrer">
                  filed {day(r.before.filed)}
                </a>
              </>
            )}
            . New wording is highlighted.
          </p>
          {r.sections.map((s) => (
            <Section key={s.name} section={s} report={r} />
          ))}
        </section>
      ))}
      <p className="fine">
        This is an automatic comparison of the text, and it can miss or misjudge a change. New wording is not always new
        risk: companies also rewrite for clarity. Read the report before you rely on it.
      </p>
    </>
  );
}

export function Changes() {
  const symbol = useParams().symbol?.toUpperCase();
  useEffect(() => {
    document.title = `${symbol ? `What changed at ${symbol}` : "What changed"} | MMI`;
  }, [symbol]);
  return symbol ? <Compared key={symbol} symbol={symbol} /> : <Pick />;
}
