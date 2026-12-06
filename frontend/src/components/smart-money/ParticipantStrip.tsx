import type { ParticipantPosition, SentimentTag } from "../../lib/api";
import { InfoTooltip } from "../InfoTooltip";

interface ParticipantStripProps {
  participants: ParticipantPosition[];
  loading: boolean;
}

function formatSignedContracts(value: number): string {
  const absFormatted = Math.abs(value).toLocaleString("en-IN");
  if (value > 0) return `+${absFormatted}`;
  if (value < 0) return `-${absFormatted}`;
  return "0";
}

function formatCashCr(value: number): string {
  const absFormatted = Math.abs(value).toLocaleString("en-IN", {
    maximumFractionDigits: 0,
  });
  if (value > 0) return `+${absFormatted} Cr`;
  if (value < 0) return `-${absFormatted} Cr`;
  return "0 Cr";
}

function getSentimentBadgeClass(tag: SentimentTag): string {
  switch (tag) {
    case "Bullish":
      return "bg-[#16A34A] text-white";
    case "Bearish":
      return "bg-[#DC2626] text-white";
    case "Covering":
    case "Mixed":
      return "bg-[#D97706] text-black";
  }
}

function getBiasTextClass(bias: ParticipantPosition["opt_net_bias"]): string {
  switch (bias) {
    case "Bullish":
      return "text-[#10B981]";
    case "Bearish":
      return "text-[#EF4444]";
    case "Hedged":
    case "Neutral":
      return "text-[#F59E0B]";
  }
}

function DeltaPill({ delta }: { delta: number }) {
  const isPositive = delta >= 0;
  return (
    <span
      className={`inline-flex items-center rounded px-1.5 py-0.5 text-[10px] font-semibold tabular-nums ${
        isPositive
          ? "border border-[#10B981]/35 bg-[#0B1A13] text-[#10B981]"
          : "border border-[#EF4444]/35 bg-[#1A0D10] text-[#EF4444]"
      }`}
    >
      {isPositive ? "▲" : "▼"} {formatSignedContracts(delta)}
    </span>
  );
}

export function ParticipantStrip({
  participants,
  loading,
}: ParticipantStripProps) {
  if (loading) {
    return (
      <section aria-label="Participant Positioning Strip">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((idx) => (
            <div
              key={idx}
              className="rounded-lg border border-[#1E2430] bg-[#0E1117] p-4"
            >
              <div className="flex items-start justify-between">
                <div className="space-y-1.5">
                  <div className="h-4 w-20 animate-pulse rounded bg-[#171B24]" />
                  <div className="h-3 w-36 animate-pulse rounded bg-[#171B24]" />
                </div>
                <div className="h-5 w-14 animate-pulse rounded bg-[#171B24]" />
              </div>
              <div className="mt-4 space-y-2.5 border-t border-[#1E2430] pt-3">
                {[0, 1, 2].map((row) => (
                  <div key={row} className="flex items-center justify-between">
                    <div className="h-3 w-20 animate-pulse rounded bg-[#171B24]" />
                    <div className="h-3.5 w-24 animate-pulse rounded bg-[#171B24]" />
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>
    );
  }

  return (
    <section aria-label="Participant Positioning Strip">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {participants.map((item) => (
          <article
            key={item.participant}
            className="flex flex-col rounded-lg border border-[#1E2430] bg-[#0E1117] p-4 transition-colors duration-150 hover:border-[#2A3242] hover:bg-[#171B24]"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-1.5">
                  <h2 className="text-[13px] font-semibold tracking-tight text-[#F5F5F5]">
                    {item.participant}
                  </h2>
                  <InfoTooltip
                    title={`${item.participant} Positioning`}
                    align="left"
                    content="Shows whether big institutions, prop desks, or retail traders are net buyers or sellers in F&O contracts. Daily Cash Net (₹ Cr) is reported by exchanges for FII & DII only."
                  />
                </div>
                <p className="text-[11px] text-[#8A93A5]">{item.role}</p>
                <p className="mt-0.5 text-[10px] font-medium text-[#8A93A5]/85">
                  EOD Open Contracts · ▲▼ 1D Chg
                </p>
              </div>
              <span
                className={`inline-flex shrink-0 items-center rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${getSentimentBadgeClass(
                  item.sentiment_tag
                )}`}
              >
                {item.sentiment_tag}
              </span>
            </div>

            <div className="mt-3.5 flex-1 space-y-2 border-t border-[#1E2430] pt-3">
              <div className="flex items-center justify-between gap-2 text-[12px]">
                <span className="text-[#8A93A5]">Index Fut Net</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-semibold tabular-nums text-[#F5F5F5]">
                    {formatSignedContracts(item.index_fut_net)}
                  </span>
                  <DeltaPill delta={item.index_fut_delta} />
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 text-[12px]">
                <span className="text-[#8A93A5]">Stock Fut Net</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-semibold tabular-nums text-[#F5F5F5]">
                    {formatSignedContracts(item.stock_fut_net)}
                  </span>
                  <DeltaPill delta={item.stock_fut_delta} />
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 pt-0.5 text-[12px]">
                <span className="text-[#8A93A5]">Opt Net Bias</span>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] tabular-nums text-[#8A93A5]">
                    CE {formatSignedContracts(item.index_call_net)} / PE{" "}
                    {formatSignedContracts(item.index_put_net)}
                  </span>
                  <span
                    className={`text-[11px] font-semibold ${getBiasTextClass(
                      item.opt_net_bias
                    )}`}
                  >
                    {item.opt_net_bias}
                  </span>
                </div>
              </div>

              {item.cash_net_cr !== null && (
                <div className="flex items-center justify-between gap-2 border-t border-[#1E2430] pt-2 text-[12px]">
                  <span className="text-[#8A93A5]">Daily Cash Net (₹ Cr)</span>
                  <span
                    className={`font-semibold tabular-nums ${
                      item.cash_net_cr >= 0
                        ? "text-[#10B981]"
                        : "text-[#EF4444]"
                    }`}
                  >
                    {formatCashCr(item.cash_net_cr)}
                  </span>
                </div>
              )}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
