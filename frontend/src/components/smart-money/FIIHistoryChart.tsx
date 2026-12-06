import { useEffect, useMemo, useRef, useState } from "react";
import * as echarts from "echarts";
import { HelpCircle, LineChart } from "lucide-react";
import type { FIIHistoryPoint } from "../../lib/api";
import { InfoTooltip } from "../InfoTooltip";
import { FiiHistoryGuideModal } from "./FiiHistoryGuideModal";

interface FIIHistoryChartProps {
  points: FIIHistoryPoint[];
  loading: boolean;
}

type HistoryViewMode = "net" | "change";

function formatContractsCompact(val: number): string {
  const abs = Math.abs(val);
  const sign = val < 0 ? "-" : val > 0 ? "+" : "";
  if (abs >= 1_00_000) return `${sign}${(abs / 1_00_000).toFixed(2)}L`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${sign}${Math.round(abs)}`;
}

function formatShortDate(iso: string): string {
  const dt = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
}

interface TakeawaySummary {
  verdict:
    | "Bullish Flow"
    | "Bearish Flow"
    | "Short Covering Bounce"
    | "Long Unwinding"
    | "Mixed / Sideways";
  badgeClass: string;
  text: string;
}

function computeTakeaway(points: FIIHistoryPoint[]): TakeawaySummary | null {
  if (points.length === 0) return null;

  const latest = points[points.length - 1];
  const baseIdx = Math.max(0, points.length - 6);
  const fii5dDelta = latest.fii_idx_fut_net - points[baseIdx].fii_idx_fut_net;

  const fiiNet = latest.fii_idx_fut_net;
  const fii1d = latest.fii_idx_fut_chg;
  const clientNet = latest.client_idx_fut_net;
  const clientOpp =
    (fiiNet < 0 && clientNet > 0) || (fiiNet > 0 && clientNet < 0);

  const fiiNetStr = formatContractsCompact(fiiNet);
  const fii5dStr = formatContractsCompact(fii5dDelta);
  const fii1dStr = formatContractsCompact(fii1d);
  const clientNetStr = formatContractsCompact(clientNet);

  if (fiiNet < 0 && fii5dDelta > 3000) {
    return {
      verdict: "Short Covering Bounce",
      badgeClass: "bg-[#059669] text-white",
      text: `FIIs are still net short (${fiiNetStr}), but trimmed shorts by ${fii5dStr} contracts over the last 5 sessions (${fii1dStr} today). Sustained short covering often supports upward moves in Nifty.`,
    };
  }

  if (fiiNet >= 0 && fii5dDelta >= 2000) {
    return {
      verdict: "Bullish Flow",
      badgeClass: "bg-[#16A34A] text-white",
      text: `FIIs hold net longs (${fiiNetStr}) and added ${fii5dStr} contracts over the last 5 sessions (${fii1dStr} today), while Retail Clients sit at ${clientNetStr}. ${
        clientOpp
          ? "Opposing retail positioning typically favors the FII direction."
          : "Steady institutional buying favors trend continuation."
      }`,
    };
  }

  if (fiiNet > 0 && fii5dDelta < -3000) {
    return {
      verdict: "Long Unwinding",
      badgeClass: "bg-[#D97706] text-black",
      text: `FIIs remain net long (${fiiNetStr}), but cut ${fii5dStr} contracts over the last 5 sessions (${fii1dStr} today). Trimming longs near highs signals cooling upside momentum.`,
    };
  }

  if (fiiNet < 0 && fii5dDelta <= -2000) {
    return {
      verdict: "Bearish Flow",
      badgeClass: "bg-[#DC2626] text-white",
      text: `FIIs remain net short (${fiiNetStr}) and added fresh shorts (${fii5dStr} over 5 sessions, ${fii1dStr} today), while Retail Clients stay net ${
        clientNet >= 0 ? "long" : "short"
      } (${clientNetStr}). ${
        clientOpp
          ? "Opposing retail positioning typically favors the FII direction."
          : "Expanding FII shorts keep pressure on Nifty rallies."
      }`,
    };
  }

  return {
    verdict: "Mixed / Sideways",
    badgeClass: "border border-[#2A3242] bg-[#1C212B] text-[#E5E7EB]",
    text: `FIIs hold ${fiiNetStr} net index futures (${fii5dStr} over 5 sessions, ${fii1dStr} today), while Retail Clients sit at ${clientNetStr}. Positioning shows balanced two-way activity right now.`,
  };
}

export function FIIHistoryChart({ points, loading }: FIIHistoryChartProps) {
  const [viewMode, setViewMode] = useState<HistoryViewMode>("net");
  const [showRetail, setShowRetail] = useState(false);
  const [guideOpen, setGuideOpen] = useState(false);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const instanceRef = useRef<echarts.ECharts | null>(null);

  const takeaway = useMemo(() => computeTakeaway(points), [points]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || loading || points.length === 0) return;

    const instance =
      echarts.getInstanceByDom(el) ??
      echarts.init(el, undefined, { renderer: "canvas" });
    instanceRef.current = instance;

    const dates = points.map((p) => formatShortDate(p.date));
    const fiiBars = points.map((p) => {
      const val = viewMode === "net" ? p.fii_idx_fut_net : p.fii_idx_fut_chg;
      return {
        value: val,
        itemStyle: {
          color: val >= 0 ? "#10B981" : "#EF4444",
          borderRadius: val >= 0 ? [3, 3, 0, 0] : [0, 0, 3, 3],
        },
      };
    });
    const niftyLine = points.map((p) => p.nifty_close);
    const clientLine = points.map((p) =>
      viewMode === "net" ? p.client_idx_fut_net : p.client_idx_fut_chg
    );

    const series: echarts.SeriesOption[] = [
      {
        name:
          viewMode === "net"
            ? "FII Net Index Futures"
            : "FII Daily Net Buy/Sell",
        type: "bar",
        yAxisIndex: 0,
        barMaxWidth: 26,
        data: fiiBars,
      },
      {
        name: "Nifty 50 Close",
        type: "line",
        yAxisIndex: 1,
        smooth: 0.15,
        symbol: "circle",
        symbolSize: 5,
        lineStyle: {
          color: "#F5F5F5",
          width: 2,
        },
        itemStyle: {
          color: "#F5F5F5",
          borderColor: "#0E1117",
          borderWidth: 1,
        },
        data: niftyLine,
      },
    ];

    if (showRetail) {
      series.push({
        name:
          viewMode === "net"
            ? "Retail (Client) Net"
            : "Retail (Client) Daily Chg",
        type: "line",
        yAxisIndex: 0,
        smooth: 0.15,
        symbol: "none",
        lineStyle: {
          color: "#F59E0B",
          width: 1.8,
          type: "dashed",
        },
        itemStyle: {
          color: "#F59E0B",
        },
        data: clientLine,
      });
    }

    instance.setOption(
      {
        backgroundColor: "#0E1117",
        animationDuration: 260,
        grid: {
          top: 44,
          right: 72,
          bottom: 28,
          left: 68,
        },
        tooltip: {
          trigger: "axis",
          axisPointer: {
            type: "shadow",
            shadowStyle: {
              color: "rgba(255, 255, 255, 0.03)",
            },
          },
          backgroundColor: "#0E1117",
          borderColor: "#2A3242",
          borderWidth: 1,
          padding: [10, 12],
          textStyle: {
            color: "#F5F5F5",
            fontFamily: "Inter, sans-serif",
            fontSize: 12,
          },
          formatter: (params: unknown) => {
            const list = params as { dataIndex?: number }[];
            const idx = list?.[0]?.dataIndex;
            if (idx === undefined || !points[idx]) return "";
            const p = points[idx];
            const nColor = p.nifty_chg_pct >= 0 ? "#10B981" : "#EF4444";
            const nSign = p.nifty_chg_pct >= 0 ? "+" : "";
            const fiiColor = p.fii_idx_fut_net >= 0 ? "#10B981" : "#EF4444";
            const fiiChgColor = p.fii_idx_fut_chg >= 0 ? "#10B981" : "#EF4444";
            const clientColor =
              p.client_idx_fut_net >= 0 ? "#10B981" : "#EF4444";
            const clientChgColor =
              p.client_idx_fut_chg >= 0 ? "#10B981" : "#EF4444";
            return `
              <div style="min-width:236px;font-family:Inter,sans-serif;font-variant-numeric:tabular-nums;">
                <div style="font-weight:700;color:#F5F5F5;margin-bottom:6px;padding-bottom:6px;border-bottom:1px solid #1E2430;">
                  ${formatShortDate(p.date)} (${p.date})
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#E5E7EB;">Nifty 50 Close</span>
                  <span style="font-weight:600;color:#F5F5F5;">
                    ${p.nifty_close.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    <span style="color:${nColor};">(${nSign}${p.nifty_chg_pct.toFixed(2)}%)</span>
                  </span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#8A93A5;">FII Net OI (1D Chg)</span>
                  <span style="font-weight:600;color:${fiiColor};">
                    ${p.fii_idx_fut_net.toLocaleString("en-IN")}
                    <span style="color:${fiiChgColor};">(${formatContractsCompact(p.fii_idx_fut_chg)})</span>
                  </span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;padding-top:4px;border-top:1px solid #1E2430;">
                  <span style="color:#F59E0B;">Client Net OI (1D Chg)</span>
                  <span style="font-weight:600;color:${clientColor};">
                    ${p.client_idx_fut_net.toLocaleString("en-IN")}
                    <span style="color:${clientChgColor};">(${formatContractsCompact(p.client_idx_fut_chg)})</span>
                  </span>
                </div>
              </div>
            `;
          },
        },
        xAxis: {
          type: "category",
          data: dates,
          axisLine: { lineStyle: { color: "#1E2430" } },
          axisTick: { show: false },
          axisLabel: {
            color: "#8A93A5",
            fontFamily: "Inter, sans-serif",
            fontSize: 10,
          },
        },
        yAxis: [
          {
            type: "value",
            name: "Contracts",
            nameLocation: "end",
            nameGap: 16,
            nameTextStyle: {
              color: "#8A93A5",
              fontSize: 10,
              fontFamily: "Inter, sans-serif",
              fontWeight: 500,
            },
            splitLine: { lineStyle: { color: "#171D28" } },
            axisLine: { show: false },
            axisLabel: {
              color: "#8A93A5",
              fontFamily: "Inter, sans-serif",
              fontSize: 10,
              formatter: (val: number) => formatContractsCompact(val),
            },
          },
          {
            type: "value",
            name: "Nifty 50",
            nameLocation: "end",
            nameGap: 16,
            scale: true,
            nameTextStyle: {
              color: "#E5E7EB",
              fontSize: 10,
              fontFamily: "Inter, sans-serif",
              fontWeight: 500,
            },
            splitLine: { show: false },
            axisLine: { show: false },
            axisLabel: {
              color: "#E5E7EB",
              fontFamily: "Inter, sans-serif",
              fontSize: 10,
              formatter: (val: number) => val.toLocaleString("en-IN"),
            },
          },
        ],
        series,
      },
      true
    );

    const observer = new ResizeObserver(() => {
      instance.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
    };
  }, [points, loading, showRetail, viewMode]);

  useEffect(() => {
    return () => {
      instanceRef.current?.dispose();
      instanceRef.current = null;
    };
  }, []);

  return (
    <section
      aria-label="FII OI in Index Futures vs. Nifty 50 History"
      className="rounded-lg border border-[#1E2430] bg-[#0E1117]"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E2430] px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-2">
          <LineChart className="h-4 w-4 text-[#10B981]" />
          <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
            FII OI in Index Futures vs. Nifty 50
          </h2>
          <InfoTooltip
            title="FII OI in Index Futures"
            align="left"
            wide
            content="Tracks institutional index futures positioning against Nifty 50. Watch the direction of change across sessions for early trend shifts."
          />
          <button
            type="button"
            onClick={() => setGuideOpen(true)}
            className="pressable inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-[#60A5FA] hover:bg-[#171B24] hover:text-[#93C5FD]"
          >
            <HelpCircle className="h-3.5 w-3.5" />
            <span>How to read this?</span>
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Segmented Toggle: Net OI | Daily Change */}
          <div className="relative grid grid-cols-2 rounded border border-[#1E2430] bg-black p-0.5">
            <div
              aria-hidden="true"
              className="segmented-pill pointer-events-none absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-[3px] bg-[#F5F5F5]"
              style={{
                transform: `translate3d(${viewMode === "net" ? 0 : 100}%, 0, 0)`,
              }}
            />
            {(
              [
                { id: "net", label: "Net OI" },
                { id: "change", label: "Daily Change" },
              ] as const
            ).map((item) => {
              const active = viewMode === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setViewMode(item.id)}
                  className={`pressable relative z-10 cursor-pointer whitespace-nowrap px-2.5 py-0.5 text-[11px] ${
                    active
                      ? "font-bold text-black"
                      : "font-medium text-[#8A93A5] hover:text-[#F5F5F5]"
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={() => setShowRetail((prev) => !prev)}
            aria-pressed={showRetail}
            className={`pressable inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium transition-colors duration-150 ${
              showRetail
                ? "border-[#F59E0B]/60 bg-[#1B1408] font-semibold text-[#F59E0B]"
                : "border-[#1E2430] bg-black text-[#8A93A5] hover:border-[#2A3242] hover:text-[#F5F5F5]"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                showRetail ? "bg-[#F59E0B]" : "bg-[#4B5563]"
              }`}
            />
            <span>Show Retail (Client)</span>
          </button>
        </div>
      </div>

      <div className="px-4 pt-3 pb-3.5">
        {loading ? (
          <div className="h-[310px] w-full animate-pulse rounded bg-[#171B24]" />
        ) : points.length === 0 ? (
          <div className="flex h-[310px] items-center justify-center text-[12px] text-[#8A93A5]">
            No FII participant history available yet. Run Sync Data to backfill.
          </div>
        ) : (
          <div ref={containerRef} className="h-[310px] w-full" />
        )}

        {/* Legend Row */}
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-[#8A93A5]">
          <div className="flex flex-wrap items-center gap-4">
            <span className="inline-flex items-center gap-1.5 text-[#10B981]">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#10B981]" />
              {viewMode === "net"
                ? "FII Net Long (Contracts)"
                : "FII Net Buying (1D Chg)"}
            </span>
            <span className="inline-flex items-center gap-1.5 text-[#EF4444]">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#EF4444]" />
              {viewMode === "net"
                ? "FII Net Short (Contracts)"
                : "FII Net Selling (1D Chg)"}
            </span>
            <span className="inline-flex items-center gap-1.5 text-[#F5F5F5]">
              <span className="h-0.5 w-4 bg-[#F5F5F5]" />
              Nifty 50 Close (Right Axis)
            </span>
            {showRetail && (
              <span className="inline-flex items-center gap-1.5 text-[#F59E0B]">
                <span className="h-0.5 w-4 border-t-2 border-dashed border-[#F59E0B]" />
                {viewMode === "net"
                  ? "Retail (Client) Net"
                  : "Retail (Client) 1D Chg"}
              </span>
            )}
          </div>
          <span className="tabular-nums text-[10px] text-[#8A93A5]">
            {points.length > 0
              ? `${points[0].date} to ${points[points.length - 1].date} (${points.length} sessions)`
              : ""}
          </span>
        </div>

        {/* Dynamic Auto-Generated Takeaway Strip */}
        {!loading && takeaway && (
          <div className="mt-3 flex flex-wrap items-start gap-2.5 border-t border-[#1E2430] pt-3 text-[12px]">
            <span
              className={`shrink-0 rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${takeaway.badgeClass}`}
            >
              {takeaway.verdict}
            </span>
            <p className="leading-relaxed text-[#E5E7EB]">{takeaway.text}</p>
          </div>
        )}
      </div>

      <FiiHistoryGuideModal
        open={guideOpen}
        onClose={() => setGuideOpen(false)}
      />
    </section>
  );
}
