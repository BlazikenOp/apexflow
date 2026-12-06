import { useEffect } from "react";
import { createPortal } from "react-dom";
import {
  Activity,
  MousePointerClick,
  ScanLine,
  TrendingDown,
  TrendingUp,
  Zap,
  X,
} from "lucide-react";

interface DeliverySpikeGuideModalProps {
  open: boolean;
  onClose: () => void;
}

export function DeliverySpikeGuideModal({
  open,
  onClose,
}: DeliverySpikeGuideModalProps) {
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
      aria-labelledby="delivery-spike-guide-title"
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-lg border border-[#1E2430] bg-[#0E1117] shadow-[0_24px_60px_rgba(0,0,0,0.92)]"
        style={{
          animation: "panelEnter 180ms cubic-bezier(0.23, 1, 0.32, 1) both",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-[#1E2430] px-5 py-3.5">
          <div className="flex items-start gap-2.5">
            <ScanLine className="mt-0.5 h-4 w-4 shrink-0 text-[#10B981]" />
            <div>
              <h3
                id="delivery-spike-guide-title"
                className="text-[15px] font-semibold tracking-tight text-[#F5F5F5]"
              >
                How to Read the Delivery Spike Scanner
              </h3>
              <p className="mt-1 text-[12px] leading-relaxed text-[#8A93A5]">
                Total NSE volume mixes intraday traders (who square off by 3:30 PM) with
                institutional investors who pay full cash for demat delivery.{" "}
                <strong className="font-semibold text-[#E5E7EB]">
                  Every signal pairs Delivery % (who is trading) with Volume Ratio vs. 20D
                  average (how much capital is participating).
                </strong>
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close delivery spike guide"
            className="pressable shrink-0 cursor-pointer rounded p-1.5 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="space-y-3.5 p-5">
          {/* Section 1: 2x2 Signal Grid */}
          <div>
            <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[#8A93A5]">
              1. Reading the Signals
            </h4>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {/* Top-Left: ACCUMULATION */}
              <div className="rounded-md border border-[#1E2430] bg-black p-3">
                <div className="mb-1.5 flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded bg-[#15803D] px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white">
                    <TrendingUp className="h-3 w-3" />
                    ACCUMULATION
                  </span>
                  <span className="text-[11px] font-semibold tabular-nums text-[#E5E7EB]">
                    Price &gt;= +0.5% | Vol &gt;= 1.2x | Del &gt;= 55%
                  </span>
                </div>
                <p className="text-[11px] leading-relaxed text-[#8A93A5]">
                  Strong-hand institutional buying. Heavy cash delivery backed by
                  above-average volume means institutions are quietly absorbing shares
                  into demat accounts without frantic intraday churn.
                </p>
              </div>

              {/* Top-Right: BREAKOUT */}
              <div className="rounded-md border border-[#1E2430] bg-black p-3">
                <div className="mb-1.5 flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded bg-[#2563EB] px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white">
                    <Activity className="h-3 w-3" />
                    BREAKOUT
                  </span>
                  <span className="text-[11px] font-semibold tabular-nums text-[#E5E7EB]">
                    Price &gt;= +0.5% | Vol &gt;= 1.5x | Del 25% to &lt;55%
                  </span>
                </div>
                <p className="text-[11px] leading-relaxed text-[#8A93A5]">
                  High-velocity momentum expansion. Total volume jumps sharply (1.5x+
                  normal) as positional buyers and intraday traders enter together.
                  Delivery % sits below 55% because active intraday turnover dilutes the
                  delivery share.
                </p>
              </div>

              {/* Bottom-Left: DISTRIBUTION */}
              <div className="rounded-md border border-[#1E2430] bg-black p-3">
                <div className="mb-1.5 flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded bg-[#DC2626] px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white">
                    <TrendingDown className="h-3 w-3" />
                    DISTRIBUTION
                  </span>
                  <span className="text-[11px] font-semibold tabular-nums text-[#E5E7EB]">
                    Price &lt;= -0.5% | Vol &gt;= 1.2x | Del &gt;= 55%
                  </span>
                </div>
                <p className="text-[11px] leading-relaxed text-[#8A93A5]">
                  Institutional offloading. Heavy volume paired with high delivery on a
                  down day confirms strong hands are selling inventory rather than a
                  low-volume drift.
                </p>
              </div>

              {/* Bottom-Right: BREAKDOWN */}
              <div className="rounded-md border border-[#1E2430] bg-black p-3">
                <div className="mb-1.5 flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded bg-[#C2410C] px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white">
                    <TrendingDown className="h-3 w-3" />
                    BREAKDOWN
                  </span>
                  <span className="text-[11px] font-semibold tabular-nums text-[#E5E7EB]">
                    Price &lt;= -0.5% | Vol &gt;= 1.5x | Del 25% to &lt;55%
                  </span>
                </div>
                <p className="text-[11px] leading-relaxed text-[#8A93A5]">
                  High-velocity downside momentum. Total volume surges (1.5x+ normal) as
                  institutional selling and intraday shorts push price sharply lower.
                  Delivery % sits below 55% because heavy intraday selling dilutes the
                  delivery share.
                </p>
              </div>
            </div>

            {/* Extreme Move Override Inset */}
            <div className="mt-2.5 flex items-start gap-2 rounded-lg border border-[#253042] bg-[#080B10] px-3 py-2 text-xs leading-relaxed text-[#CBD5E1]">
              <Zap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#F59E0B]" />
              <p>
                <strong className="font-semibold text-[#F5F5F5]">
                  Extreme Move Override:
                </strong>{" "}
                Sharp news or earnings moves (|Price| &gt;= 3%, Vol &gt;= 2.0x) attract
                heavy intraday scalping that mathematically dilutes raw Delivery %. These
                still qualify if Delivery &gt;= 20% and Effective Delivery (Vol Ratio x
                Delivery %) is &gt;= 45%, and are explicitly tagged{" "}
                <strong className="font-semibold text-[#3B82F6]">
                  BREAKOUT (BY OVERRIDE)
                </strong>{" "}
                or{" "}
                <strong className="font-semibold text-[#F97316]">
                  BREAKDOWN (BY OVERRIDE)
                </strong>
                .
              </p>
            </div>

            <p className="mt-2 text-[11px] leading-relaxed text-[#94A3B8]">
              <strong className="font-semibold text-[#E5E7EB]">Spikes Only</strong>{" "}
              shows stocks meeting one of the four active rules above (Score 40 to 100).
              All other stocks stay{" "}
              <span className="inline-flex rounded border border-[#253042] bg-[#11151E] px-1.5 py-[1px] text-[10px] font-bold text-[#64748B]">
                NEUTRAL
              </span>{" "}
              (Score 0 to 39) to filter out weak volume and pure intraday churn.
            </p>
          </div>

          {/* Section 2: Stealth Delivery vs. Momentum */}
          <div>
            <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#8A93A5]">
              2. Stealth Delivery vs. Momentum
            </h4>
            <div className="space-y-1 rounded-md border border-[#253042] bg-[#080B10] px-3.5 py-2.5 text-[12px] leading-relaxed text-[#CBD5E1]">
              <p>
                <strong className="font-semibold text-[#22C55E]">Bullish:</strong> Use{" "}
                <strong className="font-semibold text-[#F5F5F5]">Accumulation</strong> for
                early, stealth institutional buying; use{" "}
                <strong className="font-semibold text-[#3B82F6]">Breakout</strong> for
                active high-volume upside expansion.
              </p>
              <p>
                <strong className="font-semibold text-[#EF4444]">Bearish:</strong> Use{" "}
                <strong className="font-semibold text-[#F5F5F5]">Distribution</strong> for
                heavy delivery offloading; use{" "}
                <strong className="font-semibold text-[#F97316]">Breakdown</strong> for
                active high-volume downside momentum.
              </p>
            </div>
          </div>

          {/* Section 3: Workflow Tip */}
          <div>
            <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#8A93A5]">
              3. Workflow Tip
            </h4>
            <div className="flex items-start gap-2.5 rounded-md border border-[#253042] bg-[#080B10] px-3.5 py-2.5">
              <MousePointerClick className="mt-0.5 h-4 w-4 shrink-0 text-[#60A5FA]" />
              <p className="text-[11px] leading-relaxed text-[#CBD5E1]">
                Click any stock to open it in{" "}
                <strong className="font-semibold text-[#F5F5F5]">
                  F&amp;O OI &amp; Regime Radar
                </strong>
                . Bullish cash signals (Accumulation/Breakout) carry the highest conviction
                when paired with Futures Long Buildup, Put Wall support below, and room
                before the Call Wall. Bearish signals (Distribution/Breakdown) align best
                with Futures Short Buildup and Call Wall resistance overhead.
              </p>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="flex justify-end border-t border-[#1E2430] px-5 py-2.5">
          <button
            type="button"
            onClick={onClose}
            className="pressable cursor-pointer rounded border border-[#1E2430] bg-black px-4 py-1.5 text-[12px] font-semibold text-[#F5F5F5] hover:border-[#2A3242] hover:bg-[#171B24]"
          >
            Close
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}
