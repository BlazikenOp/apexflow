export function formatCompactOI(val: number): string {
  const abs = Math.abs(val);
  const sign = val < 0 ? "-" : "";
  if (abs >= 1_00_00_000) return `${sign}${(abs / 1_00_00_000).toFixed(2)}Cr`;
  if (abs >= 1_00_000) return `${sign}${(abs / 1_00_000).toFixed(2)}L`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${Math.round(val)}`;
}

export function formatSignedOI(val: number): string {
  const formatted = formatCompactOI(Math.abs(val));
  if (val > 0) return `+${formatted}`;
  if (val < 0) return `-${formatted}`;
  return "0";
}

export interface PcrMeta {
  label: string;
  textClass: string;
  badgeClass: string;
}

export function getPcrMeta(pcr: number, backendMeaning?: string): PcrMeta {
  if (pcr > 1.5) {
    return {
      label: backendMeaning || "Overbought (Very Bullish)",
      textClass: "text-[#10B981]",
      badgeClass: "border-[#10B981]/50 bg-[#0B1A13] text-[#34D399]",
    };
  }
  if (pcr >= 1.2) {
    return {
      label: backendMeaning || "Bullish (Strong Put Support)",
      textClass: "text-[#10B981]",
      badgeClass: "border-[#16A34A]/50 bg-[#0B1A13] text-[#10B981]",
    };
  }
  if (pcr >= 0.85) {
    return {
      label: backendMeaning || "Neutral (Balanced)",
      textClass: "text-[#F59E0B]",
      badgeClass: "border-[#D97706]/50 bg-[#1B1408] text-[#F59E0B]",
    };
  }
  if (pcr >= 0.6) {
    return {
      label: backendMeaning || "Bearish (Call-Heavy Resistance)",
      textClass: "text-[#EF4444]",
      badgeClass: "border-[#DC2626]/50 bg-[#1A0D10] text-[#EF4444]",
    };
  }
  return {
    label: backendMeaning || "Oversold (Heavy Call Writing)",
    textClass: "text-[#EF4444]",
    badgeClass: "border-[#EF4444]/60 bg-[#220B10] text-[#FCA5A5]",
  };
}
