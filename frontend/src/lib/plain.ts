/**
 * MMI shows no long dashes. Its own words have none, but filings, headlines and names from elsewhere do.
 * Everything that comes in passes through here, so a comma, a colon or a hyphen takes their place.
 * They are written as codes, because a test looks for the signs themselves in all other files.
 */
const ANY = /[\u2012-\u2015\u2E3A\u2E3B]/;
const LONG = "[\\u2012-\\u2015\\u2E3A\\u2E3B]";
const SPACE = "[^\\S\\n]*";
const rule = (pattern: string) => new RegExp(pattern, "gmu");

const STEPS: [RegExp, string][] = [
  // A line of dashes is decoration
  [rule(`${LONG}{3,}`), ""],
  // Alone, or several in a row with spaces between them, they are empty cells of a table
  [rule(`(?<=^|\\s)${LONG}(?=\\s+${LONG}(?:\\s|$))|(?<=(?:^|\\s)${LONG}\\s+)${LONG}(?=\\s|$)`), "-"],
  // 2024 to 2026
  [rule(`(?<=\\d%?)${LONG}(?=[$\\d])|(?<=\\b(?:19|20)\\d\\d) ${LONG} (?=(?:19|20)\\d\\d\\b)`), "-"],
  // Minus 5%
  [rule(`(?<=^|[\\s(])[\\u2012\\u2013](?=[$\\d])`), "\u2212"],
  // New York-based
  [rule("(?<=[\\p{L}\\d)])[\\u2012\\u2013](?=[\\p{L}\\d(])"), "-"],
  // At the start or the end of a line or of a quote, and next to other punctuation, nothing is needed
  [rule(`(?<=^|[("\u201C\u2018\\[])${SPACE}${LONG}+${SPACE}`), ""],
  [rule(`${SPACE}${LONG}+${SPACE}(?=$|[)"\u201D\\],.;:!?])`), ""],
  [rule(`(?<=[,.;:!?\u2022])${SPACE}${LONG}+${SPACE}`), " "],
  // "Risk Factors and —Legal" names a part of a report
  [rule(`(?<=\\s)${LONG}+(?=\\p{Lu})`), ""],
  // A name or a new sentence follows a colon, and anything else a comma
  [rule(`${SPACE}${LONG}+${SPACE}(?=\\p{Lu})`), ": "],
  [rule(`${SPACE}${LONG}+${SPACE}`), ", "],
];

export function plainText(text: string): string {
  if (!ANY.test(text)) return text;
  if (new RegExp(`^${LONG}$`, "u").test(text.trim())) return "-";
  return STEPS.reduce((t, [find, put]) => t.replace(find, put), text);
}

/** A passage is cut into pieces where the words changed, and a cut can fall right before or after a dash. */
function plainPieces(pieces: [string, boolean][]): [string, boolean][] {
  const out: [string, boolean][] = [];
  for (const [text, changed] of pieces) {
    const before = out.at(-1);
    if (before && new RegExp(`^${LONG}+(?!\\s+${LONG})`, "u").test(text) && /[\p{L}\d)]$/u.test(before[0])) {
      before[0] += new RegExp(`^${LONG}+\\s*\\p{Lu}`, "u").test(text) ? ":" : ",";
    }
    const words = new RegExp(`^${LONG}+$`, "u").test(text) && /[,:]$/.test(before?.[0] ?? "") ? "" : plainText(text);
    const goesOn = new RegExp(`[^\\s]${SPACE}${LONG}+$`, "u").test(text) && /[\p{L}\d)]$/u.test(words);
    if (words) out.push([goesOn ? `${words},` : words, changed]);
  }
  return out;
}

function clean(value: unknown, key = ""): unknown {
  if (typeof value === "string") return plainText(value);
  if (Array.isArray(value)) return key === "pieces" ? plainPieces(value) : value.map((v) => clean(v));
  if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, clean(v, k)]));
  return value;
}

/** Reads JSON, and only takes the time to look through it when there is a long dash in it. */
export function readPlain(json: string): unknown {
  const value = JSON.parse(json);
  return ANY.test(json) || /\\u201[2-5]|\\u2e3[ab]/i.test(json) ? clean(value) : value;
}
