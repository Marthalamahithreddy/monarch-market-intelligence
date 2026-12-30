import { useEffect, useState } from "react";
import { set, useOffer } from "../lib/undo";

const STAYS = 12_000;

/** What was just taken away, with a way back. It stays while the pointer or the keyboard is on it. */
export function UndoToast() {
  const offer = useOffer();
  const [held, setHeld] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    setProblem(null);
    setHeld(false);
  }, [offer]);
  useEffect(() => {
    if (!offer || held || busy || problem) return;
    const timer = setTimeout(() => set(null), STAYS);
    return () => clearTimeout(timer);
  }, [offer, held, busy, problem]);
  return (
    <div className="toast-place" role="status">
      {offer && (
        <div
          className="toast"
          onPointerEnter={() => setHeld(true)}
          onPointerLeave={() => setHeld(false)}
          onFocus={() => setHeld(true)}
          onBlur={() => setHeld(false)}
        >
          <div>
            <strong>{problem ?? offer.text}</strong>
            <button type="button" className="link" onClick={() => set(null)}>
              Close
            </button>
          </div>
          {!problem && (
            <div>
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    await offer.undo();
                    set(null);
                  } catch (e) {
                    setProblem((e as Error).message);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                Undo
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
