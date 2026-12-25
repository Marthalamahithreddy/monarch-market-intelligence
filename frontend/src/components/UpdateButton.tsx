import { useEffect, useState } from "react";
import { type Newer, request, type Updating, useApi } from "../lib/api";

const STEPS = {
  backup: "Making a backup of your data",
  download: "Downloading",
  packages: "Setting it up. This can take a few minutes",
  trial: "Trying it on a copy of your data",
  restart: "Starting the new version",
};
const PAUSE = 1000;

/** Installs a newer version when pressed, says how far it is, and loads the page again once it runs. */
export function UpdateButton({ from, to }: { from: string; to: string }) {
  const { data } = useApi<Updating>("/update");
  const [now, setNow] = useState<Updating>();
  const [busy, setBusy] = useState<boolean>();
  const [problem, setProblem] = useState<string | null>(null);
  const seen = now ?? data;
  // Another tab may have started it.
  const going = busy ?? !!data?.step;

  useEffect(() => {
    if (!going) return;
    let over = false;
    let timer = 0;
    async function look() {
      try {
        const { version } = await request<Newer>("/newer");
        if (version !== from) return location.reload();
        const next = await request<Updating>("/update");
        if (over) return;
        setNow(next);
        if (!next.step) {
          setBusy(false);
          return setProblem(next.problem ?? (next.failed === to ? `Version ${to} did not start, so MMI went back to ${from}. Nothing was lost.` : null));
        }
      } catch {
        // MMI does not answer while it starts again.
      }
      if (!over) timer = window.setTimeout(look, PAUSE);
    }
    timer = window.setTimeout(look, PAUSE);
    return () => {
      over = true;
      clearTimeout(timer);
    };
  }, [going, from, to]);

  if (!seen || seen.why_not) return null;
  return (
    <>
      {going && !problem ? (
        <span role="status">{STEPS[seen.step ?? "backup"]}. Keep MMI open.</span>
      ) : (
        <button
          type="button"
          className="primary"
          onClick={async () => {
            setProblem(null);
            setBusy(true);
            try {
              setNow(await request<Updating>("/update", { method: "POST" }));
            } catch (e) {
              setBusy(false);
              setProblem((e as Error).message);
            }
          }}
        >
          {problem || seen.failed === to ? "Try again" : `Update to ${to}`}
        </button>
      )}
      {problem ? <span className="error" role="alert">{problem}</span> : !going && seen.failed === to && <span>Version {to} did not start last time, so MMI went back to {from}.</span>}
    </>
  );
}
