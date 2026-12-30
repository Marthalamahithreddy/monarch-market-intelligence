import { useEffect, useState } from "react";
import { type Changes, type Financials, request, type SalesParts } from "../lib/api";
import { compact, day, moneyName, sign } from "../lib/format";
import { movedText } from "../lib/moved";
import { yearTo } from "./DebtDue";

const say = { amount: (v: number, currency: string) => compact(v, sign(currency)), day, year: yearTo, money: moneyName };

async function collect(symbol: string, name: string): Promise<string> {
  const at = `/company/${encodeURIComponent(symbol)}`;
  // Without the figures or the split, the rest is still worth copying.
  const [changes, financials, parts] = await Promise.all([
    request<Changes>(`${at}/changes`),
    request<Financials>(`${at}/financials`).catch(() => null),
    request<SalesParts>(`${at}/parts`).catch(() => null),
  ]);
  return movedText(name, { changes, financials, parts }, say);
}

type State = { is: "ready" | "reading" | "copied" } | { is: "failed"; why: string } | { is: "by hand"; text: string };

/** Copies everything that moved as plain text. MMI itself sends it nowhere. */
export function CopyMoved({ symbol, name = symbol }: { symbol: string; name?: string }) {
  const [state, setState] = useState<State>({ is: "ready" });
  useEffect(() => {
    if (state.is !== "copied") return;
    const later = setTimeout(() => setState({ is: "ready" }), 4000);
    return () => clearTimeout(later);
  }, [state]);

  async function copy() {
    setState({ is: "reading" });
    const text = collect(symbol, name);
    try {
      // Reading takes longer than Safari allows between a press and a copy, so it gets the promise and waits itself.
      await navigator.clipboard.write([new ClipboardItem({ "text/plain": text.then((t) => new Blob([t], { type: "text/plain" })) })]);
      setState({ is: "copied" });
    } catch {
      await text.then(
        (t) => setState({ is: "by hand", text: t }),
        (e: Error) => setState({ is: "failed", why: e.message }),
      );
    }
  }
  return (
    <>
      <button type="button" className="link" onClick={copy} disabled={state.is === "reading"}>
        {state.is === "reading" ? "Reading its reports" : state.is === "copied" ? "Copied" : "Copy what moved"}
      </button>
      <span className="hidden" role="status">
        {state.is === "reading" ? "Reading its reports. This can take up to a minute." : state.is === "copied" ? "Copied. Paste it anywhere." : ""}
      </span>
      {state.is === "failed" && <span className="notice">{state.why}</span>}
      {state.is === "by hand" && (
        <label className="copy-by-hand">
          Your browser did not let MMI copy this. Select all of it and copy it yourself.
          <textarea readOnly rows={10} value={state.text} onFocus={(e) => e.target.select()} />
        </label>
      )}
    </>
  );
}
