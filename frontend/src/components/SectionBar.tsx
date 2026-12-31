import { useEffect, useRef, useState } from "react";
import { calm, useTheme } from "../theme/theme";

type Part = { label: string; top: boolean; heading: HTMLElement };
const LINE = 150; // a heading counts as reached once it is this close to the top

const same = (a: Part[], b: Part[]) => a.length === b.length && a.every((p, i) => p.heading === b[i].heading);

/** Shows where you are on a long page. It lists every heading that has a `data-part` label. */
export function SectionBar() {
  const [parts, setParts] = useState<Part[]>([]);
  const [active, setActive] = useState(0);
  const { version } = useTheme(); // the text size can change under the marker
  const bar = useRef<HTMLDivElement>(null);
  const marker = useRef<HTMLSpanElement>(null);
  const picked = useRef(false); // stops the scroll that follows a press from moving the marker

  useEffect(() => {
    const main = document.getElementById("main")!;
    const read = () => {
      // What is put away has no tab of its own, even while it is open.
      const headings = [...main.querySelectorAll<HTMLElement>("[data-part]")].filter((h) => !h.closest(".was-away"));
      const found = headings.map((heading) => ({
        label: heading.dataset.part!,
        top: heading.tagName !== "H3",
        heading,
      }));
      setParts((old) => (same(old, found) ? old : found));
    };
    read();
    const observer = new MutationObserver(read); // parts of the page load at different times
    observer.observe(main, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let frame = 0;
    const place = () => {
      frame = 0;
      if (picked.current) return;
      const atEnd = innerHeight + scrollY >= document.documentElement.scrollHeight - 4 && scrollY > 0;
      const reached = parts.findLastIndex((p) => p.heading.getBoundingClientRect().top <= LINE);
      setActive(atEnd ? parts.length - 1 : Math.max(0, reached));
    };
    const onScroll = () => {
      frame ||= requestAnimationFrame(place);
    };
    const release = () => {
      picked.current = false;
    };
    place();
    addEventListener("scroll", onScroll, { passive: true });
    for (const kind of ["wheel", "touchmove", "keydown"] as const) addEventListener(kind, release, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      removeEventListener("scroll", onScroll);
      for (const kind of ["wheel", "touchmove", "keydown"] as const) removeEventListener(kind, release);
    };
  }, [parts]);

  useEffect(() => {
    const button = bar.current?.querySelectorAll("button")[active];
    if (!button || !bar.current || !marker.current) return;
    marker.current.style.transform = `translateX(${button.offsetLeft}px) scaleX(${button.offsetWidth})`;
    const { scrollLeft, clientWidth } = bar.current;
    const hidden = button.offsetLeft < scrollLeft || button.offsetLeft + button.offsetWidth > scrollLeft + clientWidth;
    if (hidden) bar.current.scrollTo({ left: button.offsetLeft - 24, behavior: calm() ? "auto" : "smooth" });
  }, [active, parts, version]);

  if (parts.length < 3) return null;
  return (
    <nav className="section-bar" aria-label="On this page" ref={bar}>
      {parts.map((p, i) => (
        <button
          key={i}
          type="button"
          className={p.top ? "top" : undefined}
          aria-current={i === active ? "location" : undefined}
          onClick={() => {
            picked.current = true;
            setActive(i);
            p.heading.scrollIntoView({ behavior: calm() ? "auto" : "smooth", block: "start" });
          }}
        >
          {p.label}
        </button>
      ))}
      <span className="marker" ref={marker} aria-hidden="true" />
    </nav>
  );
}
