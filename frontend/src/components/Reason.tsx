import { type ReactNode, useState } from "react";
import { type ConditionKind, DEMO, type Note, request, useApi } from "../lib/api";
import { compact, day, money, percent } from "../lib/format";
import { Failed } from "./Bits";

type Unit = "percent" | "money" | "none";
const KINDS: Record<ConditionKind, { label: string; unit: Unit; start: number }> = {
  debt: { label: "Debt grows in a year by more than", unit: "percent", start: 50 },
  revenue: { label: "Revenue growth over a year falls below", unit: "percent", start: 0 },
  operating_margin: { label: "Operating margin falls below", unit: "percent", start: 10 },
  net_margin: { label: "Net margin falls below", unit: "percent", start: 5 },
  free_cash_flow: { label: "Free cash flow turns negative", unit: "none", start: 0 },
  shares: { label: "Share count grows in a year by more than", unit: "percent", start: 5 },
  price_below: { label: "Price falls below", unit: "money", start: 100 },
  price_above: { label: "Price rises above", unit: "money", start: 200 },
};
const MOST = 8;

function latest(kind: ConditionKind, value: number): string {
  if (kind === "free_cash_flow") return compact(value, "$");
  const change = kind === "debt" || kind === "revenue" || kind === "shares";
  return KINDS[kind].unit === "money" ? money(value) : percent(value, 1, change);
}

function Conditions({ note }: { note: Note }) {
  return (
    <ul className="plain conditions">
      {note.conditions.map((c) => (
        <li key={c.id}>
          <span className={c.met ? "tag alert" : "tag quiet"}>
            {c.met == null ? "Not known" : c.met ? "True now" : "Not true"}
          </span>{" "}
          {c.text}.{" "}
          <span className="fine">
            {c.now == null
              ? "The latest figure is not available."
              : `Latest: ${latest(c.kind, c.now)}${c.period_end ? `, in the report to ${day(c.period_end)}` : ""}.`}
          </span>
        </li>
      ))}
    </ul>
  );
}

type Draft = { kind: ConditionKind; value: string };

function Editor({ symbol, note, done }: { symbol: string; note: Note | null; done: (saved: boolean) => void }) {
  const [text, setText] = useState(note?.text ?? "");
  const [drafts, setDrafts] = useState<Draft[]>(
    note?.conditions.map((c) => ({ kind: c.kind, value: String(c.value) })) ?? [],
  );
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const update = (i: number, next: Partial<Draft>) => setDrafts(drafts.map((d, j) => (i === j ? { ...d, ...next } : d)));

  async function send(method: "PUT" | "DELETE") {
    setBusy(true);
    try {
      const conditions = drafts.map((d) => ({ kind: d.kind, value: Number(d.value) }));
      await request(`/journal/${symbol}`, {
        method,
        body: method === "PUT" ? JSON.stringify({ text, conditions }) : undefined,
      });
      done(true);
    } catch (e) {
      setProblem((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <form
      className="note-form"
      onSubmit={(e) => {
        e.preventDefault();
        send("PUT");
      }}
    >
      <label>
        Why do you own {symbol}, or want to?
        <textarea required maxLength={2000} rows={3} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      <fieldset>
        <legend>What would prove you wrong?</legend>
        {drafts.map((d, i) => (
          <div className="condition" key={i}>
            <select
              aria-label={`Condition ${i + 1}`}
              value={d.kind}
              onChange={(e) => {
                const kind = e.target.value as ConditionKind;
                update(i, { kind, value: String(KINDS[kind].start) });
              }}
            >
              {Object.entries(KINDS).map(([kind, { label }]) => (
                <option key={kind} value={kind}>
                  {label}
                </option>
              ))}
            </select>
            {KINDS[d.kind].unit !== "none" && (
              <label>
                {KINDS[d.kind].unit === "money" && "$ "}
                <input
                  type="number"
                  step="any"
                  required
                  aria-label={`Limit for condition ${i + 1}`}
                  value={d.value}
                  onChange={(e) => update(i, { value: e.target.value })}
                />
                {KINDS[d.kind].unit === "percent" && " %"}
              </label>
            )}
            <button type="button" className="link quiet" onClick={() => setDrafts(drafts.filter((_, j) => i !== j))}>
              Remove
            </button>
          </div>
        ))}
        {drafts.length < MOST && (
          <button type="button" onClick={() => setDrafts([...drafts, { kind: "debt", value: "50" }])}>
            Add a condition
          </button>
        )}
      </fieldset>
      <p className="fine">
        The app checks these against each new report and the latest price. If you set up Telegram or email, it tells you
        when one becomes true.
      </p>
      {problem && <Failed message={problem} />}
      <p className="actions">
        <button className="primary" disabled={busy}>
          Save
        </button>
        <button type="button" disabled={busy} onClick={() => done(false)}>
          Cancel
        </button>
        {note && (
          <button type="button" className="link quiet" disabled={busy} onClick={() => send("DELETE")}>
            Delete this note
          </button>
        )}
      </p>
    </form>
  );
}

/** Why the user owns a stock, and what would prove them wrong. */
export function Reason({ symbol, heading }: { symbol: string; heading: ReactNode }) {
  const { data, error, loading, reload } = useApi<Note | null>(`/journal/${encodeURIComponent(symbol)}`);
  const [editing, setEditing] = useState(false);
  if (loading) return null;
  if (error) return <Failed message={error} retry={reload} />;
  if (DEMO && !data) return null;
  return (
    <div className="reason">
      {heading}
      {editing ? (
        <Editor
          symbol={symbol}
          note={data ?? null}
          done={(saved) => {
            setEditing(false);
            if (saved) reload();
          }}
        />
      ) : (
        <>
          {data && <p className="prose own-words">{data.text}</p>}
          {data && <Conditions note={data} />}
          {!DEMO && (
            <button type="button" className={data ? "link" : undefined} onClick={() => setEditing(true)}>
              {data ? "Edit" : "Write down your reason"}
            </button>
          )}
        </>
      )}
    </div>
  );
}
