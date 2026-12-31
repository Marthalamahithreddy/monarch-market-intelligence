import { Fragment, type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { arrange, moved, type Order, SECTIONS, type Section, toUsual, useOrder } from "../lib/arrange";
import { wasHere } from "../lib/scroll";
import { Failed } from "./Bits";
import { Popover } from "./Popover";

const MOVES = { top: "M6 5h12M12 19V9M7.5 13.500 12 9l4.500 4.500", up: "M7 14.500 12 9.500l5 5", down: "M7 9.500l5 5 5-5" };
const SAYS = { top: "to the top", up: "up", down: "down" };
type Move = keyof typeof MOVES;

/** Every section with buttons, so it works with a mouse, a keyboard and a thumb. */
function List() {
  const { order, usual, problem } = useOrder();
  const [said, say] = useState("");
  const [before, setBefore] = useState<Order | null>(null);
  const box = useRef<HTMLDivElement>(null);
  /** The button to go to once the list is drawn again. A row that moves would lose it. */
  const next = useRef<string | null>(null);
  useLayoutEffect(() => {
    if (!next.current) return;
    (box.current!.querySelector<HTMLElement>(`[data-key="${next.current}"]`) ?? box.current!).focus();
    next.current = null;
  });
  const shown = order.sections.filter((id) => !order.away.includes(id));
  const away = order.sections.filter((id) => order.away.includes(id));

  function change(to: Order, words: string) {
    say(words);
    setBefore(null);
    arrange(to);
  }
  function move(id: Section, to: Move) {
    const after = moved(order, id, to);
    const place = after.sections.filter((s) => !after.away.includes(s)).indexOf(id) + 1;
    next.current = `${id}-${to}`;
    change(after, `${SECTIONS[id]} is number ${place} of ${shown.length}.`);
  }
  function putAway(id: Section) {
    const at = shown.indexOf(id);
    next.current = `${shown[at + 1] ?? shown[at - 1]}-away`;
    change({ ...order, away: [...order.away, id] }, `${SECTIONS[id]} is put away.`);
  }
  function bringBack(id: Section) {
    const at = away.indexOf(id);
    next.current = `${away[at + 1] ?? away[at - 1]}-back`;
    change({ ...order, away: order.away.filter((s) => s !== id) }, `${SECTIONS[id]} is back.`);
  }

  return (
    <div className="arrange" ref={box} tabIndex={-1}>
      <p>Every company's page follows this order. Some companies have fewer sections.</p>
      <p role="status" className="hidden">
        {said}
      </p>
      {problem && <Failed message={problem} />}
      <ol>
        {shown.map((id, i) => (
          <li key={id}>
            <span>{SECTIONS[id]}</span>
            {(Object.keys(MOVES) as Move[]).map((to) => (
              <button
                key={to}
                type="button"
                data-key={`${id}-${to}`}
                aria-label={`Move ${SECTIONS[id]} ${SAYS[to]}`}
                title={`Move ${SAYS[to]}`}
                // It keeps the focus at the end of the list, which a disabled button would lose.
                aria-disabled={to === "down" ? i === shown.length - 1 : i === 0}
                onClick={() => move(id, to)}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d={MOVES[to]} />
                </svg>
              </button>
            ))}
            <button type="button" className="link quiet" data-key={`${id}-away`} aria-label={`Put away ${SECTIONS[id]}`} onClick={() => putAway(id)}>
              Put away
            </button>
          </li>
        ))}
      </ol>
      {away.length > 0 && (
        <>
          <p>
            <strong>Put away</strong>, in a closed list at the end of the page:
          </p>
          <ul>
            {away.map((id) => (
              <li key={id}>
                <span>{SECTIONS[id]}</span>
                <button type="button" className="link" data-key={`${id}-back`} aria-label={`Bring back ${SECTIONS[id]}`} onClick={() => bringBack(id)}>
                  Bring back
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {!usual && (
        <button
          type="button"
          className="link"
          data-key="usual"
          onClick={() => {
            next.current = "undo";
            say("The page is back in the usual order.");
            setBefore(order);
            toUsual();
          }}
        >
          Back to the usual order
        </button>
      )}
      {usual && before && (
        <p>
          The page is back in the usual order.{" "}
          <button
            type="button"
            className="link"
            data-key="undo"
            onClick={() => {
              next.current = "usual";
              change(before, "Your own order is back.");
            }}
          >
            Undo
          </button>
        </p>
      )}
    </div>
  );
}

export function ArrangeButton() {
  return (
    <Popover className="link" label="Arrange this page" name="Arrange this page">
      {() => <List />}
    </Popover>
  );
}

function Away({ id, children }: { id: Section; children: ReactNode }) {
  const { hash, key } = useLocation();
  /** The link beside the price leads to the debt, also when that is put away. Going back does not open it again. */
  const asked = id === "debt" && hash === "#debt" && !wasHere(key);
  const [open, setOpen] = useState(asked);
  useEffect(() => {
    if (asked) setOpen(true);
  }, [asked, key]);
  return (
    <details open={open} onToggle={(e) => e.target === e.currentTarget && setOpen(e.currentTarget.open)}>
      <summary>{SECTIONS[id]}</summary>
      {/* Nothing in it is loaded before it is opened. */}
      {open && (
        <>
          <div className="was-away">{children}</div>
          <p className="fine">If nothing appears here, MMI has nothing about this for this company.</p>
          <BringBack id={id} />
        </>
      )}
    </details>
  );
}

function BringBack({ id }: { id: Section }) {
  const { order } = useOrder();
  return (
    <p className="actions">
      <button type="button" className="link" onClick={() => arrange({ ...order, away: order.away.filter((s) => s !== id) })}>
        Bring this section back
      </button>
    </p>
  );
}

/** The sections of a page in the chosen order. One that a company does not have is left out. */
export function Arranged({ sections }: { sections: Record<Section, ReactNode> }) {
  const { order, problem } = useOrder();
  const has = order.sections.filter((id) => sections[id]);
  const away = has.filter((id) => order.away.includes(id));
  return (
    <>
      {has
        .filter((id) => !away.includes(id))
        .map((id) => (
          <Fragment key={id}>{sections[id]}</Fragment>
        ))}
      {problem && <Failed message={problem} />}
      {away.length > 0 && (
        <section className="put-away">
          <h2 data-part="Put away">Put away</h2>
          <p>You put these sections away. Press one to see it here.</p>
          {away.map((id) => (
            <Away key={id} id={id}>
              {sections[id]}
            </Away>
          ))}
        </section>
      )}
    </>
  );
}
