import { useRef, useState } from "react";
import type { OneSum } from "../lib/api";
import { monthName } from "../lib/format";
import { whole } from "./GoalCheck";

export const MONTHS = Array.from({ length: 12 }, (_, i) => new Date(2000, i, 15).toLocaleDateString("en-US", { month: "long" }));
const MOST = 10;
type Row = { key: number; out: boolean; amount: string; month: string; year: string; name: string };

/** As in "In March 2029, $20,000 goes out (Car)." */
export const sumWords = (sums: OneSum[]) =>
  sums
    .map((s) => ` In ${monthName(s.month)}, ${whole(Math.abs(s.amount))} ${s.amount < 0 ? "goes out" : "comes in"}${s.name && ` (${s.name})`}.`)
    .join("");

/** What the one-time sums a form holds come to, one way or the other. */
export const added = (sums: OneSum[], out: boolean) =>
  sums.reduce((all, s) => all + (s.amount < 0 === out ? Math.abs(s.amount) : 0), 0);

/** One-time sums in a form, sent with it as one field. A month that has come is over, so it is not offered again. */
export function Sums({ of = [] }: { of?: OneSum[] }) {
  const now = new Date();
  const next = new Date(now.getFullYear(), now.getMonth() + 1, 1);
  const first = `${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, "0")}`;
  const made = useRef(0);
  const [rows, setRows] = useState<Row[]>(() =>
    of
      .filter((s) => s.month >= first)
      .map((s) => ({
        key: made.current++,
        out: s.amount < 0,
        amount: String(Math.round(Math.abs(s.amount))),
        month: s.month.slice(5),
        year: s.month.slice(0, 4),
        name: s.name,
      })),
  );
  const change = (key: number, to: Partial<Row>) => setRows((old) => old.map((r) => (r.key === key ? { ...r, ...to } : r)));
  const sums = rows.map((r) => ({ month: `${r.year}-${r.month}`, amount: Number(r.amount) * (r.out ? -1 : 1), name: r.name }));
  return (
    <>
      <input type="hidden" name="sums" value={JSON.stringify(sums)} />
      {rows.map((r, i) => (
        <div key={r.key} className="sum" role="group" aria-label={`One-time sum ${i + 1}`}>
          <label>
            One-time sum
            <select value={r.out ? "out" : "in"} onChange={(e) => change(r.key, { out: e.target.value === "out" })}>
              <option value="out">Taken out</option>
              <option value="in">Coming in</option>
            </select>
          </label>
          <label>
            In today's money, $
            <input type="number" required min="1" step="any" value={r.amount} onChange={(e) => change(r.key, { amount: e.target.value })} />
          </label>
          <label>
            In the month of
            <select value={r.month} onChange={(e) => change(r.key, { month: e.target.value })}>
              {MONTHS.map((m, n) => (
                <option key={m} value={String(n + 1).padStart(2, "0")}>
                  {m}
                </option>
              ))}
            </select>
          </label>
          <label>
            Year
            <input
              type="number"
              required
              min={now.getFullYear()}
              max={now.getFullYear() + 40}
              value={r.year}
              onChange={(e) => change(r.key, { year: e.target.value })}
            />
          </label>
          <label>
            What for
            <input
              maxLength={40}
              placeholder={r.out ? "A car" : "An inheritance"}
              autoComplete="off"
              value={r.name}
              onChange={(e) => change(r.key, { name: e.target.value })}
            />
          </label>
          <button type="button" aria-label={`Remove one-time sum ${i + 1}`} onClick={() => setRows((old) => old.filter((o) => o.key !== r.key))}>
            Remove
          </button>
        </div>
      ))}
      {rows.length < MOST && (
        <button
          type="button"
          onClick={() =>
            setRows((old) => [
              ...old,
              { key: made.current++, out: true, amount: "", month: first.slice(5), year: String(next.getFullYear() + 1), name: "" },
            ])
          }
        >
          Add a one-time sum
        </button>
      )}
    </>
  );
}
