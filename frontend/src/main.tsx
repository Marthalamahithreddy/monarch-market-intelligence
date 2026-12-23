import "@fontsource-variable/commissioner/full.css";
import "./styles.css";
import { lazy, type ReactNode, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, HashRouter, Link, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Loading } from "./components/Bits";
import { Clocks } from "./components/Clocks";
import { SetupNote } from "./components/SetupNote";
import { Sidebar } from "./components/Sidebar";
import { SITE } from "./lib/api";
import { WatchProvider } from "./lib/watch";
import { useTheme } from "./theme/theme";
import { Market } from "./pages/Market";

// Pages other than the market load when first opened, because the chart code is large.
const Changes = lazy(() => import("./pages/Changes").then((m) => ({ default: m.Changes })));
const Company = lazy(() => import("./pages/Company").then((m) => ({ default: m.Company })));
const Compare = lazy(() => import("./pages/Compare").then((m) => ({ default: m.Compare })));
const Portfolio = lazy(() => import("./pages/Portfolio").then((m) => ({ default: m.Portfolio })));
const Practice = lazy(() => import("./pages/Practice").then((m) => ({ default: m.Practice })));
const Guide = lazy(() => import("./pages/Guide").then((m) => ({ default: m.Guide })));
const Name = lazy(() => import("./pages/Name").then((m) => ({ default: m.Name })));
const Settings = lazy(() => import("./settings/Settings").then((m) => ({ default: m.Settings })));
const Status = lazy(() => import("./pages/Status").then((m) => ({ default: m.Status })));
const Tester = lazy(() => import("./pages/Tester").then((m) => ({ default: m.Tester })));
const Watchlist = lazy(() => import("./pages/Watchlist").then((m) => ({ default: m.Watchlist })));

// The public website's own pages. The mode is named here again, so that the app is built without them.
const site =
  import.meta.env.MODE === "site"
    ? {
        Market: lazy(() => import("./site/SiteMarket").then((m) => ({ default: m.SiteMarket }))),
        Company: lazy(() => import("./site/SiteCompany").then((m) => ({ default: m.SiteCompany }))),
        GetApp: lazy(() => import("./site/GetApp").then((m) => ({ default: m.GetApp }))),
      }
    : null;
/** A page that only the app has. On the website, its address leads to how to get the app. */
const appOnly = (page: ReactNode) => (site ? <site.GetApp /> : page);

// A static host cannot answer addresses like /company/AAPL, so the website keeps the page after a #.
const Router = SITE ? HashRouter : BrowserRouter;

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

function App() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { start } = useTheme().preferences;
  useEffect(() => {
    // Only when the app is opened. After that, Market means the market page.
    if (!SITE && pathname === "/" && start !== "/" && firstOpen()) navigate(start, { replace: true });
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
        <div>
          {SITE ? (
            <p className="site-note">
              Delayed prices, real company accounts. <Link to="/get">Get the live app, free</Link>
            </p>
          ) : (
            <SetupNote />
          )}
          <Clocks />
          <main id="main" tabIndex={-1}>
            <Suspense fallback={<Loading>Loading.</Loading>}>
              <Routes>
                <Route path="/" element={site ? <site.Market /> : <Market />} />
                <Route path="/company/:symbol" element={site ? <site.Company /> : <Company />} />
                <Route path="/watchlist" element={appOnly(<Watchlist />)} />
                <Route path="/portfolio" element={appOnly(<Portfolio />)} />
                <Route path="/portfolio/practice" element={appOnly(<Practice />)} />
                <Route path="/changes" element={<Changes />} />
                <Route path="/changes/:symbol" element={<Changes />} />
                <Route path="/status" element={appOnly(<Status />)} />
                {site && <Route path="/get" element={<site.GetApp />} />}
                <Route path="/settings" element={<Settings />} />
                <Route path="/guide" element={<Guide />} />
                <Route path="/guide/:id" element={<Guide />} />
                <Route path="/name" element={<Name />} />
                <Route path="/compare" element={<Compare />} />
                <Route path="/test" element={appOnly(<Tester />)} />
                <Route
                  path="*"
                  element={
                    <p className="notice">
                      There is no page here. <Link to="/">Go to the market map</Link>
                    </p>
                  }
                />
              </Routes>
            </Suspense>
          </main>
          <footer>
            <span>Not investment advice. Prices can be delayed or wrong.</span>
            <Link to="/name">Why Monarch?</Link>
            {!SITE && <Link to="/status">Data status</Link>}
            <a href="https://www.tradingview.com/">Charts by TradingView</a>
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
