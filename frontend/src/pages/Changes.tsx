import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Failed, Loading } from "../components/Bits";
import { SectionBar } from "../components/SectionBar";
import { Search } from "../components/Search";
import {
  type Changes as Data,
  type ChangedSection,
  type NumberChange,
  type Numbers as NumbersData,
  type Passage,
  type Report,
  useApi,
} from "../lib/api";
import { day, LINES, lineValue, number, percent } from "../lib/format";
import { useWatchlist } from "../lib/watch";
import { Help } from "../components/Help";

/** Passages shown before the reader asks for more. The server puts those most likely to matter first. */
const FIRST = 3;
const FORM = { "10-K": "annual report", "10-Q": "quarterly report" };

function Pieces({ pieces }: { pieces: [string, boolean][] }) {
  return pieces.map(([text, changed], i) =>
    text === "\n" ? <br key={i} /> : changed ? <mark key={i}>{text} </mark> : <span key={i}>{text} </span>,
  );
}

function Passages({ title, passages, total, gone }: { title: string; passages: Passage[]; total: number; gone?: boolean }) {
  const [all, setAll] = useState(false);
  if (!passages.length) return null;
  const shown = all ? passages : passages.slice(0, FIRST);
  return (
    <details className={gone ? "gone" : undefined} open={!gone}>
      <summary>
        {title} ({total})
      </summary>
      <ol className="passages">
        {shown.map((p, i) => (
          <li key={i}>
            {p.topics.length > 0 && <p className="topics">{p.topics.join(", ")}</p>}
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
      {!all && passages.length > FIRST && (
        <button type="button" onClick={() => setAll(true)}>
          Show {passages.length - FIRST} more
        </button>
      )}
      {all && total > passages.length && (
        <p className="fine">
          {passages.length} of {total} are shown, those most likely to matter first.
        </p>
      )}
    </details>
  );
}

function Section({ section, report }: { section: ChangedSection; report: Report }) {
  const annual = report.now.form === "10-K";
  const nothing = !section.added_total && !section.removed_total && !section.reworded_total;
  return (
    <section className="changed">
      <h3 data-part={section.name}>{section.name}</h3>
      {section.name === "Management's discussion" && <p className="fine">How the company explains its own results.</p>}
      {section.from_note && (
        <p className="fine">Read from the notes to the accounts, because the section itself only points there.</p>
      )}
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

function size(l: NumberChange): string {
  if (l.change == null) return "\u2013";
  const text = percent(l.change, 1, true);
  return l.unit === "points" ? `${text.replace("%", "")} points` : text;
}

function Numbers({ numbers, form }: { numbers: NumbersData; form: keyof typeof FORM }) {
  const period = form === "10-K" ? "Year" : "Quarter";
  return (
    <section className="changed">
      <h3 data-part="Numbers">The numbers</h3>
      <p className="fine">
        {period} to {day(numbers.period_end)}, against the {period.toLowerCase()} to {day(numbers.before_end)}. Large
        changes are in bold.
      </p>
      <div className="scroll" tabIndex={0} role="region" aria-label="Changes in the numbers">
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">Line</th>
              <th scope="col">Before</th>
              <th scope="col">Now</th>
              <th scope="col">Change</th>
            </tr>
          </thead>
          <tbody>
            {numbers.lines.map((l) => {
              const now = lineValue(l.line, l.now);
              return (
                <tr key={l.line}>
                  <th scope="row">{LINES[l.line].label}</th>
                  <td>{lineValue(l.line, l.before)}</td>
                  <td>
                    {l.url ? (
                      <a href={l.url} target="_blank" rel="noreferrer">
                        {now}
                      </a>
                    ) : (
                      now
                    )}
                  </td>
                  <td>{l.notable ? <strong>{size(l)}</strong> : size(l)}</td>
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
        <h1>What changed <Help id="changes" /></h1>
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
      <SectionBar />
      {data.reports.map((r) => (
        <section key={r.now.url}>
          <h2 data-part={r.now.form === "10-K" ? "Annual report" : "Quarterly report"}>In the latest {FORM[r.now.form]}</h2>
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
            . New wording is highlighted, and passages about serious subjects come first.
          </p>
          {r.numbers ? (
            <Numbers numbers={r.numbers} form={r.now.form} />
          ) : (
            <p className="fine">The SEC has not published this report's figures as data, so only its text is compared.</p>
          )}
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
