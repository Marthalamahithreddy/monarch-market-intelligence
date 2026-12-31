import { useEffect } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Failed, Loading, OwnSince } from "../components/Bits";
import { CopyMoved } from "../components/CopyMoved";
import { SectionBar } from "../components/SectionBar";
import { Search } from "../components/Search";
import {
  type Changes as Data,
  type ChangedSection,
  type Customers,
  type NumberChange,
  type Numbers as NumbersData,
  type Report,
  type Share,
  useApi,
} from "../lib/api";
import { day, LINES, lineValue, moneyName, percent } from "../lib/format";
import { useWatchlist } from "../lib/watch";
import { Help } from "../components/Help";
import { Boasts, OwnFigures, SectionText } from "../components/ReportText";

const FORM = { "10-K": "annual report", "10-Q": "quarterly report" };

function Section({ section, report }: { section: ChangedSection; report: Report }) {
  return (
    <section className="changed">
      <h3 data-part={section.name}>{section.name}</h3>
      {section.name === "Management's discussion" && <p className="fine">How the company explains its own results.</p>}
      {section.name === "Accounting policies" && section.status === "compared" && (
        <p className="fine">
          How the company chose to count its sales, costs and belongings. New rules that every company must follow are left
          out.
        </p>
      )}
      <SectionText section={section} annual={report.now.form === "10-K"} />
    </section>
  );
}

function size(l: NumberChange): string {
  if (l.unit === "percent" && l.now < 0 && l.before > 0) return "Turned negative";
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
        changes are in bold.{numbers.currency && numbers.currency !== "USD" && ` Amounts are in ${moneyName(numbers.currency)}.`}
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
              const now = lineValue(l.line, l.now, numbers.currency);
              return (
                <tr key={l.line}>
                  <th scope="row">{LINES[l.line].label}</th>
                  <td>{lineValue(l.line, l.before, numbers.currency)}</td>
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
          <CopyMoved symbol={symbol} />
          <Link to={`/company/${symbol}#debt`}>Its debt</Link>
          <Link to="/changes">Choose another company</Link>
        </p>
      </header>
      <SectionBar />
      {data.own_since && (
        <p className="fine">
          <OwnSince since={data.own_since} />
        </p>
      )}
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
          {r.measures && r.measures.length > 0 && (
            <section className="changed">
              <h3 data-part="Its own figures">Its own figures count something else</h3>
              <OwnFigures changed={r.measures} />
            </section>
          )}
          {r.boasts && r.boasts.length > 0 && (
            <section className="changed">
              <h3 data-part="Claims that are gone">Claims that are gone</h3>
              <Boasts gone={r.boasts} />
            </section>
          )}
          {r.sections
            .filter((s) => s.name !== "Debt")
            .map((s) => (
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
