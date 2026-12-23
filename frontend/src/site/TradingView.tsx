import { useEffect, useRef, useState } from "react";
import { useTheme } from "../theme/theme";

const HOST = "https://s3.tradingview.com/external-embedding/embed-widget-";

/**
 * One of TradingView's free widgets, as their documentation says to add it. It loads from their servers. Their prices are
 * never live here, so `when` says how old they are. The link below it has to stay: it is a condition of using them.
 */
export function TradingView({
  kind,
  options,
  height,
  link,
  label,
  when,
}: {
  kind: "stock-heatmap" | "symbol-overview";
  options: Record<string, unknown>;
  height: string;
  link: string;
  label: string;
  when: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const { mode } = useTheme();
  const settings = JSON.stringify({ ...options, colorTheme: mode, isTransparent: true, locale: "en", width: "100%", height: "100%" });

  useEffect(() => {
    setFailed(false);
    // Waiting a moment means a page that is left at once never starts a widget it has no place for.
    const timer = setTimeout(() => {
      // Its script sets the size of its own container, so that one stands inside a box with the height we want.
      const container = document.createElement("div");
      container.className = "tradingview-widget-container";
      const place = document.createElement("div");
      place.className = "tradingview-widget-container__widget";
      const script = document.createElement("script");
      script.src = `${HOST}${kind}.js`;
      script.async = true;
      script.textContent = settings;
      script.onerror = () => setFailed(true);
      container.append(place, script);
      box.current?.replaceChildren(container);
    });
    return () => {
      clearTimeout(timer);
      box.current?.replaceChildren();
    };
  }, [kind, settings]);

  return (
    <figure className="tradingview" aria-label={label}>
      {failed && (
        <p className="notice">TradingView's chart did not load. A blocker in your browser may have stopped it. The link below opens it there.</p>
      )}
      <div ref={box} style={{ height: failed ? 0 : height }} />
      <figcaption className="fine">
        <a href={link} rel="noopener nofollow" target="_blank">
          {label} by TradingView
        </a>
        , {when}
      </figcaption>
    </figure>
  );
}
