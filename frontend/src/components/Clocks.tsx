import { Link } from "react-router-dom";
import { useUnseen } from "../lib/alerts";
import { SITE } from "../lib/api";
import { dateIn, type Face, timeIn } from "../lib/clock";
import { useNow } from "../lib/now";
import type { Preferences } from "../theme/preferences";
import { useTheme } from "../theme/theme";
import { Icon } from "./Icons";

export const faceOf = (p: Preferences): Face => ({ hours: p.clockHours, seconds: p.clockSeconds === "show", date: p.clockDate });

/** The time. Pressing it opens its settings. */
function Row() {
  const { preferences } = useTheme();
  const face = faceOf(preferences);
  const now = useNow(face.seconds ? 1000 : 60000);
  return (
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
  );
}

function Bell() {
  const count = useUnseen();
  return (
    <Link to="/alerts" className="bell" title="Alerts" aria-label={count ? `Alerts, ${count} new` : "Alerts"}>
      <Icon name="bell" />
      {count > 0 && <span className="count">{count > 99 ? "99+" : count}</span>}
    </Link>
  );
}

/** The top right of every page: the clock, if it is on, and the notifications. The website has none. */
export function TopLine() {
  const { clock: shown, clocks } = useTheme().preferences;
  const clock = shown === "on";
  if (SITE && !clock) return null;
  // One clock with a short name leaves room for the name of the page beside it.
  const beside = !clock || (clocks.length === 1 && clocks[0].name.length <= 12);
  return (
    <div className={beside ? "topline beside" : "topline"}>
      {clock && <Row />}
      {!SITE && <Bell />}
    </div>
  );
}
