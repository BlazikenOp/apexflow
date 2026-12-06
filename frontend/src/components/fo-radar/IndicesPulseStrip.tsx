import { ShieldAlert, TrendingDown, TrendingUp } from "lucide-react";
import type { IndexPulseItem } from "../../lib/api";
import { MiniSparkline } from "../MiniSparkline";

interface IndicesPulseStripProps {
  indices: IndexPulseItem[];
  selectedSymbol: string;
  onSelectSymbol: (symbol: string) => void;
  loading: boolean;
}

function getCategoryMeta(category: IndexPulseItem["category"]) {
  switch (category) {
    case "BULLISH":
      return {
        label: "Strong Bullish",
        badgeClass: "bg-[#16A34A] text-white",
        scoreColor: "text-[#10B981]",
        Icon: TrendingUp,
      };
    case "BEARISH":
      return {
        label: "Strong Bearish",
        badgeClass: "bg-[#DC2626] text-white",
        scoreColor: "text-[#EF4444]",
        Icon: TrendingDown,
      };
    case "CHOPPY":
      return {
        label: "Choppy / Range",
        badgeClass: "bg-[#D97706] text-black",
        scoreColor: "text-[#F59E0B]",
        Icon: ShieldAlert,
      };
  }
}

export function IndicesPulseStrip({
  indices,
  selectedSymbol,
  onSelectSymbol,
  loading,
}: IndicesPulseStripProps) {
  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {Array.from({ length: 6 }).map((_, idx) => (
          <div
            key={idx}
            className="h-[116px] animate-pulse rounded-lg border border-[#1E2430] bg-[#0E1117]"
          />
        ))}
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
      {indices.map((item) => {
        const isSelected = selectedSymbol === item.symbol;
        const isUp = item.spot_chg_pct >= 0;
        const meta = getCategoryMeta(item.category);
        const CategoryIcon = meta.Icon;

        return (
          <button
            key={item.symbol}
            type="button"
            onClick={() => onSelectSymbol(item.symbol)}
            className={`pressable group flex cursor-pointer flex-col justify-between rounded-lg border p-3.5 text-left transition-colors duration-150 ${
              isSelected
                ? "border-[#F5F5F5]/60 bg-[#171B24]"
                : "border-[#1E2430] bg-[#0E1117] hover:border-[#2A3242] hover:bg-[#171B24]"
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <span className="text-[13px] font-bold text-[#F5F5F5]">
                  {item.symbol}
                </span>
                <span className="rounded bg-[#1C212B] px-1.5 py-0.5 text-[9px] font-semibold text-[#E5E7EB]">
                  {item.exchange}
                </span>
              </div>

              <span
                className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10px] font-bold ${meta.badgeClass}`}
              >
                <CategoryIcon className="h-3 w-3" />
                {meta.label}
              </span>
            </div>

            <div className="mt-2.5 flex items-center justify-between gap-2">
              <div className="flex items-baseline gap-1.5 tabular-nums text-[12px]">
                <span className="font-semibold text-[#F5F5F5]">
                  {item.spot_price.toLocaleString("en-IN", {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}
                </span>
                <span
                  className={`text-[11px] font-semibold ${
                    isUp ? "text-[#10B981]" : "text-[#EF4444]"
                  }`}
                >
                  {isUp ? "+" : ""}
                  {item.spot_chg_pct.toFixed(2)}%
                </span>
              </div>

              <div className="flex items-center gap-2.5">
                <MiniSparkline
                  seed={item.symbol}
                  bullish={item.spot_chg_pct >= 0}
                  width={46}
                  height={16}
                />
                <div className="text-[11px] text-[#8A93A5]">
                  Regime{" "}
                  <span
                    className={`font-semibold tabular-nums ${meta.scoreColor}`}
                  >
                    {item.regime_score}
                  </span>
                </div>
              </div>
            </div>

            <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-[#1E2430] pt-2 text-[11px]">
              <span className="tabular-nums text-[#8A93A5]">
                Walls{" "}
                <span className="font-semibold text-[#10B981]">
                  {item.put_wall.toLocaleString("en-IN")}
                </span>
                <span className="mx-1 text-[#8A93A5]">/</span>
                <span className="font-semibold text-[#EF4444]">
                  {item.call_wall.toLocaleString("en-IN")}
                </span>
              </span>
              <span className="whitespace-nowrap text-[10px] font-medium text-[#8A93A5] group-hover:text-[#F5F5F5]">
                Futures: {item.oi_buildup}
              </span>
            </div>
          </button>
        );
      })}
    </div>
  );
}
