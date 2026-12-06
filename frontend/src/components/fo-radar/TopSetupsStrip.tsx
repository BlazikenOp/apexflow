import { Flame, ShieldAlert, TrendingDown, TrendingUp } from "lucide-react";
import type { TopSetupItem } from "../../lib/api";
import { MiniSparkline } from "../MiniSparkline";

interface TopSetupsStripProps {
  setups: TopSetupItem[];
  selectedSymbol: string;
  onSelectSymbol: (symbol: string) => void;
  loading: boolean;
  hideHeader?: boolean;
}

function getCategoryMeta(
  category: TopSetupItem["category"],
  regimeScore: number
) {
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
        label: regimeScore < 35 ? "Pinning / Avoid" : "Choppy / Avoid",
        badgeClass: "bg-[#D97706] text-black",
        scoreColor: "text-[#F59E0B]",
        Icon: ShieldAlert,
      };
  }
}

export function TopSetupsStrip({
  setups,
  selectedSymbol,
  onSelectSymbol,
  loading,
  hideHeader = false,
}: TopSetupsStripProps) {
  if (loading) {
    return (
      <section aria-label="Top F&O Setups">
        {!hideHeader && (
          <div className="mb-2.5 flex items-center gap-2">
            <Flame className="h-3.5 w-3.5 text-[#F59E0B]" />
            <h2 className="text-[12px] font-semibold tracking-tight text-[#F5F5F5]">
              Top F&amp;O Setups
            </h2>
          </div>
        )}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((idx) => (
            <div
              key={idx}
              className="h-[116px] animate-pulse rounded-lg border border-[#1E2430] bg-[#0E1117] p-3.5"
            />
          ))}
        </div>
      </section>
    );
  }

  return (
    <section aria-label="Top F&O Setups">
      {!hideHeader && (
        <div className="mb-2.5 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Flame className="h-3.5 w-3.5 text-[#F59E0B]" />
            <h2 className="text-[12px] font-semibold tracking-tight text-[#F5F5F5]">
              Top F&amp;O Setups
            </h2>
            <span className="text-[11px] text-[#8A93A5]">
              Auto-picked from all F&amp;O stocks: top 2 Bullish, top 2 Bearish,
              and top 2 Choppy/Pinning by Regime Score.
            </span>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {setups.map((setup, idx) => {
          const isSelected = selectedSymbol === setup.symbol;
          const isUp = setup.spot_chg_pct >= 0;
          const meta = getCategoryMeta(setup.category, setup.regime_score);
          const CategoryIcon = meta.Icon;

          return (
            <button
              key={setup.symbol}
              type="button"
              onClick={() => onSelectSymbol(setup.symbol)}
              className={`pressable group flex cursor-pointer flex-col justify-between rounded-lg border p-3.5 text-left transition-colors duration-150 ${
                isSelected
                  ? "border-[#F5F5F5]/60 bg-[#171B24]"
                  : "border-[#1E2430] bg-[#0E1117] hover:border-[#2A3242] hover:bg-[#171B24]"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <span className="text-[11px] font-semibold tabular-nums text-[#8A93A5]">
                    #{idx + 1}
                  </span>
                  <span className="text-[13px] font-bold text-[#F5F5F5]">
                    {setup.symbol}
                  </span>
                  <span className="rounded bg-[#1C212B] px-1.5 py-0.5 text-[9px] font-semibold text-[#E5E7EB]">
                    {setup.exchange}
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
                    {setup.spot_price.toLocaleString("en-IN", {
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
                    {setup.spot_chg_pct.toFixed(2)}%
                  </span>
                </div>

                <div className="flex items-center gap-2.5">
                  <MiniSparkline
                    seed={setup.symbol}
                    bullish={setup.spot_chg_pct >= 0}
                    width={46}
                    height={16}
                  />
                  <div className="text-[11px] text-[#8A93A5]">
                    Regime{" "}
                    <span
                      className={`font-semibold tabular-nums ${meta.scoreColor}`}
                    >
                      {setup.regime_score}
                    </span>
                  </div>
                </div>
              </div>

              <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-[#1E2430] pt-2 text-[11px]">
                <span className="tabular-nums text-[#8A93A5]">
                  Walls{" "}
                  <span className="font-semibold text-[#10B981]">
                    {setup.put_wall.toLocaleString("en-IN")}
                  </span>
                  <span className="mx-1 text-[#8A93A5]">/</span>
                  <span className="font-semibold text-[#EF4444]">
                    {setup.call_wall.toLocaleString("en-IN")}
                  </span>
                </span>
                <span className="whitespace-nowrap text-[10px] font-medium text-[#8A93A5] group-hover:text-[#F5F5F5]">
                  Futures: {setup.oi_buildup}
                </span>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
