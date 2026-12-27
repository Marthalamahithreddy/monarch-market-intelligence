import { DATA, ratios } from "../theme/engine";
import { update, useTheme } from "../theme/theme";
import { Choose, Setting, Switch } from "./Setting";

export function AccessibilitySettings() {
  const { preferences, look, mode } = useTheme();
  return (
    <section>
      <h2 data-part="Accessibility">Accessibility</h2>
      <Choose
        of="contrast"
        title="Contrast"
        hint="More makes quiet text, lines and borders stronger."
        options={{ system: "Follow my computer", standard: "Standard", more: "More" }}
      />
      <Switch
        title="Reduce motion"
        hint="Turns off all animation."
        on={preferences.motion === "none"}
        onChange={(on) => update({ motion: on ? "none" : "system" })}
      />
      <Switch
        title="Keyboard shortcuts"
        hint="Press ? on any page to see them. Turn them off if you dictate text, or press keys by accident. The search shortcut always works."
        on={preferences.keys === "on"}
        onChange={(on) => update({ keys: on ? "on" : "off" })}
      />
      <Choose
        of="data"
        title="Colours for falls and rises"
        hint="Orange and blue, and magenta and teal, are easier to tell apart if you are red-green colour blind. Every number also has a plus or minus sign."
        options={{ classic: DATA.classic.name, green: DATA.green.name, teal: DATA.teal.name }}
      />
      <div className="data-colours" role="img" aria-label={`From a large fall in ${DATA[look.data].falls} to a large rise in ${DATA[look.data].rises}`}>
        {["down3", "down2", "down1", "flat", "up1", "up2", "up3"].map((name) => (
          <i key={name} className={`tile ${name}`} />
        ))}
      </div>
      <Choose
        of="spacing"
        title="Text spacing"
        hint="Relaxed adds room between lines, words and letters."
        options={{ normal: "Normal", relaxed: "Relaxed" }}
      />
      <Choose
        of="letters"
        title="Letters"
        hint="Plain uses your computer's own font."
        options={{ standard: "MMI's", plain: "Plain" }}
      />
      <Setting title="Contrast check" hint={`Your colours in ${mode} mode. 4.5 or more is easy to read for most people.`} wide>
        <div className="scroll" tabIndex={0} role="region" aria-label="Contrast check">
          <table className="ledger narrow">
            <thead>
              <tr>
                <th scope="col">Where</th>
                <th scope="col">Contrast</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {ratios(look, mode).map((r) => (
                <tr key={r.name}>
                  <th scope="row">{r.name}</th>
                  <td>{r.ratio.toFixed(1)}</td>
                  <td>{r.ratio >= 7 ? "Excellent" : r.ratio >= r.needs ? "Good" : "Too low"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Setting>
    </section>
  );
}
