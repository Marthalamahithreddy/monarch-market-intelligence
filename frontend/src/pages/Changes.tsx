import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Failed, Loading } from "../components/Bits";
import { SectionBar } from "../components/SectionBar";
import { Search } from "../components/Search";
import {
  type Changes as Data,
  type ChangedSection,
  type Customers,
  type Life,
  type NumberChange,
  type Numbers as NumbersData,
  type Passage,
  type Report,
  type Share,
  useApi,
} from "../lib/api";
import { day, LINES, lineValue, number, percent } from "../lib/format";
import { useWatchlist } from "../lib/watch";
import { Help } from "../components/Help";

/** Passages that are gone, shown before the reader asks for more. The server puts those most likely to matter first. */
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
            {p.topics && p.topics.length > 0 && <p className="topics">{p.topics.join(", ")}</p>}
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

const count = (n: number) => `${number(n, 0)} ${n === 1 ? "passage" : "passages"}`;

/** The lines of one new passage. Pressing them opens all of it. */
function Told({ passage: p }: { passage: Passage }) {
  const title = p.new_heading ? p.heading : null;
  const words = p.pieces.reduce((sum, [text]) => sum + text.split(/\s+/).filter(Boolean).length, 0);
  const lines = [
    ...(title
      ? [
          <>
            <span className="tag">New topic</span> <strong>{title}</strong>
          </>,
        ]
      : []),
    ...(p.lines ?? []),
    ...(p.later
      ? [
          <>
            <strong>Later in the same passage:</strong> {p.later}
          </>,
        ]
      : []),
  ];
  return (
    <li>
      <details>
        <summary>
          <span className="told-lines">
            {lines.map((line, i) => (
              <span key={i}>
                {line}
                {i === lines.length - 1 && <span className="fine"> {number(words, 0)} words</span>}
              </span>
            ))}
          </span>
        </summary>
        <div className="told-whole">
          {p.heading && !title && <p className="fine">Under: {p.heading}</p>}
          <p>
            <Pieces pieces={p.pieces} />
          </p>
        </div>
      </details>
    </li>
  );
}

function ToldList({ passages }: { passages: Passage[] }) {
  return (
    <ul className="told">
      {passages.map((p, i) => (
        <Told key={i} passage={p} />
      ))}
    </ul>
  );
}

/** What is new, one line for each fact. Nothing is left out: what only warns or repeats is folded below. */
function New({ title, passages }: { title: string; passages: Passage[] }) {
  if (!passages.length) return null;
  // The website shows older comparisons, without lines, until its data is renewed.
  if (passages.some((p) => !p.lines)) return <Passages title={title} passages={passages} total={passages.length} />;
  const [first, general, repeats] = (["first", "general", "repeat"] as const).map((place) => passages.filter((p) => p.place === place));
  return (
    <div className="new-passages">
      <h4>
        {title} ({count(passages.length)})
      </h4>
      {first.length > 0 && <ToldList passages={first} />}
      {general.length > 0 && (
        <details>
          <summary>
            {general.length} {first.length ? "more " : ""}that mostly {general.length === 1 ? "warns or explains" : "warn or explain"}
          </summary>
          <ToldList passages={general} />
        </details>
      )}
      {repeats.length > 0 && (
        <details>
          <summary>
            {repeats.length} {first.length || general.length ? "more " : ""}that {repeats.length === 1 ? "repeats" : "repeat"} other lines of this report
          </summary>
          <ToldList passages={repeats} />
        </details>
      )}
    </div>
  );
}

const span = ([low, high]: [number, number]) => `${low === high ? "" : `${number(low, low % 1 ? 1 : 0)} to `}${number(high, high % 1 ? 1 : 0)} years`;

/** The years over which a building or a server is written off. A change moves the profit without a single extra sale. */
function Lives({ lives }: { lives: Life[] }) {
  return (
    <>
      <h4>Written off over other years than before</h4>
      <ul className="plain">
        {lives.map((l) => (
          <li key={l.kind}>
            {l.kind[0].toUpperCase() + l.kind.slice(1)}: <strong>{span(l.now)}</strong>, before {span(l.before)}
          </li>
        ))}
      </ul>
      <p className="fine">
        More years make the cost of each year smaller, and the profit larger. Sometimes only what belongs to a group has
        changed, so read the company's own words too.
      </p>
    </>
  );
}

/** Policies are polished every year, so what says that something changed is kept apart from the rest. */
function PolicyPassages({ section, annual }: { section: ChangedSection; annual: boolean }) {
  const changed = section.added.filter((p) => p.otherwise);
  const rest = section.added.filter((p) => !p.otherwise);
  return (
    <>
      {changed.length ? (
        <New title="Says that something changed" passages={changed} />
      ) : (
        <p>No new passage says outright that a method changed.</p>
      )}
      <New title={annual ? "Other new wording this year" : "Other new wording this quarter"} passages={rest} />
    </>
  );
}

function longer(grown: number): string {
  return grown >= 100 ? `${number(1 + grown / 100, 1)} times as long as` : `${number(grown, 0)}% longer than`;
}

