import { type FormEvent, useState } from "react";
import { request, type Watchlist } from "../lib/api";
import { useWatchlist } from "../lib/watch";
import { Failed } from "./Bits";
import { Popover } from "./Popover";

type Group = Watchlist["groups"][number];

function NameForm({ first = "", press, send }: { first?: string; press: string; send: (name: string) => Promise<string | null> }) {
  const [problem, setProblem] = useState<string | null>(null);
  return (
    <form
      className="name-form"
      onSubmit={async (e: FormEvent<HTMLFormElement>) => {
        e.preventDefault();
        const form = e.currentTarget;
        const failed = await send(String(new FormData(form).get("name")));
        setProblem(failed);
        if (!failed) form.closest<HTMLElement>("[popover]")?.hidePopover();
      }}
    >
      <label>
        Name
        <input name="name" required maxLength={40} defaultValue={first} placeholder="Such as Dividends" autoComplete="off" autoFocus />
      </label>
      <button className="primary">{press}</button>
      {problem && <Failed message={problem} />}
    </form>
  );
}

/** Every group beside "All", and what can be done with the chosen one. */
export function GroupBar({ groups, all, chosen, choose }: { groups: Group[]; all: number; chosen?: Group; choose: (id: number | null) => void }) {
  const { change, reload } = useWatchlist();
  const [problem, setProblem] = useState<string | null>(null);
  return (
    <>
      <div className="group-bar" role="group" aria-label="Groups">
        {groups.length > 0 && (
          <button type="button" className="group" aria-pressed={!chosen} onClick={() => choose(null)}>
            All <span>{all}</span>
          </button>
        )}
        {groups.map((g) => (
          <button key={g.id} type="button" className="group" aria-pressed={g === chosen} onClick={() => choose(g.id)}>
            {g.name} <span>{g.symbols.length}</span>
          </button>
        ))}
        <Popover className="link" label="New group" name="New group">
          {() => (
            <NameForm
              press="Make group"
              send={async (name) => {
                try {
                  const { id } = await request<{ id: number }>("/groups", { method: "POST", body: JSON.stringify({ name }) });
                  await reload();
                  choose(id);
                  return null;
                } catch (e) {
                  return (e as Error).message;
                }
              }}
            />
          )}
        </Popover>
        {chosen && (
          <>
            <Popover key={chosen.id} className="link" label="Rename" name={`Rename ${chosen.name}`}>
              {() => <NameForm first={chosen.name} press="Save name" send={(name) => change(`/groups/${chosen.id}`, "PUT", { name })} />}
            </Popover>
            <button
              type="button"
              className="link quiet"
              onClick={async () => {
                if (chosen.symbols.length && !confirm(`Delete the group ${chosen.name}? Its stocks stay on your watchlist.`)) return;
                const failed = await change(`/groups/${chosen.id}`, "DELETE");
                setProblem(failed);
                if (!failed) choose(null);
              }}
            >
              Delete group
            </button>
          </>
        )}
      </div>
      {problem && <Failed message={problem} />}
    </>
  );
}

/** The groups one stock is in, to tick. */
export function InGroups({ symbol, groups }: { symbol: string; groups: Group[] }) {
  const { change, busy } = useWatchlist();
  const [problem, setProblem] = useState<string | null>(null);
  const mine = groups.filter((g) => g.symbols.includes(symbol));
  return (
    <Popover className="link quiet" label={mine.length ? mine.map((g) => g.name).join(", ") : "Add"} name={`Groups of ${symbol}`} apart>
      {() => (
        <>
          <p>
            <strong>{symbol}</strong> is in these groups:
          </p>
          <div className="tick-list">
            {groups.map((g) => (
              <label key={g.id}>
                <input
                  type="checkbox"
                  checked={mine.includes(g)}
                  disabled={busy}
                  onChange={async (e) => setProblem(await change(`/groups/${g.id}/${symbol}`, e.target.checked ? "PUT" : "DELETE"))}
                />
                {g.name}
              </label>
            ))}
          </div>
          {problem && <Failed message={problem} />}
        </>
      )}
    </Popover>
  );
}
