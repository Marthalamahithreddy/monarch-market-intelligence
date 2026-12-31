import { useEffect, useRef, useState } from "react";
import { type PhraseSentence, type PhraseYears, useApi } from "../lib/api";
import { day, number } from "../lib/format";
import { Failed, Loading, OwnSince } from "./Bits";

const month = (end: string) => day(end, "month");

/** "is in 9 of 10 annual reports. The last one was for Dec 2024." The reports come with the newest first. */
function summary(reports: PhraseYears["reports"]): string {
  const known = reports.filter((r) => r.there != null);
  const there = known.filter((r) => r.there);
  if (!there.length) return `is in none of ${known.length} annual reports.`;
  if (there.length === known.length) return known.length === 1 ? "is in the only annual report." : `is in all ${known.length} annual reports.`;
  const said = `is in ${there.length} of ${known.length} annual reports.`;
  if (!known[0].there) return `${said} The last one was for ${month(there[0].period_end)}.`;
  const since = known.findIndex((r) => !r.there);
  return since === there.length ? `${said} The first one was for ${month(there[there.length - 1].period_end)}.` : said;
}

/** What one report says, read from the report itself. */
function OneYear({ symbol, phrase, report, found }: {
  symbol: string;
  phrase: string;
  report: PhraseYears["reports"][number];
  found: (accession: string) => void;
}) {
  const { data, error, reload } = useApi<PhraseSentence>(`/company/${symbol}/phrase/${report.accession}?q=${encodeURIComponent(phrase)}`);
  const missed = Boolean(data?.pieces) && report.there === false;
  useEffect(() => {
    if (missed) found(report.accession!);
  }, [missed, found, report.accession]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Reading the report for {month(report.period_end)}.</Loading>;
  return (
    <div className="told-whole">
      <p className="fine">
        Annual report for {month(report.period_end)}
        {data.count > 1 && `, ${number(data.count, 0)} times. The first full sentence:`}
      </p>
      {data.pieces ? (
        <p>
          {data.pieces[0]}
          <mark>{data.pieces[1]}</mark>
          {data.pieces[2]}
        </p>
      ) : report.there ? (
        <p>The SEC's search found the phrase here, but MMI could not find the sentence.</p>
      ) : (
        <p>MMI read this report too, and the phrase is not in it.</p>
      )}
      <a href={data.url} target="_blank" rel="noreferrer">
        Open the report
      </a>
    </div>
  );
}

function Years({ symbol, data }: { symbol: string; data: PhraseYears }) {
  const [open, setOpen] = useState<string | null>(null);
  // Reports in which MMI found what the search had missed.
  const [fixed, setFixed] = useState<string[]>([]);
  const found = useRef((accession: string) => setFixed((all) => (all.includes(accession) ? all : [...all, accession]))).current;
  const reports = data.reports.map((r) => ({ ...r, there: r.accession && fixed.includes(r.accession) ? true : r.there }));
  const unknown = reports.filter((r) => r.there == null).length;
  const shown = data.reports.find((r) => r.accession === open);
  return (
    <>
      <p role="status">
        <q>{data.phrase}</q> <strong>{summary(reports)}</strong>
      </p>
      <ol className="said-years">
        {[...reports].reverse().map((r) => {
          const label = r.there == null ? "Cannot tell" : r.there ? "Says it" : "Does not";
          const inside = (
            <>
              <span className="when">{month(r.period_end)}</span>
              <span className={r.there ? "says" : "silent"}>{label}</span>
            </>
          );
          return (
            <li key={r.period_end}>
              {r.accession && r.there != null ? (
                <button type="button" aria-pressed={open === r.accession} onClick={() => setOpen(open === r.accession ? null : r.accession)}>
                  {inside}
                </button>
              ) : (
                <div>{inside}</div>
              )}
            </li>
          );
        })}
      </ol>
      {fixed.length > 0 && <p className="fine">The SEC's search had missed it in {fixed.length === 1 ? "one report" : `${fixed.length} reports`}. MMI put that right.</p>}
      {shown && <OneYear key={shown.accession} symbol={symbol} phrase={data.phrase} report={shown} found={found} />}
      <p className="fine">
        <OwnSince since={data.own_since} />
        {data.shorter && "MMI left out the word with an apostrophe, because the SEC's search often misses those. "}
        {data.signs && "The search ignores signs such as + and $. "}
        {unknown > 0 && "Where MMI cannot tell, the SEC's search does not hold the report. "}
        Press a year to read it in the report. The search now and then misses a phrase, so press a year without it to have MMI read
        that report.
      </p>
    </>
  );
}

/** One field: in which annual reports the company used a phrase. */
export function PhraseSearch({ symbol, draft, setDraft, asked, ask }: {
  symbol: string;
  draft: string;
  setDraft: (text: string) => void;
  asked: string;
  ask: (phrase: string) => void;
}) {
  const { data, error, reload } = useApi<PhraseYears>(asked ? `/company/${symbol}/phrase?q=${encodeURIComponent(asked)}` : null);
  return (
    <div className="new-passages">
      <h3>Has it said this before?</h3>
      <form
        className="filters phrase"
        onSubmit={(e) => {
          e.preventDefault();
          ask(draft.trim());
        }}
      >
        <label>
          A phrase from its annual reports
          <input
            type="text"
            required
            minLength={3}
            maxLength={120}
            placeholder="the leader in"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
        </label>
        <button type="submit">Look</button>
      </form>
      <p className="fine">The phrase goes to the SEC's own search, with your SEC contact, as when MMI opens a report.</p>
      {error ? <Failed message={error} retry={reload} /> : asked && !data && <Loading>Asking the SEC's search.</Loading>}
      {data && <Years key={data.phrase} symbol={symbol} data={data} />}
    </div>
  );
}
