import { useEffect, useRef, useState } from "react";
import { Failed } from "../components/Bits";
import { type Opening, request, useApi } from "../lib/api";
import { Setting, Switch } from "./Setting";

const PAUSE = 2000;
const PLACE = /Mac/.test(navigator.platform) ? "Applications folder" : /Win/.test(navigator.platform) ? "Start menu" : "list of apps";

/** Covers the page once MMI has stopped or is gone, because nothing on it would work. It loads again when MMI does. */
function Stopped({ icon, removed }: { icon: boolean; removed?: string }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    box.current?.showModal();
    let gone = false;
    const timer = setInterval(() => {
      request("/newer").then(
        () => gone && location.reload(),
        () => {
          gone = true;
        },
      );
    }, PAUSE);
    return () => clearInterval(timer);
  }, []);
  return (
    <dialog ref={box} className="leaving" aria-labelledby="stopped" onCancel={(e) => e.preventDefault()} onClose={(e) => e.currentTarget.showModal()}>
      <div>
        <h2 id="stopped">{removed ? "MMI is removed" : "MMI has stopped"}</h2>
        {removed ? (
          <p>
            You can close this page. Your trades, notes and backups are still in <strong>{removed}</strong>. If you install MMI again, it finds them. To delete them too, move
            that folder to the Trash.
          </p>
        ) : (
          <p>You can close this page. Everything you saved is still on your computer.</p>
        )}
        {!removed && <p>To use MMI again, {icon ? `open it from your ${PLACE}` : "start it the way you did before"}. This page then loads again by itself.</p>}
      </div>
    </dialog>
  );
}

/** Asks once more, because getting MMI back takes a download. */
function Removing({ remove, close }: { remove: () => void; close: () => void }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => box.current?.showModal(), []);
  return (
    <dialog ref={box} className="leaving" aria-labelledby="removing" onClose={close} onClick={(e) => e.target === box.current && box.current.close()}>
      <div>
        <h2 id="removing">Remove MMI from this computer?</h2>
        <p>This deletes the program and its icon. Your trades, notes and backups stay, and MMI finds them if you install it again.</p>
        <p className="actions">
          <button type="button" className="primary" onClick={remove}>
            Remove MMI
          </button>
          <button type="button" onClick={() => box.current?.close()}>
            Keep it
          </button>
        </p>
      </div>
    </dialog>
  );
}

/** The icon, starting when the user signs in, and stopping. */
export function StartingSettings() {
  const { data, error, reload } = useApi<Opening>("/opening");
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [stopped, setStopped] = useState(false);
  const [asking, setAsking] = useState(false);
  const [removed, setRemoved] = useState<string>();
  async function attempt(what: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    setDone(null);
    try {
      await what();
    } catch (e) {
      setProblem((e as Error).message);
    }
    setBusy(false);
  }
  const change = (next: Partial<Pick<Opening, "icon" | "sign_in">>) =>
    attempt(async () => {
      const { said } = await request<{ said: string | null }>("/opening", { method: "PUT", body: JSON.stringify(next) });
      setDone(said);
      reload();
    });
  return (
    <section>
      <h2 data-part="Starting and stopping">Starting and stopping</h2>
      {error && <Failed message={error} retry={reload} />}
      {data && (
        <>
          <Setting title="MMI's icon" hint={`Opens MMI from your ${PLACE}, like any other app. No other window has to stay open.`}>
            {/* Without it, there would be no way to open an MMI that is in its own place. */}
            {data.icon && data.installed ? (
              <span>It is there</span>
            ) : (
              <button type="button" onClick={() => change({ icon: !data.icon })} disabled={busy}>
                {data.icon ? "Remove" : "Add"}
              </button>
            )}
          </Setting>
          <Switch
            title="Start MMI when I sign in"
            hint={`MMI then watches your price alerts without opening a page. Telegram or email tells you at once if you set them up. Otherwise they wait in your notifications.${data.icon ? "" : " This also adds the icon."}`}
            on={data.sign_in}
            disabled={busy}
            onChange={(sign_in) => change({ sign_in })}
          />
          <Setting
            title="Stop MMI"
            hint={
              data.can_stop
                ? "MMI keeps running when you close its page, so that it can watch your price alerts. This ends it until you open it again."
                : "This copy was started with a command, so stop it in the window where that was typed."
            }
          >
            {data.can_stop && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  attempt(async () => {
                    await request("/stop", { method: "POST" });
                    setStopped(true);
                  })
                }
              >
                Stop MMI
              </button>
            )}
          </Setting>
          {data.installed && data.can_stop && (
            <Setting title="Remove MMI" hint="Deletes the program from this computer. Your trades, notes and backups stay.">
              <button type="button" disabled={busy} onClick={() => setAsking(true)}>
                Remove MMI
              </button>
            </Setting>
          )}
        </>
      )}
      <p role="status">{done}</p>
      {problem && <Failed message={problem} />}
      {asking && (
        <Removing
          close={() => setAsking(false)}
          remove={() =>
            attempt(async () => {
              const { data: folder } = await request<{ data: string }>("/remove", { method: "POST" });
              setAsking(false);
              setRemoved(folder);
            })
          }
        />
      )}
      {(stopped || removed) && <Stopped icon={!!data?.icon} removed={removed} />}
    </section>
  );
}
