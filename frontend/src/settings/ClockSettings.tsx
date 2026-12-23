import { faceOf } from "../components/Clocks";
import { type Clock, dateIn, gap, LOCAL, LONGEST_NAME, MOST_CLOCKS, timeIn, zoneName } from "../lib/clock";
import { useNow } from "../lib/now";
import { update, useTheme } from "../theme/theme";
import { PlacePicker } from "./PlacePicker";
import { Choose, Setting, Switch } from "./Setting";

function Places() {
  const { preferences } = useTheme();
  const { clocks } = preferences;
  const face = faceOf(preferences);
  const now = useNow(face.seconds ? 1000 : 60000);
  const set = (next: Clock[]) => update({ clocks: next });
  return (
    <Setting
      wide
      title="Places"
      hint={`Up to ${MOST_CLOCKS}. Give each one any name, or leave the name empty. Stock prices, results and market hours stay on New York time.`}
    >
      <ul className="clock-list">
        {clocks.map((clock, i) => {
          const called = clock.name || "this clock";
          return (
            <li key={i}>
              <input
                type="text"
                aria-label={`Name of clock ${i + 1}`}
                value={clock.name}
                maxLength={LONGEST_NAME}
                placeholder="No name"
                onChange={(e) => set(clocks.map((c, n) => (n === i ? { ...c, name: e.target.value } : c)))}
              />
              <span>
                <strong>
                  {dateIn(clock.zone, now, face)} {timeIn(clock.zone, now, face)}
                </strong>{" "}
                <span className="fine">
                  {zoneName(clock.zone)}, {clock.zone === "local" ? "from this computer" : gap(clock.zone, now)}
                </span>
              </span>
              <span className="clock-actions">
                {i > 0 && (
                  <button
                    type="button"
                    className="link"
                    aria-label={`Move ${called} first`}
                    onClick={() => set([clock, ...clocks.filter((_, n) => n !== i)])}
                  >
                    Move first
                  </button>
                )}
                {clocks.length > 1 && (
                  <button
                    type="button"
                    className="link quiet"
                    aria-label={`Remove ${called}`}
                    onClick={() => set(clocks.filter((_, n) => n !== i))}
                  >
                    Remove
                  </button>
                )}
              </span>
            </li>
          );
        })}
      </ul>
      {clocks.length < MOST_CLOCKS ? (
        <div className="picker">
          <PlacePicker now={now} face={face} onPick={({ zone, name }) => set([...clocks, { zone, name }])} />
          {!clocks.some((c) => c.zone === "local") && (
            <button type="button" onClick={() => set([LOCAL, ...clocks])}>
              Add your own time
            </button>
          )}
        </div>
      ) : (
        <p className="fine">Remove a place to add another.</p>
      )}
    </Setting>
  );
}

export function ClockSettings() {
  const { preferences } = useTheme();
  const on = preferences.clock === "on";
  return (
    <section>
      <h2 data-part="Clock">Clock</h2>
      <Switch
        title="Show the clock"
        hint="At the top right of every page."
        on={on}
        onChange={(show) => update({ clock: show ? "on" : "off" })}
      />
      {on && (
        <>
          <Places />
          <Choose
            of="clockHours"
            title="Hours"
            options={{ system: "Follow my computer", "12-hour": "2:30 PM", "24-hour": "14:30" }}
          />
          <Switch
            title="Seconds"
            on={preferences.clockSeconds === "show"}
            onChange={(show) => update({ clockSeconds: show ? "show" : "hide" })}
          />
          <Choose
            of="clockDate"
            title="Date"
            hint="Without a date, a place that is a day ahead or behind still says so."
            options={{ none: "None", weekday: "Wed", full: "Wed, Dec 23" }}
          />
        </>
      )}
    </section>
  );
}
