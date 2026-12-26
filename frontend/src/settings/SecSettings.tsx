import { type FormEvent, useState } from "react";
import { Failed } from "../components/Bits";
import { request, type Status, useApi } from "../lib/api";
import { Setting } from "./Setting";

/** The SEC gives its filings to anyone who says who is asking. */
export function SecSettings() {
  const { data, error, reload } = useApi<Status>("/status");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [changing, setChanging] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await request("/contact", { method: "PUT", body: JSON.stringify({ name, email }) });
      // Every page asked for its data without the filings, so start again.
      location.reload();
    } catch (err) {
      setProblem((err as Error).message);
      setBusy(false);
    }
  }
  return (
    <section>
      <h2 data-part="SEC filings">SEC filings</h2>
      {error && <Failed message={error} retry={reload} />}
      {data?.contact && !changing ? (
        <Setting
          title="Filings are on"
          hint={
            data.contact === "env"
              ? "Your contact is in the .env file. Change it there."
              : "Your name and email are kept on this computer and sent only to the SEC."
          }
        >
          {data.contact === "app" && (
            <button type="button" onClick={() => setChanging(true)}>
              Change contact
            </button>
          )}
        </Setting>
      ) : (
        data && (
          <>
            <p className="prose">
              Up to 20 years of financials, warning signs, insider buying and What changed come from the SEC, the US regulator. It is free, and
              asks every program for a name and an email. They are kept on this computer and sent only to the SEC.
            </p>
            <form className="filters contact" onSubmit={save}>
              <label>
                Name
                <input autoComplete="name" required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
              </label>
              <label>
                Email
                <input type="email" autoComplete="email" required maxLength={120} value={email} onChange={(e) => setEmail(e.target.value)} />
              </label>
              <button type="submit" className="primary" disabled={busy}>
                Turn on filings
              </button>
            </form>
            {problem && <Failed message={problem} />}
          </>
        )
      )}
    </section>
  );
}
