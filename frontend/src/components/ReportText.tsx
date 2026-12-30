import { type ReactNode, useState } from "react";
import type { Boast, ChangedSection, Life, MovedFigure, OwnFigure, Passage } from "../lib/api";
import { number } from "../lib/format";

/** Passages shown before the reader asks for more. The server puts those most likely to matter first. */
const FIRST = 3;

export function Pieces({ pieces }: { pieces: [string, boolean][] }) {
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

/** Three lines first, where a list stands among other things. */
function Few({ all, children }: { all: ReactNode[]; children: (shown: ReactNode[]) => ReactNode }) {
  const [open, setOpen] = useState(false);
  const more = all.length - FIRST;
  return (
    <>
      {children(open || more < 2 ? all : all.slice(0, FIRST))}
      {!open && more > 1 && (
        <button type="button" onClick={() => setOpen(true)}>
          Show {more} more
        </button>
      )}
    </>
  );
}

function ToldList({ passages, few }: { passages: Passage[]; few?: boolean }) {
  const all = passages.map((p, i) => <Told key={i} passage={p} />);
  return few ? <Few all={all}>{(shown) => <ul className="told">{shown}</ul>}</Few> : <ul className="told">{all}</ul>;
}

/** What is new, one line for each fact. Nothing is left out: what only warns or repeats is folded below. */
function New({ title, passages, few }: { title: string; passages: Passage[]; few?: boolean }) {
  if (!passages.length) return null;
  // The website shows older comparisons, without lines, until its data is renewed.
  if (passages.some((p) => !p.lines)) return <Passages title={title} passages={passages} total={passages.length} />;
  const [first, general, repeats] = (["first", "general", "repeat"] as const).map((place) => passages.filter((p) => p.place === place));
  return (
    <div className="new-passages">
      <h4>
        {title} ({count(passages.length)})
      </h4>
      {first.length > 0 && <ToldList passages={first} few={few} />}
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

/** Sentences whose words stayed, while an amount or a due date moved. Pressing one shows how it read before. */
function Figures({ moved }: { moved: MovedFigure[] }) {
  return (
    <div className="new-passages">
      <h4>
        {moved.length === 1 ? "A figure that moved" : `Figures that moved (${moved.length})`}
      </h4>
      <ul className="told">
        {moved.map((f) => (
          <li key={f.sentence}>
            <details>
              <summary>
                <span className="told-lines">
                  <span>
                    <strong>{f.now}</strong>, before {f.before}
                  </span>
                  <span>{f.sentence}</span>
                </span>
              </summary>
              <div className="told-whole">
                <p className="fine">Before: {f.sentence_before}</p>
                <p>
                  Now: <Pieces pieces={f.pieces} />
                </p>
              </div>
            </details>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The company's own yardsticks that count something else than in the report before. */
export function OwnFigures({ changed }: { changed: (OwnFigure & { from?: string })[] }) {
  const names = new Intl.ListFormat("en-US");
  return (
    <ul className="told">
      {changed.map((m) => (
        <li key={m.name + m.from}>
          <details>
            <summary>
              <span className="told-lines">
                <strong>{m.name[0].toUpperCase() + m.name.slice(1)}</strong>
                {m.added.length > 0 && <span>Now also names: {names.format(m.added)}</span>}
                {m.gone.length > 0 && <span>No longer names: {names.format(m.gone)}</span>}
                {!m.added.length && !m.gone.length && <span>Is explained in another way than before</span>}
                {m.from && <span className="fine">{m.from}</span>}
              </span>
            </summary>
            {m.pairs.map((p) => (
              <div key={p.before} className="told-whole">
                <p className="fine">Before: {p.before}</p>
                <p>
                  Now: <Pieces pieces={p.pieces} />
                </p>
              </div>
            ))}
          </details>
        </li>
      ))}
    </ul>
  );
}

/** What a company said in praise of itself, and says nowhere in its new report. */
export function Boasts({ gone, ask }: { gone: Boast[]; ask?: (phrase: string) => void }) {
  const all = gone.map((b) => (
    <li key={b.before}>
      <q>{b.before}</q>
      <span className="fine">{b.now ? <>The closest it says now: {b.now}</> : "MMI found nothing like it in the new report."}</span>
      {ask && b.phrase && (
        <button type="button" className="link" onClick={() => ask(b.phrase!)}>
          See which years said it
        </button>
      )}
    </li>
  ));
  return <Few all={all}>{(shown) => <ul className="moved">{shown}</ul>}</Few>;
}

function longer(grown: number): string {
  return grown >= 100 ? `${number(1 + grown / 100, 1)} times as long as` : `${number(grown, 0)}% longer than`;
}

/** What is new, moved, gone and reworded in one section of a report. `few` shows three new passages first. */
export function SectionText({ section, annual, few }: { section: ChangedSection; annual: boolean; few?: boolean }) {
  const debt = section.name === "Debt";
  const policies = section.name === "Accounting policies";
  const figures = section.figures ?? [];
  const nothing = !section.added_total && !section.removed_total && !section.reworded_total && !figures.length;
  return (
    <>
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
          {debt && figures.length > 0 && <Figures moved={figures} />}
          {policies ? (
            <PolicyPassages section={section} annual={annual} />
          ) : (
            <New title={annual ? "New this year" : "New this quarter"} passages={section.added} few={few} />
          )}
          {!debt && figures.length > 0 && <Figures moved={figures} />}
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
    </>
  );
}
