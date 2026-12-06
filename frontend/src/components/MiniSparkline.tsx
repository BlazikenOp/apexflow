interface MiniSparklineProps {
  seed: string;
  bullish: boolean;
  width?: number;
  height?: number;
}

export function MiniSparkline({
  seed,
  bullish,
  width = 56,
  height = 20,
}: MiniSparklineProps) {
  // Deterministic 8-point trajectory shaped by bullish/bearish bias
  let hash = 0;
  for (let i = 0; i < seed.length; i++) {
    hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  }

  const pts: number[] = [];
  for (let i = 0; i < 8; i++) {
    const wave = Math.sin((hash + i * 17) * 0.7) * 0.18;
    const trend = bullish ? i / 7 : 1 - i / 7;
    const val = Math.max(0.1, Math.min(0.92, trend * 0.72 + 0.14 + wave));
    pts.push(val);
  }

  const stepX = width / (pts.length - 1);
  const path = pts
    .map((p, idx) => {
      const x = (idx * stepX).toFixed(1);
      const y = (height - p * height).toFixed(1);
      return `${idx === 0 ? "M" : "L"}${x},${y}`;
    })
    .join(" ");

  const stroke = bullish ? "#10B981" : "#EF4444";

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <path
        d={path}
        stroke={stroke}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
