import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { SectionBar } from "../components/SectionBar";
import { SITE } from "../lib/api";
import { resetAll, useTheme } from "../theme/theme";
import { AccessibilitySettings } from "./AccessibilitySettings";
import { AppearanceSettings } from "./AppearanceSettings";
import { BackupSettings } from "./BackupSettings";
import { ClockSettings } from "./ClockSettings";
import { PersonalisationSettings } from "./PersonalisationSettings";
import { PrivacySettings } from "./PrivacySettings";
import { ReminderSettings } from "./ReminderSettings";
import { SecSettings } from "./SecSettings";
import { Setting } from "./Setting";
import { SpaceSettings } from "./SpaceSettings";
import { UpdateSettings } from "./UpdateSettings";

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
  // Whoever comes from the setup note came for this one.
  const first = !SITE && state?.part === "SEC filings" ? <SecSettings /> : null;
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
      {first}
      <AppearanceSettings />
      <PersonalisationSettings />
      <ClockSettings />
      <AccessibilitySettings />
      {!SITE && <ReminderSettings />}
      {!SITE && !first && <SecSettings />}
      {!SITE && <BackupSettings />}
      {!SITE && <SpaceSettings />}
      {!SITE && <UpdateSettings />}
      {!SITE && <PrivacySettings />}
      <section>
        <Setting title="Reset every setting" hint={SITE ? "Your saved themes stay." : "Your saved themes, watchlist, portfolio and reminders stay."}>
          <button type="button" onClick={resetAll}>
            Reset everything
          </button>
        </Setting>
      </section>
    </>
  );
}
