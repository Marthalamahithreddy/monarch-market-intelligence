/** A tiny line of recent prices. The number beside it says the same, so it is only for the eye. */
export function Spark({ prices }: { prices: number[] }) {
  if (prices.length < 2) return null;
  const [low, high] = [Math.min(...prices), Math.max(...prices)];
  const x = (i: number) => (i / (prices.length - 1)) * 72;
  const y = (v: number) => 2 + ((high - v) / (high - low || 1)) * 20;
  const line = prices.map((v, i) => `${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("L");
  return (
    <svg className={prices.at(-1)! < prices[0] ? "spark down" : "spark"} viewBox="0 0 72 24" width="72" height="24" aria-hidden="true">
      <line x1="0" x2="72" y1={y(prices[0])} y2={y(prices[0])} />
      <path d={`M${line}`} />
    </svg>
  );
}
