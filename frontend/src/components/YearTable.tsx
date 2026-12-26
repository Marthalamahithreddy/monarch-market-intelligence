import { Change } from "./Bits";

type Row = { year: number } & Record<string, number | null>;

/** What each line gained in every calendar year, the newest first. `names` maps the lines to their headings. */
export function YearTable({ years, names }: { years: Row[]; names: Record<string, string> }) {
  const lines = Object.entries(names);
  return (
    <>
      <div className="scroll">
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">Year</th>
              {lines.map(([key, name]) => (
                <th scope="col" key={key}>
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...years].reverse().map((y) => (
              <tr key={y.year}>
                <th scope="row">{y.year}</th>
                {lines.map(([key]) => (
                  <td key={key}>
                    <Change value={y[key]} digits={1} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="fine">The first and the last year can be only a part of a year.</p>
    </>
  );
}

/** As in "Holding lost money in 5 of 24 years. The rule did better in 4 of them." */
export function badYears(years: { rule: number | null; other: number | null }[], rule: string, other: string): string {
  const bad = years.filter((y) => (y.other ?? 0) < 0);
  if (!bad.length) return `${other} lost money in none of these ${years.length} years.`;
  const better = bad.filter((y) => (y.rule ?? 0) > y.other!).length;
  const good = years.length - bad.length;
  const ahead = years.filter((y) => (y.other ?? 0) >= 0 && (y.rule ?? 0) > y.other!).length;
  return `${other} lost money in ${bad.length} of these ${years.length} years, and ${rule} did better in ${better} of those. In the other ${good}, it did better in ${ahead}.`;
}
