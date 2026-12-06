import { useEffect } from "react";
import { createPortal } from "react-dom";
import {
  Activity,
  Compass,
  Layers,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";

interface IndexPulseGuideModalProps {
  open: boolean;
  onClose: () => void;
}

export function IndexPulseGuideModal({
  open,
  onClose,
}: IndexPulseGuideModalProps) {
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
      aria-labelledby="index-pulse-guide-title"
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
        <div className="flex items-start justify-between gap-4 border-b border-[#1E2430] px-5 py-4">
          <div>
            <h3
              id="index-pulse-guide-title"
              className="text-[15px] font-semibold tracking-tight text-[#F5F5F5]"
            >
              How to Read Index &amp; Market Pulse (Step 1: Macro Context)
            </h3>
            <p className="mt-1 text-[12px] leading-relaxed text-[#8A93A5]">
              Use this screen first to identify the type of trading day (trend day vs.
              range-bound day) before picking individual stocks in the Nifty 50 Scanner.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Index Pulse guide"
            className="pressable shrink-0 cursor-pointer rounded p-1.5 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body: 4-Step Workflow */}
        <div className="space-y-3.5 p-5">
          {/* 1. Breadth & Nifty vs VIX Regime */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
            <div className="mb-2 flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#10B981]" />
              <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
                1. Breadth &amp; Nifty vs. VIX Regime (Check Day Quality)
              </h4>
            </div>
            <ul className="space-y-1.5 text-[12px] leading-relaxed text-[#8A93A5]">
              <li>
                <strong className="font-semibold text-[#22C55E]">
                  Healthy Rally (Nifty Up + VIX Down):
                </strong>{" "}
                Normal risk-on trend where dips tend to get bought.
              </li>
              <li>
                <strong className="font-semibold text-[#EF4444]">
                  Hedging Selloff (Nifty Down + VIX Up):
                </strong>{" "}
                Active fear and put buying; respect downside momentum.
              </li>
              <li>
                <strong className="font-semibold text-[#F59E0B]">
                  Call Buying / Event Hedge (Nifty Up + VIX Up):
                </strong>{" "}
                Rare divergence signaling aggressive upside hedging or pre-event
                nervousness; expect wider swings.
              </li>
              <li>
                <strong className="font-semibold text-[#CBD5E1]">
                  Controlled Drift (Nifty Down + VIX Down):
                </strong>{" "}
                Slow, orderly pullback without panic; option writers remain in control.
              </li>
            </ul>
          </div>

          {/* 2. 1-Sigma Expected Move & Settled OI Walls */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
            <div className="mb-2 flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-[#F59E0B]" />
              <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
                2. 1-Sigma Expected Move &amp; Settled OI Walls (Option Sellers vs. Buyers)
              </h4>
            </div>
            <ul className="space-y-1.5 text-[12px] leading-relaxed text-[#8A93A5]">
              <li>
                <strong className="font-semibold text-[#CBD5E1]">
                  Inside +/-1.0σ and Inside OI Walls:
                </strong>{" "}
                Market is behaving within options-priced expectations. Favors{" "}
                <strong className="font-semibold text-[#F5F5F5]">option sellers</strong>{" "}
                (strangles, iron condors, mean-reversion trades).
              </li>
              <li>
                <strong className="font-semibold text-[#F59E0B]">
                  Past +/-1.0σ or Breaching an OI Wall:
                </strong>{" "}
                Price is moving faster than option sellers priced in. Breaching a Call Wall
                (&gt; Call Wall) or pushing above +1.0σ forces short-call covering and
                favors{" "}
                <strong className="font-semibold text-[#F5F5F5]">
                  trend followers / option buyers
                </strong>{" "}
                (avoid selling naked options against the move).
              </li>
            </ul>
          </div>

          {/* 3. 15-Minute ORB */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
            <div className="mb-1.5 flex items-center gap-2">
              <Compass className="h-4 w-4 text-[#38BDF8]" />
              <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
                3. 15-Minute ORB (Opening Direction)
              </h4>
            </div>
            <p className="text-[12px] leading-relaxed text-[#8A93A5]">
              Tracks the first 15 minutes (9:15 to 9:30 AM IST). Sustained trade above{" "}
              <strong className="font-semibold text-[#22C55E]">15m ORB High</strong> signals
              early buyer control; below{" "}
              <strong className="font-semibold text-[#EF4444]">15m ORB Low</strong> signals
              seller control;{" "}
              <strong className="font-semibold text-[#CBD5E1]">Inside</strong> means opening
              balance has not broken yet.
            </p>
          </div>

          {/* 4. Nifty 50 Contributors & Sector Momentum */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
            <div className="mb-1.5 flex items-center gap-2">
              <Layers className="h-4 w-4 text-[#A78BFA]" />
              <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
                4. Nifty 50 Contributors &amp; Sector Momentum (Broad vs. Narrow Move)
              </h4>
            </div>
            <p className="text-[12px] leading-relaxed text-[#8A93A5]">
              Check whether an index move is{" "}
              <strong className="font-semibold text-[#F5F5F5]">broad-based</strong> (multiple
              sectors green + balanced contributors) or{" "}
              <strong className="font-semibold text-[#F5F5F5]">narrow</strong> (index held up
              by only 1 or 2 heavyweights like HDFCBANK or RELIANCE while other sectors lag).
              Broad moves follow through far more reliably than narrow moves.
            </p>
          </div>

          {/* Workflow Tip Footer */}
          <div className="flex items-start gap-2.5 rounded-md border border-[#1E2430] bg-[#080B10] px-3.5 py-2.5">
            <TrendingUp className="mt-0.5 h-4 w-4 shrink-0 text-[#60A5FA]" />
            <p className="text-[11px] leading-relaxed text-[#CBD5E1]">
              <strong className="font-semibold text-[#F5F5F5]">Next Step:</strong> Once you
              know which sectors are leading and whether today is a trend or range day, switch
              to the{" "}
              <strong className="font-semibold text-[#F5F5F5]">
                Nifty 50 Liquidity &amp; Breakout Scanner
              </strong>{" "}
              tab to find high-RVOL stocks aligned with that direction.
            </p>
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
