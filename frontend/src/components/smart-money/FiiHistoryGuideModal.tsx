import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowDownRight, ArrowUpRight, X } from "lucide-react";

interface FiiHistoryGuideModalProps {
  open: boolean;
  onClose: () => void;
}

type GuideTab = "fii" | "client";

function MiniBarDiagram({
  bars,
  caption,
}: {
  bars: number[];
  caption: string;
}) {
  const zeroY = 28;
  const maxBarH = 20;
  return (
    <div className="rounded border border-[#1E2430] bg-black p-2.5">
      <svg
        viewBox="0 0 116 56"
        className="h-14 w-full"
        aria-label={caption}
      >
        <line
          x1="4"
          y1={zeroY}
          x2="112"
          y2={zeroY}
          stroke="#374151"
          strokeWidth="1"
          strokeDasharray="3 2"
        />
        <text
          x="108"
          y={zeroY - 3}
          textAnchor="end"
          fill="#6B7280"
          fontSize="8"
          fontFamily="Inter, sans-serif"
        >
          0
        </text>
        {bars.map((val, idx) => {
          const h = Math.max(3, Math.abs(val) * maxBarH);
          const x = 10 + idx * 19;
          const y = val >= 0 ? zeroY - h : zeroY;
          const fill = val >= 0 ? "#10B981" : "#EF4444";
          return (
            <rect
              key={idx}
              x={x}
              y={y}
              width="12"
              height={h}
              rx="1.5"
              fill={fill}
            />
          );
        })}
      </svg>
      <p className="mt-1 text-center text-[10px] font-medium text-[#8A93A5]">
        {caption}
      </p>
    </div>
  );
}

