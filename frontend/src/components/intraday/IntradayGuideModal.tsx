import { useEffect } from "react";
import { createPortal } from "react-dom";
import {
  Activity,
  BarChart3,
  MousePointerClick,
  ShieldAlert,
  X,
} from "lucide-react";

interface IntradayGuideModalProps {
  open: boolean;
  onClose: () => void;
}

export function IntradayGuideModal({ open, onClose }: IntradayGuideModalProps) {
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
      aria-labelledby="intraday-guide-title"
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
              id="intraday-guide-title"
              className="text-[15px] font-semibold tracking-tight text-[#F5F5F5]"
            >
              How to Read the Nifty 50 Liquidity &amp; Breakout Scanner (Step 2: Execution)
            </h3>
            <p className="mt-1 text-[12px] leading-relaxed text-[#8A93A5]">
              Fuses live intraday volume, VWAP, and 15m ORB with settled EOD F&amp;O levels
              for high-conviction stock selection.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close intraday guide"
            className="pressable shrink-0 cursor-pointer rounded p-1.5 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="space-y-3.5 p-5">
          {/* 1. Institutional Activity */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
            <div className="mb-2 flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-[#10B981]" />
              <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
                1. Institutional Activity (Session Turnover + Time-Adjusted RVOL)
              </h4>
            </div>
            <ul className="space-y-1.5 text-[12px] leading-relaxed text-[#8A93A5]">
              <li>
                <strong className="font-semibold text-[#F5F5F5]">
                  Session Turnover (₹ Cr)
                </strong>{" "}
                shows where the largest rupee volume is concentrating from 9:15 AM onward.
              </li>
              <li>
                <strong className="font-semibold text-[#10B981]">
                  RVOL &gt;= 1.50x
                </strong>{" "}
                means the stock is trading at least 50% heavier volume than normal for
                this exact minute of the session, filtering out low-volume headfakes.
              </li>
            </ul>
          </div>

          {/* 2. Trend Confirmation */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
            <div className="mb-2 flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#38BDF8]" />
              <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
                2. Trend Confirmation (Intraday VWAP + 15m ORB)
              </h4>
            </div>
            <ul className="space-y-1.5 text-[12px] leading-relaxed text-[#8A93A5]">
              <li>
                <strong className="font-semibold text-[#22C55E]">
                  ORB High (Confirmed Long):
                </strong>{" "}
                Above 15m ORB High AND holding{" "}
                <strong className="font-semibold text-[#F5F5F5]">above VWAP</strong>{" "}
                (+Dist %); pairs best with{" "}
                <strong className="font-semibold text-[#F5F5F5]">RVOL &gt;= 1.50x</strong>.
              </li>
              <li>
                <strong className="font-semibold text-[#EF4444]">
                  ORB Low (Confirmed Short):
                </strong>{" "}
                Below 15m ORB Low AND holding{" "}
                <strong className="font-semibold text-[#F5F5F5]">below VWAP</strong>{" "}
                (-Dist %); pairs best with{" "}
                <strong className="font-semibold text-[#F5F5F5]">RVOL &gt;= 1.50x</strong>.
              </li>
              <li>
                <strong className="font-semibold text-[#F59E0B]">
                  Above ORB · &lt;VWAP / Below ORB · &gt;VWAP:
                </strong>{" "}
                Price broke out of the opening 15m range, but lost VWAP support (unconfirmed;
                watch for mean-reversion fade or wait for VWAP reclaim).
              </li>
              <li>
                <strong className="font-semibold text-[#CBD5E1]">
                  Inside:
                </strong>{" "}
                Price remains inside the 9:15 to 9:30 AM opening range, signaling chop or
                indecision until direction breaks.
              </li>
            </ul>
          </div>

          {/* 3. Derivatives Pressure */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
            <div className="mb-2 flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-[#F59E0B]" />
              <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#F5F5F5]">
                3. Derivatives Pressure (F&amp;O Wall / 1σ Signal)
              </h4>
            </div>
            <ul className="space-y-1.5 text-[12px] leading-relaxed text-[#8A93A5]">
              <li>
                <strong className="font-semibold text-[#22C55E]">
                  Call Wall Breach / Near Call Wall + High RVOL:
                </strong>{" "}
                Call writers are under pressure; watch for short-covering breakouts.
              </li>
              <li>
                <strong className="font-semibold text-[#EF4444]">
                  Put Wall Breakdown / Near Put Wall + High RVOL:
                </strong>{" "}
                Put writers are trapped; watch for accelerated downside.
              </li>
              <li>
                <strong className="font-semibold text-[#F59E0B]">
                  Past ±1.0σ Move:
                </strong>{" "}
                Stock has already exceeded its normal single-day options-implied range;
                expect elevated intraday volatility and avoid fading blindly.
              </li>
            </ul>
          </div>

          {/* Click-Through Tip Footer */}
          <div className="flex items-start gap-2.5 rounded-md border border-[#1E2430] bg-[#080B10] px-3.5 py-2.5">
            <MousePointerClick className="mt-0.5 h-4 w-4 shrink-0 text-[#60A5FA]" />
            <p className="text-[11px] leading-relaxed text-[#CBD5E1]">
              Click any stock row to jump directly to{" "}
              <strong className="font-semibold text-[#F5F5F5]">
                EOD Analysis -&gt; F&amp;O OI &amp; Regime Radar
              </strong>{" "}
              to inspect its full strike-by-strike OI wall profile, PCR, and IV Percentile.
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
