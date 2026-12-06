import { useEffect } from "react";
import { createPortal } from "react-dom";
import { TrendingDown, TrendingUp, X } from "lucide-react";

interface HeatmapGuideModalProps {
  open: boolean;
  onClose: () => void;
  minPriceChgPct?: number;
  minOiChgPct?: number;
}

export function HeatmapGuideModal({
  open,
  onClose,
  minPriceChgPct = 0.5,
  minOiChgPct = 2.0,
}: HeatmapGuideModalProps) {
  useEffect(() => {
    if (!open) return;

    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, onClose]);

  if (!open) return null;

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="heatmap-guide-title"
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-lg border border-[#1E2430] bg-[#0E1117] shadow-[0_24px_60px_rgba(0,0,0,0.92)]"
        style={{
          animation: "panelEnter 180ms cubic-bezier(0.23, 1, 0.32, 1) both",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#1E2430] px-5 py-4">
          <div>
            <h3
              id="heatmap-guide-title"
              className="text-[15px] font-semibold tracking-tight text-[#F5F5F5]"
            >
              How to read the F&amp;O Market Heatmap
            </h3>
            <p className="mt-0.5 text-[12px] text-[#8A93A5]">
              Spot sector-wide Futures OI actions, liquidity leaders, and cheap vs. expensive option setups.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close heatmap guide"
            className="pressable cursor-pointer rounded p-1.5 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="space-y-4 p-5">
          {/* Section 1: OI Actions */}
          <div>
            <h4 className="mb-2.5 text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
              1. OI Actions (Futures Price + Futures OI)
            </h4>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {/* Bullish */}
              <div className="rounded-md border border-[#10B981]/30 bg-black p-3.5">
                <div className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#10B981]">
                  <TrendingUp className="h-3.5 w-3.5" />
                  <span>Bullish OI Actions</span>
                </div>
                <div className="space-y-2.5 text-[12px] leading-relaxed text-[#8A93A5]">
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#15803D]" />
                      <strong className="text-[#F5F5F5]">Long Buildup:</strong>
                    </div>
                    <p className="mt-0.5">
                      Futures price Up AND Futures OI Up. Traders are opening
                      fresh long bets expecting the stock to rise.
                    </p>
                  </div>
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#1D4ED8]" />
                      <strong className="text-[#F5F5F5]">Short Covering:</strong>
                    </div>
                    <p className="mt-0.5">
                      Futures price Up AND Futures OI Down. Short sellers are
                      closing losing bets, pushing price higher.
                    </p>
                  </div>
                </div>
              </div>

              {/* Bearish */}
              <div className="rounded-md border border-[#EF4444]/30 bg-black p-3.5">
                <div className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#EF4444]">
                  <TrendingDown className="h-3.5 w-3.5" />
                  <span>Bearish OI Actions</span>
                </div>
                <div className="space-y-2.5 text-[12px] leading-relaxed text-[#8A93A5]">
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#B91C1C]" />
                      <strong className="text-[#F5F5F5]">Short Buildup:</strong>
                    </div>
                    <p className="mt-0.5">
                      Futures price Down AND Futures OI Up. Traders are opening
                      fresh short bets expecting the stock to fall.
                    </p>
                  </div>
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#B45309]" />
                      <strong className="text-[#F5F5F5]">Long Unwinding:</strong>
                    </div>
                    <p className="mt-0.5">
                      Futures price Down AND Futures OI Down. Long holders are
                      exiting positions or booking profits.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Section 2: Significance Rules */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
            <h4 className="mb-1.5 text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
              2. Significance Rules
            </h4>
            <p className="text-[12px] leading-relaxed text-[#8A93A5]">
              An OI Action is only triggered when a stock has{" "}
              <strong className="font-semibold text-[#F5F5F5]">
                at least {minPriceChgPct.toFixed(1)}% price change
              </strong>{" "}
              AND{" "}
              <strong className="font-semibold text-[#F5F5F5]">
                at least {minOiChgPct.toFixed(1)}% Futures OI change
              </strong>{" "}
              on the day. Without a meaningful move in both price and OI, the
              stock is marked{" "}
              <strong className="font-semibold text-[#F5F5F5]">Neutral</strong>{" "}
              to filter out flat intraday noise.
            </p>
          </div>

          {/* Section 3: Tile Size & IV Mode */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
            <h4 className="mb-2 text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
              3. Tile Size &amp; ATM IV Mode
            </h4>
            <ul className="space-y-2 text-[12px] leading-relaxed text-[#8A93A5]">
              <li>
                <strong className="text-[#F5F5F5]">Tile Size:</strong> Tile size
                reflects daily traded cash turnover (square-root scaled so
                mid-caps remain readable). Click any tile to inspect its
                TradingView chart and full F&amp;O breakdown.
              </li>
              <li>
                <strong className="text-[#F5F5F5]">
                  ATM IV &amp; IVP Mode:
                </strong>{" "}
                Shows each stock&apos;s Black-76 ATM IV and colors tiles by
                1-Year IV Percentile (
                <span className="font-semibold text-[#10B981]">
                  Green &lt;= 20%
                </span>{" "}
                = historically cheap options favoring option buyers;{" "}
                <span className="font-semibold text-[#EF4444]">
                  Red &gt;= 80%
                </span>{" "}
                = historically expensive options favoring option sellers).
              </li>
            </ul>
          </div>
        </div>

        {/* Footer */}
        <div className="flex justify-end border-t border-[#1E2430] px-5 py-3">
          <button
            type="button"
            onClick={onClose}
            className="pressable cursor-pointer rounded border border-[#1E2430] bg-black px-4 py-1.5 text-[12px] font-semibold text-[#F5F5F5] hover:border-[#2A3242] hover:bg-[#171B24]"
          >
            Got it
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}
