import { Activity, ArrowLeftRight } from "lucide-react";
import type { FOMarketBreadth, ParticipantPosition } from "../../lib/api";
import { InfoTooltip } from "../InfoTooltip";

interface BreadthAndDivergenceStripProps {
  participants: ParticipantPosition[];
  breadth: FOMarketBreadth | null;
  loading: boolean;
}

function formatSignedContracts(value: number): string {
  const abs = Math.abs(value).toLocaleString("en-IN");
  if (value > 0) return `+${abs}`;
  if (value < 0) return `-${abs}`;
  return "0";
}

export function BreadthAndDivergenceStrip({
  participants,
  breadth,
  loading,
}: BreadthAndDivergenceStripProps) {
  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="h-[74px] animate-pulse rounded-lg border border-[#1E2430] bg-[#0E1117]" />
        <div className="h-[74px] animate-pulse rounded-lg border border-[#1E2430] bg-[#0E1117]" />
      </div>
    );
  }

  const bullishCount = breadth?.advancers ?? 0;
  const bearishCount = breadth?.decliners ?? 0;
  const totalBreadth = bullishCount + bearishCount;
  const bullishPct =
    totalBreadth > 0 ? Math.round((bullishCount / totalBreadth) * 100) : 0;
  const bearishPct = totalBreadth > 0 ? 100 - bullishPct : 0;

  const fii = participants.find((p) => p.participant === "FII / FPI");
  const pro = participants.find((p) => p.participant === "PRO");
  const client = participants.find((p) => p.participant === "CLIENT");

  const smartMoneyNet = (fii?.index_fut_net ?? 0) + (pro?.index_fut_net ?? 0);
  const retailNet = client?.index_fut_net ?? 0;

  const isBearishDivergence = smartMoneyNet < 0 && retailNet > 0;
  const isBullishDivergence = smartMoneyNet > 0 && retailNet < 0;

  const badgeMeta = isBearishDivergence
    ? {
        label: "Divergence: Smart Money Bearish",
        cls: "bg-[#DC2626] text-white",
      }
    : isBullishDivergence
      ? {
          label: "Divergence: Smart Money Bullish",
          cls: "bg-[#16A34A] text-white",
        }
      : {
          label: "Aligned (No Divergence)",
          cls: "bg-[#334155] text-[#F8FAFC]",
        };

  const absSum = Math.max(Math.abs(smartMoneyNet) + Math.abs(retailNet), 1);
  const smartSharePct = Math.round((Math.abs(smartMoneyNet) / absSum) * 100);

  return (
    <section
      aria-label="Market Breadth and Smart Money vs Retail Divergence"
      className="grid grid-cols-1 gap-4 lg:grid-cols-2"
    >
      {/* Left: F&O Market Breadth Bar */}
      <div className="flex flex-col justify-between rounded-lg border border-[#1E2430] bg-[#0E1117] px-4 py-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Activity className="h-3.5 w-3.5 text-[#10B981]" />
            <h2 className="text-[12px] font-semibold tracking-tight text-[#F5F5F5]">
              F&amp;O Market Breadth
            </h2>
            <InfoTooltip
              title="F&O Market Breadth"
              align="left"
              content={
                breadth
                  ? `Counts how many F&O stocks closed green vs. red today (${breadth.advancers} Bullish / ${breadth.decliners} Bearish across ${breadth.total} active F&O stocks) to show overall market strength.`
                  : "Counts how many F&O stocks closed green vs. red today to show overall market strength."
              }
            />
          </div>
          <div className="flex items-center gap-3 text-[12px] font-semibold tabular-nums">
            <span className="text-[#10B981]">{bullishCount} Bullish</span>
            <span className="text-[#8A93A5]">·</span>
            <span className="text-[#EF4444]">{bearishCount} Bearish</span>
          </div>
        </div>

        <div className="mt-2.5 flex items-center gap-2.5">
          <div className="flex h-2 flex-1 overflow-hidden rounded-full bg-black">
            <div
              className="h-full bg-[#16A34A] transition-all duration-300"
              style={{ width: `${bullishPct}%` }}
            />
            <div
              className="h-full bg-[#DC2626] transition-all duration-300"
              style={{ width: `${bearishPct}%` }}
            />
          </div>
          <span className="text-[11px] font-semibold tabular-nums text-[#F5F5F5]">
            {bullishPct}% Adv
          </span>
        </div>
      </div>

      {/* Right: Smart Money vs. Retail Contrarian Meter */}
      <div className="flex flex-col justify-between rounded-lg border border-[#1E2430] bg-[#0E1117] px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <ArrowLeftRight className="h-3.5 w-3.5 text-[#F59E0B]" />
            <h2 className="text-[12px] font-semibold tracking-tight text-[#F5F5F5]">
              Smart Money vs. Retail Contrarian Meter
            </h2>
            <InfoTooltip
              title="Smart Money vs. Retail Contrarian Meter"
              align="right"
              wide
              content="Compares Smart Money (FII + Pro) index futures against Retail (Client). Divergence is active when they bet in opposite directions, and historically the market tends to move with Smart Money."
            />
          </div>
          <span
            className={`rounded px-2 py-0.5 text-[10px] font-bold ${badgeMeta.cls}`}
          >
            {badgeMeta.label}
          </span>
        </div>

        <div className="mt-2.5 flex items-center gap-3">
          <span
            className={`text-[11px] font-semibold tabular-nums ${
              smartMoneyNet >= 0 ? "text-[#10B981]" : "text-[#EF4444]"
            }`}
          >
            Smart {formatSignedContracts(smartMoneyNet)}
          </span>
          <div className="flex h-2 flex-1 overflow-hidden rounded-full bg-black">
            <div
              className={`h-full transition-all duration-300 ${
                smartMoneyNet >= 0 ? "bg-[#16A34A]" : "bg-[#DC2626]"
              }`}
              style={{ width: `${smartSharePct}%` }}
            />
            <div
              className={`h-full transition-all duration-300 ${
                retailNet >= 0 ? "bg-[#16A34A]" : "bg-[#DC2626]"
              }`}
              style={{ width: `${100 - smartSharePct}%` }}
            />
          </div>
          <span
            className={`text-[11px] font-semibold tabular-nums ${
              retailNet >= 0 ? "text-[#10B981]" : "text-[#EF4444]"
            }`}
          >
            Retail {formatSignedContracts(retailNet)}
          </span>
        </div>
      </div>
    </section>
  );
}
