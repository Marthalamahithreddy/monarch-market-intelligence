import { useEffect, useState } from "react";

/** The time, renewed as each second or minute begins. It rests while the page is hidden. */
export function useNow(every: 1000 | 60000): number {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    let timer = 0;
    const tick = () => {
      clearTimeout(timer);
      const time = Date.now();
      setNow(time);
      if (!document.hidden) timer = window.setTimeout(tick, every - (time % every));
    };
    tick();
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [every]);
  return now;
}
