import { Link, NavLink, useNavigate } from "react-router-dom";
import { DEMO } from "../lib/api";
import { useWatchlist } from "../lib/watch";
import { switchMode, update, useTheme } from "../theme/theme";
import { Icon, Mark } from "./Icons";
import { Search } from "./Search";

const PAGES = [
  { to: "/", icon: "market", full: "Market", short: "Market" },
  { to: "/watchlist", icon: "watchlist", full: "Watchlist", short: "Watch" },
  { to: "/portfolio", icon: "portfolio", full: "Portfolio", short: "Portfolio" },
  { to: "/changes", icon: "changes", full: "What changed", short: "Changes" },
  { to: "/compare", icon: "compare", full: "Compare", short: "Compare" },
  { to: "/test", icon: "test", full: "Strategy tester", short: "Test" },
] as const;
const FINDABLE = [
  ...PAGES,
  ...(DEMO ? [] : [{ to: "/portfolio/practice", full: "Practice portfolio" }]),
  { to: "/settings", full: "Settings" },
  { to: "/name", full: "Why Monarch" },
];

/** Navigation and search. styles.css gives it its three shapes: names, icons only, and tabs on a phone. */
export function Sidebar() {
  const navigate = useNavigate();
  const { mode, preferences } = useTheme();
  const moving = useWatchlist().data?.stocks.filter((s) => s.big).length ?? 0;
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
          </NavLink>
        ))}
      </nav>
      <div className="rail-foot">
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
