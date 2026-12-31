import { useState } from "react";
import { request, type Rivals, useApi } from "../lib/api";
import { Failed } from "./Bits";

const together = (symbols: string[]) => [...symbols].sort().join();

/** The companies that someone saved to compare again. */
export function SavedRivals({ show }: { show: (symbols: string[]) => void }) {
  const { data, error, reload } = useApi<Rivals[]>("/rivals");
  const [problem, setProblem] = useState<string | null>(null);
  async function remove(id: number) {
    setProblem(null);
    try {
      await request(`/rivals/${id}`, { method: "DELETE" });
    } catch (e) {
      setProblem((e as Error).message);
    }
    reload();
  }
  if (error || problem)
    return (
      <li>
        <Failed message={(error ?? problem)!} retry={reload} />
      </li>
    );
  return data?.map((r) => (
    <li key={r.id}>
      <button type="button" onClick={() => show(r.symbols)}>
        <strong>{r.name}</strong>
        {r.symbols.join(", ")}
      </button>
      <button type="button" className="link quiet remove" aria-label={`Remove ${r.name}`} onClick={() => remove(r.id)}>
        Remove
      </button>
    </li>
  ));
}

/** One field to keep the companies that are on the page. */
export function SaveRivals({ tickers }: { tickers: string[] }) {
  const { data, reload } = useApi<Rivals[]>("/rivals");
  const [name, setName] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  if (!data) return null;
  const kept = data.find((r) => together(r.symbols) === together(tickers));
  if (kept) return <p className="fine">Saved as {kept.name}. You find it on this page when no company is chosen.</p>;
  return (
    <form
      className="results"
      onSubmit={async (e) => {
        e.preventDefault();
        setProblem(null);
        try {
          await request("/rivals", { method: "POST", body: JSON.stringify({ name: name.trim(), symbols: tickers }) });
          setName("");
          reload();
        } catch (e) {
          setProblem((e as Error).message);
        }
      }}
    >
      <input
        type="text"
        aria-label="Name for these companies"
        placeholder="Name these companies"
        maxLength={40}
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      <button type="submit" disabled={!name.trim()}>
        Save to compare again
      </button>
      {problem && <span role="alert">{problem}</span>}
    </form>
  );
}
