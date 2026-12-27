import "@fontsource-variable/commissioner/full.css";
import "./styles.css";
import { lazy, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, HashRouter, Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Loading } from "./components/Bits";
import { TopLine } from "./components/Clocks";
import { NewVersion } from "./components/NewVersion";
import { SetupNote } from "./components/SetupNote";
import { Keys } from "./components/Keys";
import { Sidebar } from "./components/Sidebar";
import { WatchProvider } from "./lib/watch";
import { useTheme } from "./theme/theme";
import { Market } from "./pages/Market";

// The mode is named here again, so that each build leaves out the other one's pages.
const site = import.meta.env.MODE === "site";
const None = () => null;
const GetApp = site ? lazy(() => import("./site/GetApp").then((m) => ({ default: m.GetApp }))) : None;

// Pages other than the market load when first opened, because the chart code is large.
const SiteMarket = site ? lazy(() => import("./site/SiteMarket").then((m) => ({ default: m.SiteMarket }))) : None;
const Company = site
  ? lazy(() => import("./site/SiteCompany").then((m) => ({ default: m.SiteCompany })))
  : lazy(() => import("./pages/Company").then((m) => ({ default: m.Company })));
const Changes = lazy(() => import("./pages/Changes").then((m) => ({ default: m.Changes })));
const Compare = lazy(() => import("./pages/Compare").then((m) => ({ default: m.Compare })));
const Guide = lazy(() => import("./pages/Guide").then((m) => ({ default: m.Guide })));
const Name = lazy(() => import("./pages/Name").then((m) => ({ default: m.Name })));
const Settings = lazy(() => import("./settings/Settings").then((m) => ({ default: m.Settings })));
// On the website, these addresses lead to how to get the app.
const Alerts = site ? GetApp : lazy(() => import("./pages/Alerts").then((m) => ({ default: m.Alerts })));
const Portfolio = site ? GetApp : lazy(() => import("./pages/Portfolio").then((m) => ({ default: m.Portfolio })));
const Practice = site ? GetApp : lazy(() => import("./pages/Practice").then((m) => ({ default: m.Practice })));
const Mix = site ? GetApp : lazy(() => import("./pages/Mix").then((m) => ({ default: m.Mix })));
const Replay = site ? GetApp : lazy(() => import("./pages/Replay").then((m) => ({ default: m.Replay })));
const Rules = site ? GetApp : lazy(() => import("./pages/Rules").then((m) => ({ default: m.Rules })));
const Status = site ? GetApp : lazy(() => import("./pages/Status").then((m) => ({ default: m.Status })));
const Tester = site ? GetApp : lazy(() => import("./pages/Tester").then((m) => ({ default: m.Tester })));
const Watchlist = site ? GetApp : lazy(() => import("./pages/Watchlist").then((m) => ({ default: m.Watchlist })));

// A static host cannot answer addresses like /company/AAPL, so the website keeps the page after a #.
const Router = site ? HashRouter : BrowserRouter;

const Privacy = site ? lazy(() => import("./site/Legal").then((m) => ({ default: m.Privacy }))) : None;
const Terms = site ? lazy(() => import("./site/Legal").then((m) => ({ default: m.Terms }))) : None;

/** True once per tab. */
function firstOpen(): boolean {
  try {
    const first = !sessionStorage.getItem("mmi-open");
    sessionStorage.setItem("mmi-open", "yes");
    return first;
  } catch {
    return false;
  }
}

/** An old address, with the stock or the test it asked for. */
function Moved({ to }: { to: string }) {
  return <Navigate to={to + useLocation().search} replace />;
}

function NoPage() {
  useEffect(() => {
    document.title = "Page not found | MMI";
  }, []);
  return (
    <header className="page-head">
      <h1>There is no page here</h1>
      <p>
        The address may be mistyped, or the page may have moved. <Link to="/">Go to the market map</Link>
      </p>
    </header>
  );
}

function App() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { start } = useTheme().preferences;
  useEffect(() => {
    // Only when the app is opened. After that, Market means the market page.
    if (!site && pathname === "/" && start !== "/" && firstOpen()) navigate(start, { replace: true });
  }, []);
  useEffect(() => {
    // Braces matter: newer browsers return a promise here, which React would call as a cleanup.
    window.scrollTo(0, 0);
  }, [pathname]);
  return (
    <>
      <a
        className="skip"
        href="#main"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("main")?.focus();
        }}
      >
        Skip to content
      </a>
      <div className="shell">
        <Sidebar />
        <Keys />
        <div>
          {site ? (
            <p className="site-note">
              Real company accounts, no share prices. <Link to="/get">Get the live app, free</Link>
            </p>
          ) : (
            <>
              <NewVersion />
              <SetupNote />
            </>
          )}
          <TopLine />
          <main id="main" tabIndex={-1}>
            <Suspense fallback={<Loading>Loading.</Loading>}>
              <Routes>
                <Route path="/" element={site ? <SiteMarket /> : <Market />} />
                <Route path="/company/:symbol" element={<Company />} />
                <Route path="/watchlist" element={<Watchlist />} />
                <Route path="/alerts" element={<Alerts />} />
                <Route path="/portfolio" element={<Portfolio />} />
                <Route path="/portfolio/year" element={<Portfolio />} />
                <Route path="/practice" element={<Practice />} />
                <Route path="/practice/rules" element={<Rules />} />
                <Route path="/practice/test" element={<Tester />} />
                <Route path="/practice/replay" element={<Replay />} />
                <Route path="/practice/mix" element={<Mix />} />
                {/* Their addresses until v1.6, for bookmarks. */}
                <Route path="/portfolio/practice" element={<Moved to="/practice" />} />
                <Route path="/changes" element={<Changes />} />
                <Route path="/changes/:symbol" element={<Changes />} />
                <Route path="/status" element={<Status />} />
                {site && <Route path="/get" element={<GetApp />} />}
                {site && <Route path="/privacy" element={<Privacy />} />}
                {site && <Route path="/terms" element={<Terms />} />}
                <Route path="/settings" element={<Settings />} />
                <Route path="/guide" element={<Guide />} />
                <Route path="/guide/:id" element={<Guide />} />
                <Route path="/name" element={<Name />} />
                <Route path="/compare" element={<Compare />} />
                <Route path="/test" element={<Moved to="/practice/test" />} />
                <Route
                  path="*"
                  element={<NoPage />}
                />
              </Routes>
            </Suspense>
          </main>
          <footer>
            <span>Not investment advice. {site ? "Figures can be wrong or out of date." : "Prices can be delayed or wrong."}</span>
            <Link to="/name">Why Monarch?</Link>
            {site && <Link to="/privacy">Privacy</Link>}
            {site && <Link to="/terms">Terms</Link>}
            {!site && <Link to="/status">Data status</Link>}
            {!site && <a href="https://www.tradingview.com/">Charts by TradingView</a>}
          </footer>
        </div>
      </div>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Router>
      <WatchProvider>
        <App />
      </WatchProvider>
    </Router>
  </StrictMode>,
);
