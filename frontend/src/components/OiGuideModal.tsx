import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowDown, ArrowUp, Magnet, X, Zap } from "lucide-react";

interface OiGuideModalProps {
  open: boolean;
  onClose: () => void;
}

type GuideTab = "total" | "change";

export function OiGuideModal({ open, onClose }: OiGuideModalProps) {
  const [activeTab, setActiveTab] = useState<GuideTab>("total");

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
      aria-labelledby="oi-guide-title"
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-lg border border-[#1E2430] bg-[#0E1117] shadow-[0_24px_60px_rgba(0,0,0,0.92)]"
        style={{
          animation: "panelEnter 180ms cubic-bezier(0.23, 1, 0.32, 1) both",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-[#1E2430] px-5 py-4">
          <div>
            <h3
              id="oi-guide-title"
              className="text-[15px] font-semibold tracking-tight text-[#F5F5F5]"
            >
              How to read Open Interest Walls
            </h3>
            <p className="mt-0.5 text-[12px] text-[#8A93A5]">
              Option sellers carry huge risk, so big OI strikes act like walls.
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

        {/* Two Tabs: Total OI | 1D OI Change */}
        <div className="border-b border-[#1E2430] px-5 py-3">
          <div className="relative grid grid-cols-2 rounded border border-[#1E2430] bg-black p-0.5">
            <div
              aria-hidden="true"
              className="segmented-pill pointer-events-none absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-[3px] bg-[#F5F5F5]"
              style={{
                transform: `translate3d(${activeTab === "total" ? 0 : 100}%, 0, 0)`,
              }}
            />
            {(
              [
                { id: "total", label: "Total OI" },
                { id: "change", label: "1D OI Change" },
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

        {/* Body Content */}
        <div className="space-y-3.5 p-5">
          {activeTab === "total" ? (
            <>
              <div className="rounded-md border border-[#1E2430] border-l-[3px] border-l-[#EF4444] bg-[#1A0D10] p-3.5">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <span className="inline-block h-3 w-7 rounded-sm bg-[#DC2626]" />
                    <span className="text-[12px] font-semibold text-[#F5F5F5]">
                      Red Bar (Call OI Wall): Resistance
                    </span>
                  </div>
                  <span className="rounded bg-[#DC2626] px-1.5 py-0.5 text-[10px] font-bold text-white">
                    CEILING
                  </span>
                </div>
                <p className="mt-1.5 text-[12px] leading-relaxed text-[#E5E7EB]">
                  Big traders are selling Calls here, expecting price to stay{" "}
                  <strong className="font-semibold text-white">below</strong>{" "}
                  this level.
                </p>
              </div>

              <div className="rounded-md border border-[#1E2430] border-l-[3px] border-l-[#10B981] bg-[#0B1A13] p-3.5">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <span className="inline-block h-3 w-7 rounded-sm bg-[#16A34A]" />
                    <span className="text-[12px] font-semibold text-[#F5F5F5]">
                      Green Bar (Put OI Wall): Support
                    </span>
                  </div>
                  <span className="rounded bg-[#16A34A] px-1.5 py-0.5 text-[10px] font-bold text-white">
                    FLOOR
                  </span>
                </div>
                <p className="mt-1.5 text-[12px] leading-relaxed text-[#E5E7EB]">
                  Big traders are selling Puts here, expecting price to stay{" "}
                  <strong className="font-semibold text-white">above</strong>{" "}
                  this level.
                </p>
              </div>

              <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
                <div className="text-[12px] font-semibold text-[#F5F5F5]">
                  Overlay 1D OI Change Segments
                </div>
                <div className="mt-2.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <div className="flex items-start gap-2.5 rounded border border-[#1E2430] bg-[#0E1117] p-2.5">
                    <span
                      className="mt-0.5 inline-block h-3.5 w-7 shrink-0 rounded-sm border border-[#6EE7B7]"
                      style={{
                        backgroundImage:
                          "repeating-linear-gradient(-45deg, #064E3B, #064E3B 3px, #34D399 3px, #34D399 5px)",
                      }}
                    />
                    <p className="text-[11px] leading-snug text-[#8A93A5]">
                      <strong className="text-[#F5F5F5]">Striped Tip:</strong>{" "}
                      Fresh OI added today on top of yesterday&apos;s base.
                    </p>
                  </div>
                  <div className="flex items-start gap-2.5 rounded border border-[#1E2430] bg-[#0E1117] p-2.5">
                    <span className="mt-0.5 inline-block h-3.5 w-7 shrink-0 rounded-sm border-[1.5px] border-[#EF4444] bg-[#EF4444]/10" />
                    <p className="text-[11px] leading-snug text-[#8A93A5]">
                      <strong className="text-[#F5F5F5]">Hollow Tip:</strong>{" "}
                      OI unwound (exited) today from yesterday&apos;s bar.
                    </p>
                  </div>
                </div>
              </div>

              <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
                <div className="flex items-center gap-2">
                  <Magnet className="h-4 w-4 text-[#F59E0B]" />
                  <span className="text-[12px] font-semibold text-[#F5F5F5]">
                    Max Pain &amp; Writer Traps
                  </span>
                </div>
                <p className="mt-1.5 text-[12px] leading-relaxed text-[#8A93A5]">
                  <strong className="font-semibold text-[#F59E0B]">
                    Max Pain
                  </strong>{" "}
                  is the expiry price where option buyers lose the most (acts
                  like a magnet). If price breaks past a big OI wall, trapped
                  sellers rush to exit and fuel a fast move.
                </p>
              </div>
            </>
          ) : (
            <>
              <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
                <div className="text-[12px] font-semibold text-[#F5F5F5]">
                  Overlay 1D OI Change Segments
                </div>
                <div className="mt-2.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <div className="flex items-start gap-2.5 rounded border border-[#1E2430] bg-[#0E1117] p-2.5">
                    <span
                      className="mt-0.5 inline-block h-3.5 w-7 shrink-0 rounded-sm border border-[#6EE7B7]"
                      style={{
                        backgroundImage:
                          "repeating-linear-gradient(-45deg, #064E3B, #064E3B 3px, #34D399 3px, #34D399 5px)",
                      }}
                    />
                    <p className="text-[11px] leading-snug text-[#8A93A5]">
                      <strong className="text-[#F5F5F5]">Striped Tip:</strong>{" "}
                      Fresh OI added today on top of yesterday&apos;s base.
                    </p>
                  </div>
                  <div className="flex items-start gap-2.5 rounded border border-[#1E2430] bg-[#0E1117] p-2.5">
                    <span className="mt-0.5 inline-block h-3.5 w-7 shrink-0 rounded-sm border-[1.5px] border-[#EF4444] bg-[#EF4444]/10" />
                    <p className="text-[11px] leading-snug text-[#8A93A5]">
                      <strong className="text-[#F5F5F5]">Hollow Tip:</strong>{" "}
                      OI unwound (exited) today from yesterday&apos;s bar.
                    </p>
                  </div>
                </div>
              </div>

              <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <ArrowUp className="h-4 w-4 text-[#10B981]" />
                    <span className="text-[12px] font-semibold text-[#F5F5F5]">
                      1D OI Increase (+ Fresh Bets)
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="inline-block h-2.5 w-5 rounded-sm bg-[#16A34A]" />
                    <span className="inline-block h-2.5 w-5 rounded-sm bg-[#DC2626]" />
                  </div>
                </div>
                <p className="mt-1.5 text-[12px] leading-relaxed text-[#8A93A5]">
                  Rising OI means fresh bets are being built at that strike
                  today, strengthening that level as fresh support (green) or
                  resistance (red).
                </p>
              </div>

              <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
                <div className="text-[12px] font-semibold text-[#F5F5F5]">
                  Overlay 1D OI Change Segments
                </div>
                <div className="mt-2.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <div className="flex items-start gap-2.5 rounded border border-[#1E2430] bg-[#0E1117] p-2.5">
                    <span
                      className="mt-0.5 inline-block h-3.5 w-7 shrink-0 rounded-sm border border-[#6EE7B7]"
                      style={{
                        backgroundImage:
                          "repeating-linear-gradient(-45deg, #064E3B, #064E3B 3px, #34D399 3px, #34D399 5px)",
                      }}
                    />
                    <p className="text-[11px] leading-snug text-[#8A93A5]">
                      <strong className="text-[#F5F5F5]">Striped Tip:</strong>{" "}
                      Fresh OI added today on top of yesterday&apos;s base.
                    </p>
                  </div>
                  <div className="flex items-start gap-2.5 rounded border border-[#1E2430] bg-[#0E1117] p-2.5">
                    <span className="mt-0.5 inline-block h-3.5 w-7 shrink-0 rounded-sm border-[1.5px] border-[#EF4444] bg-[#EF4444]/10" />
                    <p className="text-[11px] leading-snug text-[#8A93A5]">
                      <strong className="text-[#F5F5F5]">Hollow Tip:</strong>{" "}
                      OI unwound (exited) today from yesterday&apos;s bar.
                    </p>
                  </div>
                </div>
              </div>

              <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <ArrowDown className="h-4 w-4 text-[#F59E0B]" />
                    <span className="text-[12px] font-semibold text-[#F5F5F5]">
                      1D OI Decrease (− Unwinding / Covering)
                    </span>
                  </div>
                </div>
                <p className="mt-1.5 text-[12px] leading-relaxed text-[#8A93A5]">
                  Falling OI means sellers are exiting or covering their
                  positions. Heavy Call unwinding above spot often signals
                  resistance is giving way.
                </p>
              </div>

              <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
                <div className="text-[12px] font-semibold text-[#F5F5F5]">
                  Overlay 1D OI Change Segments
                </div>
                <div className="mt-2.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <div className="flex items-start gap-2.5 rounded border border-[#1E2430] bg-[#0E1117] p-2.5">
                    <span
                      className="mt-0.5 inline-block h-3.5 w-7 shrink-0 rounded-sm border border-[#6EE7B7]"
                      style={{
                        backgroundImage:
                          "repeating-linear-gradient(-45deg, #064E3B, #064E3B 3px, #34D399 3px, #34D399 5px)",
                      }}
                    />
                    <p className="text-[11px] leading-snug text-[#8A93A5]">
                      <strong className="text-[#F5F5F5]">Striped Tip:</strong>{" "}
                      Fresh OI added today on top of yesterday&apos;s base.
                    </p>
                  </div>
                  <div className="flex items-start gap-2.5 rounded border border-[#1E2430] bg-[#0E1117] p-2.5">
                    <span className="mt-0.5 inline-block h-3.5 w-7 shrink-0 rounded-sm border-[1.5px] border-[#EF4444] bg-[#EF4444]/10" />
                    <p className="text-[11px] leading-snug text-[#8A93A5]">
                      <strong className="text-[#F5F5F5]">Hollow Tip:</strong>{" "}
                      OI unwound (exited) today from yesterday&apos;s bar.
                    </p>
                  </div>
                </div>
              </div>

              <div className="rounded-md border border-[#1E2430] bg-black p-3.5">
                <div className="flex items-center gap-2">
                  <Zap className="h-4 w-4 text-[#F59E0B]" />
                  <span className="text-[12px] font-semibold text-[#F5F5F5]">
                    Spotting a Short Squeeze
                  </span>
                </div>
                <p className="mt-1.5 text-[12px] leading-relaxed text-[#8A93A5]">
                  Watch for price breaking past a large Call or Put wall while
                  that side&apos;s 1D OI drops, as trapped sellers covering
                  forces a sharp directional move.
                </p>
              </div>
            </>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