function Section({ section, report, symbol }: { section: ChangedSection; report: Report; symbol: string }) {
  const annual = report.now.form === "10-K";
  const debt = section.name === "Debt";
  const policies = section.name === "Accounting policies";
  const nothing = !section.added_total && !section.removed_total && !section.reworded_total;
  return (
    <section className="changed">
      <h3 data-part={section.name}>{section.name}</h3>
      {section.name === "Management's discussion" && <p className="fine">How the company explains its own results.</p>}
      {debt && (section.status === "compared" || section.status === "first") && (
        <p className="fine">
          What the company owes, from the notes to its accounts. Tables of figures are left out.{" "}
          <Link to={`/company/${symbol}`}>Its page</Link> can show when the debt is due.
        </p>
      )}
      {policies && section.status === "compared" && (
        <p className="fine">
          How the company chose to count its sales, costs and belongings. New rules that every company must follow are left
          out.
        </p>
      )}
      {section.from_note && !debt && !policies && (
        <p className="fine">Read from the notes to the accounts, because the section itself only points there.</p>
      )}
      {section.status === "missing" && (
        <p className="fine">
          {debt
            ? "No debt footnote was found in this report. The company may have no debt, or write about it somewhere else."
            : "This report has no such section that could be read."}
        </p>
      )}
      {section.status === "gone" && (
        <p>
          This report has no debt footnote, but the one before did. The company may have paid off its debt, or now write
          about it somewhere else.
        </p>
      )}
      {section.status === "first" && (
        <>
          <p>No debt footnote was found in the report before, so there is nothing to compare this one with. It begins:</p>
          <p className="prose">
            <q>{section.text}</q>
          </p>
        </>
      )}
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
          {section.grown_pct != null && (
            <p>
              <strong>
                {section.from_note ? "This footnote" : "This section"} is {longer(section.grown_pct)} last year's.
              </strong>
            </p>
          )}
          <p>
            {nothing
              ? "No new wording."
              : section.unchanged_pct != null
                ? `${number(section.unchanged_pct, 0)}% of the text is in sentences that did not change.${
                    section.unchanged_pct < 50 && !debt ? " Much of the section was rewritten, so many changes may only be style." : ""
                  }`
                : "Compared with the previous quarter and the latest annual report."}
          </p>
          {section.lives && section.lives.length > 0 && <Lives lives={section.lives} />}
          {policies ? (
            <PolicyPassages section={section} annual={annual} />
          ) : (
            <New title={annual ? "New this year" : "New this quarter"} passages={section.added} />
          )}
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
  if (l.change == null) return "-";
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

const share = (s: Share) => percent(s.percent, s.percent % 1 ? 1 : 0);

/** The largest single customer. Only without one, the share of a few together. */
function largest(shares: Share[]): Share | undefined {
  return shares.find((s) => !s.group) ?? shares[0];
}

/** Smaller shares are left to the company's own words. */
const WORTH_NAMING = 5;

/** What the largest customer was, as the start of a sentence. */
function was(s: Share): string {
  if (s.group) return `A few customers together were ${share(s)} of sales`;
  return `The largest customer${s.name ? `, ${s.name},` : ""} was ${share(s)} of sales`;
}

/** How much of the sales would go if one customer left. */
function BigCustomers({ customers, annual }: { customers: Customers; annual: boolean }) {
  const now = largest(customers.now);
  // A single customer is only set against a single one, and not against a few together.
  const before = now ? customers.before.find((s) => s.group === now.group) : largest(customers.before);
  const others = customers.now.filter((s) => s !== now && !s.group && !now?.group && s.percent >= WORTH_NAMING);
  const written = !now && !customers.none && customers.words.length > 0;
  const earlier = annual ? "The year before" : "In the same quarter a year before";
  return (
    <section className="changed">
      <h3 data-part="Big customers">Big customers</h3>
      <p className="fine">How much of its sales the company would lose if one customer left.</p>
      {now ? (
        <p>
          <strong>
            {was(now)}
            {annual ? "" : " in this quarter"}.
          </strong>
          {others.length > 0 && ` Other large ones: ${others.map((s) => (s.name ? `${s.name} ${share(s)}` : share(s))).join(", ")}.`}
        </p>
      ) : (
        <p>
          {customers.none
            ? "The company says that no customer is above about 10% of its sales."
            : written
              ? "The report does not mark a customer's share of this year's sales, so MMI shows what it says about it."
              : "This report gives no customer's share of all sales that MMI can read. That does not prove that there is no big customer."}
        </p>
      )}
      {before ? (
        <p>
          {earlier}: {was(before)[0].toLowerCase() + was(before).slice(1)}.
        </p>
      ) : (
        now && (
          <p>
            {customers.before_none
              ? "The company says that no customer was above about 10% of its sales the year before."
              : "MMI found no share for the year before."}
          </p>
        )
      )}
      {customers.words.length > 0 && (
        <details open={!customers.none}>
          <summary>In the company's own words</summary>
          <p className="prose">
            <q>{customers.words.join(" ")}</q>
          </p>
        </details>
      )}
      {now && customers.words.length === 0 && <p className="fine">The report gives this in a table, without a sentence to quote.</p>}
      {now && !now.name && (
        <p className="fine">
          Companies seldom say who the customer is.{before && " It can be a different one from the year before."}
        </p>
      )}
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
            . Each line about something new is the company's own sentence. Press it to read the whole passage, with the
            new wording highlighted. What happened comes first. Fixed rules choose the lines and their order, and they
            can misjudge.
          </p>
          {r.numbers ? (
            <Numbers numbers={r.numbers} form={r.now.form} />
          ) : (
            <p className="fine">The SEC has not published this report's figures as data, so only its text is compared.</p>
          )}
          {r.customers && <BigCustomers customers={r.customers} annual={r.now.form === "10-K"} />}
          {r.sections.map((s) => (
            <Section key={s.name} section={s} report={r} symbol={symbol} />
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