export function FiiHistoryGuideModal({
  open,
  onClose,
}: FiiHistoryGuideModalProps) {
  const [activeTab, setActiveTab] = useState<GuideTab>("fii");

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
      aria-labelledby="fii-guide-title"
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-lg border border-[#1E2430] bg-[#0E1117] shadow-[0_24px_60px_rgba(0,0,0,0.92)]"
        style={{
          animation: "panelEnter 180ms cubic-bezier(0.23, 1, 0.32, 1) both",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-[#1E2430] px-5 py-4">
          <div>
            <h3
              id="fii-guide-title"
              className="text-[15px] font-semibold tracking-tight text-[#F5F5F5]"
            >
              How to read Index Futures OI
            </h3>
            <p className="mt-0.5 text-[12px] text-[#8A93A5]">
              Net OI = Long Contracts minus Short Contracts across all index futures.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close guide"
            className="pressable cursor-pointer rounded p-1.5 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Two Tabs: FII OI | Client OI (Contrarian) */}
        <div className="border-b border-[#1E2430] px-5 py-3">
          <div className="relative grid grid-cols-2 rounded border border-[#1E2430] bg-black p-0.5">
            <div
              aria-hidden="true"
              className="segmented-pill pointer-events-none absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-[3px] bg-[#F5F5F5]"
              style={{
                transform: `translate3d(${activeTab === "fii" ? 0 : 100}%, 0, 0)`,
              }}
            />
            {(
              [
                { id: "fii", label: "FII OI" },
                { id: "client", label: "Client OI (Contrarian)" },
              ] as const
            ).map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`pressable relative z-10 cursor-pointer py-1 text-[11px] ${
                    active
                      ? "font-bold text-black"
                      : "font-medium text-[#8A93A5] hover:text-[#F5F5F5]"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Body */}
        <div className="space-y-4 p-5">
          {/* Explanation Box */}
          <div className="rounded-md border border-[#1E2430] bg-black p-3.5 text-[12px] leading-relaxed text-[#E5E7EB]">
            {activeTab === "fii" ? (
              <p>
                Focus on the{" "}
                <strong className="font-semibold text-white">
                  direction of change
                </strong>{" "}
                rather than only looking above or below zero. Even when FIIs are
                still net short below zero, shrinking red bars mean FIIs are
                buying back shorts, which frequently turns Nifty higher before
                cumulative OI crosses above zero.
              </p>
            ) : (
              <p>
                Retail Clients frequently buy into falling markets and sell into
                rallies as contrarian liquidity providers against FIIs. When
                Client net index futures trend sharply up, FIIs are usually
                selling on the other side, making Client flows a useful{" "}
                <strong className="font-semibold text-[#F59E0B]">
                  contrarian signal
                </strong>
                .
              </p>
            )}
          </div>

          {/* 4 Mini SVG Bar Diagrams */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-md border border-[#1E2430] bg-[#141821] p-3">
              <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold text-[#10B981]">
                <ArrowUpRight className="h-3.5 w-3.5" />
                <span>Graph Going Up (Net Buying)</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <MiniBarDiagram
                  bars={[0.25, 0.42, 0.62, 0.8, 1.0]}
                  caption="Rising above 0"
                />
                <MiniBarDiagram
                  bars={[-1.0, -0.78, -0.58, -0.35, -0.15]}
                  caption="Shrinking below 0"
                />
              </div>
            </div>

            <div className="rounded-md border border-[#1E2430] bg-[#141821] p-3">
              <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold text-[#EF4444]">
                <ArrowDownRight className="h-3.5 w-3.5" />
                <span>Graph Going Down (Net Selling)</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <MiniBarDiagram
                  bars={[1.0, 0.78, 0.56, 0.34, 0.14]}
                  caption="Shrinking above 0"
                />
                <MiniBarDiagram
                  bars={[-0.22, -0.4, -0.62, -0.82, -1.0]}
                  caption="Deepening below 0"
                />
              </div>
            </div>
          </div>

          {/* Clean 2-Row Interpretation Table */}
          <div className="overflow-hidden rounded-md border border-[#1E2430]">
            <table className="w-full border-collapse text-left text-[11px]">
              <thead>
                <tr className="border-b border-[#1E2430] bg-black text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                  <th className="px-3.5 py-2.5">Graph Direction</th>
                  <th className="px-3.5 py-2.5">Action</th>
                  <th className="px-3.5 py-2.5">View</th>
                  <th className="px-3.5 py-2.5 text-right">Market Outlook</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1E2430] bg-black/50">
                {activeTab === "fii" ? (
                  <>
                    <tr>
                      <td className="px-3.5 py-2.5 font-semibold text-[#F5F5F5]">
                        Graph going up
                      </td>
                      <td className="px-3.5 py-2.5 text-[#E5E7EB]">
                        FII Bought Futures
                      </td>
                      <td className="px-3.5 py-2.5 text-[#E5E7EB]">
                        FII Expects Up
                      </td>
                      <td className="px-3.5 py-2.5 text-right">
                        <span className="inline-flex rounded bg-[#16A34A] px-2 py-0.5 text-[10px] font-bold text-white">
                          Market likely to go Up
                        </span>
                      </td>
                    </tr>
                    <tr>
                      <td className="px-3.5 py-2.5 font-semibold text-[#F5F5F5]">
                        Graph going down
                      </td>
                      <td className="px-3.5 py-2.5 text-[#E5E7EB]">
                        FII Sold Futures
                      </td>
                      <td className="px-3.5 py-2.5 text-[#E5E7EB]">
                        FII Expects Down
                      </td>
                      <td className="px-3.5 py-2.5 text-right">
                        <span className="inline-flex rounded bg-[#DC2626] px-2 py-0.5 text-[10px] font-bold text-white">
                          Market likely to go Down
                        </span>
                      </td>
                    </tr>
                  </>
                ) : (
                  <>
                    <tr>
                      <td className="px-3.5 py-2.5 font-semibold text-[#F5F5F5]">
                        Graph going up
                      </td>
                      <td className="px-3.5 py-2.5 text-[#E5E7EB]">
                        Client Bought Futures
                      </td>
                      <td className="px-3.5 py-2.5 text-[#E5E7EB]">
                        Client Expects Up
                      </td>
                      <td className="px-3.5 py-2.5 text-right">
                        <span className="inline-flex rounded bg-[#DC2626] px-2 py-0.5 text-[10px] font-bold text-white">
                          Market likely to go Down
                        </span>
                      </td>
                    </tr>
                    <tr>
                      <td className="px-3.5 py-2.5 font-semibold text-[#F5F5F5]">
                        Graph going down
                      </td>
                      <td className="px-3.5 py-2.5 text-[#E5E7EB]">
                        Client Sold Futures
                      </td>
                      <td className="px-3.5 py-2.5 text-[#E5E7EB]">
                        Client Expects Down
                      </td>
                      <td className="px-3.5 py-2.5 text-right">
                        <span className="inline-flex rounded bg-[#16A34A] px-2 py-0.5 text-[10px] font-bold text-white">
                          Market likely to go Up
                        </span>
                      </td>
                    </tr>
                  </>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
}
