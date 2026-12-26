import { Link, NavLink, useNavigate } from "react-router-dom";
import { ENTRIES } from "../guide/content";
import { SITE } from "../lib/api";
import { useRulesWaiting } from "../lib/rules";
import { useWatchlist } from "../lib/watch";
import { switchMode, update, useTheme } from "../theme/theme";
import { Icon, Mark } from "./Icons";
import { Search } from "./Search";

const APP_PAGES = [
  { to: "/", icon: "market", full: "Market", short: "Market" },
  { to: "/watchlist", icon: "watchlist", full: "Watchlist", short: "Watch" },
  { to: "/portfolio", icon: "portfolio", full: "Portfolio", short: "Portfolio" },
  { to: "/compare", icon: "compare", full: "Compare", short: "Compare" },
  { to: "/practice", icon: "test", full: "Practice", short: "Practice" },
] as const;
/** In the app, Watchlist, Portfolio and each company lead to it. The website has no lists to lead from. */
const CHANGES = { to: "/changes", icon: "changes", full: "What changed", short: "Changes" } as const;
const SITE_PAGES = [
  APP_PAGES[0],
  CHANGES,
  ...APP_PAGES.filter((p) => p.to === "/compare"),
  { to: "/get", icon: "get", full: "Get the live app", short: "Get app" },
] as const;
const PAGES = SITE ? SITE_PAGES : APP_PAGES;
const FINDABLE = [
  ...PAGES,
  ...(SITE ? [] : [{ to: "/practice/test", full: "Test an idea" }, { to: "/practice/mix", full: "Test a mix" }, { to: "/practice/rules", full: "Your rules" }, { to: "/portfolio/year", full: "Your year" }, { to: "/portfolio?view=goals", full: "Your goals" }, { to: "/portfolio?view=goals#lasting", full: "Will your money last?" }, { to: "/alerts", full: "Alerts" }, CHANGES]),
  { to: "/settings", full: "Settings" },
  { to: "/guide", full: "Guide" },
  { to: "/name", full: "Why Monarch" },
];
const EXPLAINED = ENTRIES.map((e) => ({ to: `/guide/${e.id}`, full: e.title, words: e.words }));

/** Navigation and search. styles.css gives it its three shapes: names, icons only, and tabs on a phone. */
export function Sidebar() {
  const navigate = useNavigate();
  const { mode, preferences } = useTheme();
  const moving = useWatchlist().data?.stocks.filter((s) => s.big).length ?? 0;
  const asking = useRulesWaiting();
  const folded = preferences.sidebar === "icons";
  const other = mode === "dark" ? "Light mode" : "Dark mode";
  const fold = folded ? "Expand sidebar" : "Collapse sidebar";
  return (
    <div className="rail">
      <Link to="/" className="brand flare" aria-label="Monarch Market Intelligence, home">
        <Mark />
        <span>Monarch Market Intelligence</span>
      </Link>
      <Search
        label="Find a company"
        placeholder="Find a company"
        pages={FINDABLE}
        guide={EXPLAINED}
        onPick={(s) => navigate(`/company/${s}`)}
        onPage={navigate}
      />
      <nav aria-label="Main">
        {PAGES.map(({ to, icon, full, short }) => (
          <NavLink key={to} to={to} end={to === "/"} className="item" data-tip={full}>
            <Icon name={icon} />
            <span className="full">{full}</span>
            <span className="short">{short}</span>
            {icon === "watchlist" && moving > 0 && (
              <span className="count">
                {moving}
                <span className="hidden"> with a big move</span>
              </span>
            )}
            {to === "/practice" && asking > 0 && (
              <span className="count">
                {asking}
                <span className="hidden"> {asking === 1 ? "rule wants" : "rules want"} an answer</span>
              </span>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="rail-foot">
        <NavLink to="/guide" className="item" data-tip="Guide" aria-label="Guide">
          <Icon name="guide" />
          <span className="full">Guide</span>
        </NavLink>
        <NavLink to="/settings" className="item" data-tip="Settings" aria-label="Settings">
          <Icon name="settings" />
          <span className="full">Settings</span>
        </NavLink>
        <button type="button" className="item" data-tip={other} aria-label={other} onClick={(e) => switchMode(e.currentTarget)}>
          <Icon name={mode === "dark" ? "light" : "dark"} />
          <span className="full">{other}</span>
        </button>
        <button
          type="button"
          className="item fold"
          data-tip={fold}
          aria-label={fold}
          aria-expanded={!folded}
          onClick={() => update({ sidebar: folded ? "full" : "icons" })}
        >
          <Icon name="fold" />
          <span className="full">Collapse</span>
        </button>
      </div>
    </div>
  );
}
