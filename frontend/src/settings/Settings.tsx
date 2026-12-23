import { useEffect } from "react";
import { SectionBar } from "../components/SectionBar";
import { resetAll, useTheme } from "../theme/theme";
import { AccessibilitySettings } from "./AccessibilitySettings";
import { AppearanceSettings } from "./AppearanceSettings";
import { PersonalisationSettings } from "./PersonalisationSettings";
import { Setting } from "./Setting";

export function Settings() {
  const { kept } = useTheme();
  useEffect(() => {
    document.title = "Settings | MMI";
  }, []);
  return (
    <>
      <header className="page-head">
        <h1>Settings</h1>
        <p>
          {kept
            ? "Changes show at once and are kept in this browser."
            : "Your browser is blocking storage, so these changes last only until you close the page."}
        </p>
      </header>
      <SectionBar />
      <AppearanceSettings />
      <PersonalisationSettings />
      <AccessibilitySettings />
      <section>
        <Setting title="Reset every setting" hint="Your saved themes, watchlist and portfolio stay.">
          <button type="button" onClick={resetAll}>
            Reset everything
          </button>
        </Setting>
      </section>
    </>
  );
}
