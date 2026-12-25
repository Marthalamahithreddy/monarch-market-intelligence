import { useState } from "react";
import { Failed } from "../components/Bits";
import { request, useApi } from "../lib/api";
import { Setting } from "./Setting";

const size = (bytes: number) => (bytes < 1e6 ? "less than 1 MB" : `${Math.round(bytes / 1e6).toLocaleString("en-US")} MB`);

/** Copies of SEC files, which can always be downloaded again. */
export function SpaceSettings() {
  const { data, error, reload } = useApi<{ used: number; limit: number }>("/space");
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function clear() {
    setBusy(true);
    setProblem(null);
    setDone(null);
    try {
      const { freed } = await request<{ freed: number }>("/space", { method: "DELETE" });
      setDone(freed ? `Cleared ${size(freed)}.` : "There was nothing to clear.");
    } catch (e) {
      setProblem((e as Error).message);
    }
    reload();
    setBusy(false);
  }
  return (
    <section>
      <h2 data-part="Disk space">Disk space</h2>
      {error && <Failed message={error} retry={reload} />}
      {data && (
        <Setting
          title={`Saved SEC files: ${size(data.used)}`}
          hint={`They make pages open faster. The oldest are deleted once they pass ${size(data.limit)}. Clearing them never touches your trades, notes, settings or backups.`}
        >
          <button type="button" onClick={clear} disabled={busy || !data.used}>
            Clear
          </button>
        </Setting>
      )}
      <p role="status">{done}</p>
      {problem && <Failed message={problem} />}
    </section>
  );
}
