import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { SectionBar } from "../components/SectionBar";
import { DEMO } from "../lib/api";
import { resetAll, useTheme } from "../theme/theme";
import { AccessibilitySettings } from "./AccessibilitySettings";
import { AppearanceSettings } from "./AppearanceSettings";
import { ClockSettings } from "./ClockSettings";
import { PersonalisationSettings } from "./PersonalisationSettings";
import { ReminderSettings } from "./ReminderSettings";
import { Setting } from "./Setting";

export function Settings() {
  const { kept } = useTheme();
  useEffect(() => {
    document.title = "Settings | MMI";
  }, []);
  const { state } = useLocation();
  useEffect(() => {
    if (!state?.part) return;
    // After the app has moved a newly opened page to its top.
    const frame = requestAnimationFrame(() => document.querySelector(`[data-part="${state.part}"]`)?.scrollIntoView());
    return () => cancelAnimationFrame(frame);
  }, [state]);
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
      <ClockSettings />
      <AccessibilitySettings />
      {!DEMO && <ReminderSettings />}
      <section>
        <Setting title="Reset every setting" hint="Your saved themes, watchlist, portfolio and reminders stay.">
          <button type="button" onClick={resetAll}>
            Reset everything
          </button>
        </Setting>
      </section>
    </>
  );
}
