/** Times for the clock at the top of the page. It never touches prices: those are always stamped with New York time. */

/** `zone` is a name such as America/New_York, or "local" for the time on this computer. */
export type Clock = { zone: string; name: string };
export type Face = { hours: "system" | "12-hour" | "24-hour"; seconds: boolean; date: "none" | "weekday" | "full" };

export const LOCAL: Clock = { zone: "local", name: "Your time" };
export const MOST_CLOCKS = 4;
export const LONGEST_NAME = 24;

const zoneOf = (zone: string) => (zone === "local" ? undefined : zone);

export function isZone(zone: unknown): zone is string {
  if (typeof zone !== "string" || !zone) return false;
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: zoneOf(zone) });
    return true;
  } catch {
    return false;
  }
}

/** Keeps only clocks this browser can show. */
export function cleanClocks(saved: unknown): Clock[] {
  const clocks = (Array.isArray(saved) ? saved : [])
    .filter((c) => typeof c?.name === "string" && isZone(c.zone))
    .slice(0, MOST_CLOCKS)
    .map((c) => ({ zone: c.zone, name: c.name.slice(0, LONGEST_NAME) }));
  return clocks.length ? clocks : [LOCAL];
}

const uses12 = () => new Intl.DateTimeFormat(undefined, { hour: "numeric" }).resolvedOptions().hour12 ?? true;

export function timeIn(zone: string, now: number, { hours, seconds }: Face): string {
  const twelve = hours === "system" ? uses12() : hours === "12-hour";
  return new Date(now).toLocaleTimeString("en-US", {
    timeZone: zoneOf(zone),
    hour: twelve ? "numeric" : "2-digit",
    minute: "2-digit",
    second: seconds ? "2-digit" : undefined,
    hourCycle: twelve ? "h12" : "h23",
  });
}

/** What the clock there reads, as if it were UTC, so that two places can be subtracted. */
function reading(zone: string, now: number): number {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: zoneOf(zone),
    hourCycle: "h23",
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    minute: "numeric",
  }).formatToParts(now);
  const get = (type: string) => Number(parts.find((p) => p.type === type)!.value);
  return Date.UTC(get("year"), get("month") - 1, get("day"), get("hour"), get("minute"));
}

/** The date there. Without a date, it still says when the place is a day ahead or behind. */
export function dateIn(zone: string, now: number, { date }: Face): string {
  if (date !== "none") {
    return new Date(now).toLocaleDateString("en-US", {
      timeZone: zoneOf(zone),
      weekday: "short",
      ...(date === "full" ? { month: "short", day: "numeric" } : {}),
    });
  }
  const days = Math.floor(reading(zone, now) / 864e5) - Math.floor(reading("local", now) / 864e5);
  return days > 0 ? "tomorrow" : days < 0 ? "yesterday" : "";
}

/** 3 hours behind you */
export function gap(zone: string, now: number): string {
  const minutes = (reading(zone, now) - reading("local", now)) / 6e4;
  if (!minutes) return "same time as you";
  const [h, m] = [Math.floor(Math.abs(minutes) / 60), Math.abs(minutes) % 60];
  const text = [h && `${h} ${h === 1 ? "hour" : "hours"}`, m && `${m} minutes`].filter(Boolean).join(" ");
  return `${text} ${minutes > 0 ? "ahead of" : "behind"} you`;
}

/** Pacific Time */
export function zoneName(zone: string): string {
  const name = (style: "longGeneric" | "long") =>
    new Intl.DateTimeFormat("en-US", { timeZone: zoneOf(zone), timeZoneName: style })
      .formatToParts()
      .find((p) => p.type === "timeZoneName")!.value;
  try {
    return name("longGeneric");
  } catch {
    return name("long"); // older browsers
  }
}
