import { Link } from "react-router-dom";
import { dateIn, type Face, timeIn } from "../lib/clock";
import { useNow } from "../lib/now";
import type { Preferences } from "../theme/preferences";
import { useTheme } from "../theme/theme";

export const faceOf = (p: Preferences): Face => ({ hours: p.clockHours, seconds: p.clockSeconds === "show", date: p.clockDate });

/** The time at the top right of every page. Pressing it opens its settings. */
function Row() {
  const { preferences } = useTheme();
  const face = faceOf(preferences);
  const now = useNow(face.seconds ? 1000 : 60000);
  return (
    <div className="topline">
      <Link to="/settings" state={{ part: "Clock" }} className="clocks" title="Change the clock">
        {preferences.clocks.map(({ zone, name }, i) => {
          const date = dateIn(zone, now, face);
          return (
            <span key={i}>
              {name && <span>{name} </span>}
              {date && <span>{date} </span>}
              <time dateTime={new Date(now).toISOString()}>{timeIn(zone, now, face)}</time>
            </span>
          );
        })}
      </Link>
    </div>
  );
}

export function Clocks() {
  return useTheme().preferences.clock === "on" ? <Row /> : null;
}
