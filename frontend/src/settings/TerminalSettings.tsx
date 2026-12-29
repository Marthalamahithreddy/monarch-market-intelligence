import { useState } from "react";
import { Failed } from "../components/Bits";
import { request, useApi } from "../lib/api";
import { Setting } from "./Setting";

/** The mmi command, for people who like to type. */
export function TerminalSettings() {
  const { data, error, reload } = useApi<{ installed: boolean; path: string; file: string | null }>("/terminal");
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function change(method: "POST" | "DELETE") {
    setBusy(true);
    setProblem(null);
    setDone(null);
    try {
      setDone((await request<{ said: string }>("/terminal", { method })).said);
    } catch (e) {
      setProblem((e as Error).message);
    }
    reload();
    setBusy(false);
  }
  return (
    <section>
      <h2 data-part="Terminal">Terminal</h2>
      {error && <Failed message={error} retry={reload} />}
      {data && (
        <>
          <Setting
            title="The mmi command"
            hint="For people who like to type: mmi today, mmi portfolio or mmi stock AAPL gives a short answer in a terminal window. It changes nothing you saved, and answers while MMI runs."
          >
            <button type="button" onClick={() => change(data.installed ? "DELETE" : "POST")} disabled={busy}>
              {data.installed ? "Remove" : "Set up"}
            </button>
          </Setting>
          {!data.installed && !done && (
            <p className="fine">
              Set up adds one small file, {data.path}.{data.file && ` If your terminal does not look there yet, it also adds one line to ${data.file}.`} Remove takes both
              away.
            </p>
          )}
        </>
      )}
      <p role="status">{done}</p>
      {problem && <Failed message={problem} />}
    </section>
  );
}
