import { useEffect, useMemo, useRef, useState } from "react";
import * as echarts from "echarts";
import { Activity, BarChart3, Clock, HelpCircle, Layers } from "lucide-react";
import type { IntradayIndexCard, IntradayPulseResponse } from "../../lib/api";
import { InfoTooltip } from "../InfoTooltip";
import { IndexPulseGuideModal } from "./IndexPulseGuideModal";

interface IntradayMarketPulseTabProps {
  data: IntradayPulseResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onSelectStock: (symbol: string) => void;
}

function getOrbBadge(orbStatus: IntradayIndexCard["orb_status"]): {
  label: string;
  cls: string;
} {
  switch (orbStatus) {
    case "ORB High":
    case "ORB High Breakout":
      return {
        label: "15m ORB: High",
        cls: "border-[#166534] bg-[#07150E] text-[#22C55E]",
      };
    case "ORB Low":
    case "ORB Low Breakdown":
      return {
        label: "15m ORB: Low",
        cls: "border-[#991B1B] bg-[#16080A] text-[#EF4444]",
      };
    default:
      return {
        label: "15m ORB: Inside",
        cls: "border-[#2A3242] bg-[#171B24] text-[#94A3B8]",
      };
  }
}

function getWallBadgeClass(status: string): string {
  if (status === "Call Wall Breach") {
    return "border-[#166534] bg-[#07150E] text-[#22C55E]";
  }
  if (status === "Put Wall Breakdown") {
    return "border-[#991B1B] bg-[#16080A] text-[#EF4444]";
  }
  if (status === "Near Call Wall" || status === "Near Put Wall") {
    return "border-[#B45309] bg-[#1B1408] text-[#F59E0B]";
  }
  return "border-[#253042] bg-[#0E1117] text-[#94A3B8]";
}

function getRegimeBadgeClass(
  tone: IntradayPulseResponse["nifty_vix_regime"]["tone"]
): string {
  switch (tone) {
    case "bullish":
      return "bg-[#15803D] text-white";
    case "bearish":
      return "bg-[#B91C1C] text-white";
    case "divergence":
      return "bg-[#B45309] text-white";
    default:
      return "bg-[#334155] text-[#F8FAFC]";
  }
}

function formatNum(val: number): string {
  return val.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export function IntradayMarketPulseTab({
  data,
  loading,
  error,
  onRetry,
  onSelectStock,
}: IntradayMarketPulseTabProps) {
  const [guideOpen, setGuideOpen] = useState(false);
  const contribChartRef = useRef<HTMLDivElement | null>(null);
  const contribInstanceRef = useRef<echarts.ECharts | null>(null);

  const contributorsSorted = useMemo(() => {
    if (!data) return [];
    const drags = [...data.top_drags].sort((a, b) => a.points - b.points);
    const drivers = [...data.top_drivers].sort((a, b) => a.points - b.points);
    return [...drags, ...drivers];
  }, [data]);

  useEffect(() => {
    const el = contribChartRef.current;
    if (!el || !data || contributorsSorted.length === 0) return;

    const instance =
      echarts.getInstanceByDom(el) ??
      echarts.init(el, undefined, { renderer: "canvas" });
    contribInstanceRef.current = instance;

    const maxAbs = Math.max(
      1,
      ...contributorsSorted.map((c) => Math.abs(c.points))
    );
    const bound = Math.ceil(maxAbs * 1.25 * 10) / 10;

    instance.setOption(
      {
        backgroundColor: "#0E1117",
        animationDuration: 280,
        grid: {
          top: 12,
          right: 68,
          bottom: 24,
          left: 96,
        },
        tooltip: {
          trigger: "axis",
          axisPointer: {
            type: "shadow",
            shadowStyle: { color: "rgba(255, 255, 255, 0.03)" },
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
            if (idx === undefined || !contributorsSorted[idx]) return "";
            const c = contributorsSorted[idx];
            const ptsColor = c.points >= 0 ? "#10B981" : "#EF4444";
            const chgColor = c.chg_pct >= 0 ? "#10B981" : "#EF4444";
            const ptsSign = c.points >= 0 ? "+" : "";
            const chgSign = c.chg_pct >= 0 ? "+" : "";
            return `
              <div style="min-width:210px;font-family:Inter,sans-serif;font-variant-numeric:tabular-nums;">
                <div style="display:flex;justify-content:space-between;margin-bottom:6px;padding-bottom:6px;border-bottom:1px solid #1E2430;">
                  <span style="font-weight:700;color:#F5F5F5;">${c.symbol}</span>
                  <span style="font-size:10px;color:#8A93A5;">${c.sector}</span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#8A93A5;">LTP / 1D %</span>
                  <span style="font-weight:600;color:#F5F5F5;">
                    ₹${formatNum(c.ltp)} <span style="color:${chgColor};">(${chgSign}${c.chg_pct.toFixed(2)}%)</span>
                  </span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#8A93A5;">Nifty Weight</span>
                  <span style="font-weight:600;color:#F5F5F5;">${c.weight_pct.toFixed(2)}%</span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;padding-top:4px;border-top:1px solid #1E2430;">
                  <span style="color:#8A93A5;">Points Impact</span>
                  <span style="font-weight:700;color:${ptsColor};">${ptsSign}${c.points.toFixed(2)} pts</span>
                </div>
              </div>
            `;
          },
        },
        xAxis: {
          type: "value",
          min: -bound,
          max: bound,
          splitLine: { lineStyle: { color: "#171D28" } },
          axisLine: { lineStyle: { color: "#1E2430" } },
          axisLabel: {
            color: "#8A93A5",
            fontFamily: "Inter, sans-serif",
            fontSize: 10,
            formatter: (v: number) => `${v > 0 ? "+" : ""}${v.toFixed(1)}`,
          },
        },
        yAxis: {
          type: "category",
          data: contributorsSorted.map((c) => c.symbol),
          axisTick: { show: false },
          axisLine: { lineStyle: { color: "#2A3242" } },
          axisLabel: {
            color: "#E5E7EB",
            fontFamily: "Inter, sans-serif",
            fontSize: 11,
            fontWeight: 600,
          },
        },
        series: [
          {
            type: "bar",
            barMaxWidth: 16,
            data: contributorsSorted.map((c) => ({
              value: c.points,
              symbol: c.symbol,
              itemStyle: {
                color: c.points >= 0 ? "#16A34A" : "#DC2626",
                borderRadius: c.points >= 0 ? [0, 3, 3, 0] : [3, 0, 0, 3],
              },
              label: {
                show: true,
                position: c.points >= 0 ? "right" : "left",
                color: c.points >= 0 ? "#22C55E" : "#EF4444",
                fontFamily: "Inter, sans-serif",
                fontSize: 10,
                fontWeight: 600,
                formatter: () =>
                  `${c.points >= 0 ? "+" : ""}${c.points.toFixed(2)}`,
              },
            })),
          },
        ],
      },
      true
    );

    const handleClick = (params: unknown) => {
      const p = params as { data?: { symbol?: string } };
      const sym = p?.data?.symbol;
      if (sym) onSelectStock(sym);
    };
    instance.off("click");
    instance.on("click", handleClick);

    const observer = new ResizeObserver(() => instance.resize());
    observer.observe(el);

    return () => {
      instance.off("click", handleClick);
      observer.disconnect();
    };
  }, [data, contributorsSorted, onSelectStock]);

  useEffect(() => {
    return () => {
      contribInstanceRef.current?.dispose();
      contribInstanceRef.current = null;
    };
  }, []);

  if (loading && !data) {
    return (
      <div className="panel-enter space-y-4">
        <div className="h-14 animate-pulse rounded-lg border border-[#1E2430] bg-[#0E1117]" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((idx) => (
            <div
              key={idx}
              className="h-52 animate-pulse rounded-xl border border-[#1E2430] bg-[#0E1117]"
            />
          ))}
        </div>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[3fr_2fr]">
          <div className="h-80 animate-pulse rounded-lg border border-[#1E2430] bg-[#0E1117]" />
          <div className="h-80 animate-pulse rounded-lg border border-[#1E2430] bg-[#0E1117]" />
        </div>
      </div>
    );
  }

  if (error && !data) {
    return (
      <div className="panel-enter rounded-lg border border-[#EF4444]/35 bg-[#0E1117] p-6 text-center">
        <p className="text-[12px] font-medium text-[#EF4444]">{error}</p>
        <button
          type="button"
          onClick={onRetry}
          className="pressable mt-3 cursor-pointer rounded border border-[#2A3242] bg-black px-3 py-1.5 text-[11px] font-semibold text-[#F5F5F5] hover:bg-[#171B24]"
        >
          Retry Intraday Pulse
        </button>
      </div>
    );
  }

  if (!data) return null;

  const { breadth, nifty_vix_regime } = data;
  const totalBreadth = Math.max(breadth.total, 1);
  const advPct = (breadth.advancers / totalBreadth) * 100;
  const decPct = (breadth.decliners / totalBreadth) * 100;

  const maxSectorAbs = Math.max(
    0.5,
    ...data.sectors.map((s) => Math.abs(s.chg_pct))
  );

  return (
    <div className="panel-enter space-y-4">
      {/* Top Page Title + Breadth & Regime Status Bar */}
      <section
        aria-label="Index and Market Pulse Header and Status"
        className="overflow-hidden rounded-lg border border-[#1E2430] bg-[#0E1117]"
      >
        {/* Clean Page Header Row */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E2430] px-5 py-3.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <Activity className="h-4 w-4 text-[#10B981]" />
            <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
              Index &amp; Market Pulse
            </h2>
            <button
              type="button"
              onClick={() => setGuideOpen(true)}
              className="pressable inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-[#60A5FA] hover:bg-[#171B24] hover:text-[#93C5FD]"
            >
              <HelpCircle className="h-3.5 w-3.5" />
              <span>How to read this page?</span>
            </button>
          </div>
        </div>

        {/* Status Bar Row: Session Timestamp | Nifty 50 Breadth | Nifty vs VIX Regime */}
        <div className="flex flex-col gap-3 bg-black/40 px-5 py-2.5 lg:flex-row lg:items-center lg:justify-between">
          {/* Far Left: Session & Exchange-Anchored Data Timestamp */}
          <div
            className="flex items-center gap-1.5 text-[11px] tabular-nums text-[#8A93A5]"
            title={
              data.fetched_at_ist
                ? `Fetched from upstream at ${data.fetched_at_ist}`
                : undefined
            }
          >
            <Clock className="h-3.5 w-3.5 shrink-0" />
            <span>
              Session:{" "}
              <strong className="text-[#E5E7EB]">{data.session_date}</strong> ·{" "}
              <strong className="text-[#E5E7EB]">
                {data.data_timestamp_ist || `Updated ${data.last_updated_ist}`}
              </strong>
            </span>
          </div>

          {/* Center: Nifty 50 Breadth */}
          <div className="flex flex-wrap items-center gap-3 tabular-nums">
            <div className="flex items-center gap-1.5">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                Nifty 50 Breadth
              </span>
              <InfoTooltip
                title="Nifty 50 Intraday Breadth"
                align="center"
                wide
                content="Counts how many Nifty 50 stocks are trading above vs. below previous close. Strong trend days typically show 35+ stocks moving in the same direction. Weak breadth during an index rally warns of a narrow, fragile move."
              />
            </div>
            <div className="flex items-center gap-2 text-[12px] font-semibold">
              <span className="text-[#22C55E]">
                Advancers {breadth.advancers}
              </span>
              <span className="text-[#475569]">/</span>
              <span className="text-[#EF4444]">
                Decliners {breadth.decliners}
              </span>
            </div>
            <div className="flex h-2 w-32 overflow-hidden rounded-full bg-[#1C212B]">
              <div
                className="h-full bg-[#16A34A]"
                style={{ width: `${advPct}%` }}
              />
              <div
                className="h-full bg-[#DC2626]"
                style={{ width: `${decPct}%` }}
              />
            </div>
          </div>

          {/* Far Right: Nifty vs India VIX Intraday Regime */}
          <div className="flex flex-wrap items-center gap-2 text-[12px] tabular-nums">
            <span className="font-semibold text-[#CBD5E1]">
              NIFTY{" "}
              <span
                className={
                  nifty_vix_regime.nifty_chg_pct >= 0
                    ? "text-[#22C55E]"
                    : "text-[#EF4444]"
                }
              >
                {nifty_vix_regime.nifty_chg_pct >= 0 ? "+" : ""}
                {nifty_vix_regime.nifty_chg_pct.toFixed(2)}%
              </span>
            </span>
            <span className="text-[#475569]">·</span>
            <span className="font-semibold text-[#CBD5E1]">
              VIX{" "}
              <span
                className={
                  nifty_vix_regime.vix_chg_pct <= 0
                    ? "text-[#22C55E]"
                    : "text-[#EF4444]"
                }
              >
                {nifty_vix_regime.vix_chg_pct >= 0 ? "+" : ""}
                {nifty_vix_regime.vix_chg_pct.toFixed(2)}%
              </span>
            </span>
            <span
              className={`rounded px-2 py-0.5 text-[11px] font-bold ${getRegimeBadgeClass(
                nifty_vix_regime.tone
              )}`}
            >
              {nifty_vix_regime.label}
            </span>
            <InfoTooltip
              title="Nifty vs. India VIX Intraday Regime"
              align="right"
              wide
              content={
                <div className="space-y-1.5">
                  <p className="text-[#E5E7EB]">{nifty_vix_regime.summary}</p>
                  <ul className="space-y-1 border-t border-[#1E2430] pt-2">
                    <li>
                      <strong className="text-[#22C55E]">Healthy Rally:</strong>{" "}
                      Nifty Up + VIX Down. Normal risk-on buying.
                    </li>
                    <li>
                      <strong className="text-[#EF4444]">
                        Hedging Selloff:
                      </strong>{" "}
                      Nifty Down + VIX Up. Traders bidding up Put protection.
                    </li>
                    <li>
                      <strong className="text-[#F59E0B]">
                        Call Buying / Event Hedge:
                      </strong>{" "}
                      Nifty Up + VIX Up. Aggressive Call demand or event hedging.
                    </li>
                    <li>
                      <strong className="text-[#CBD5E1]">
                        Controlled Drift:
                      </strong>{" "}
                      Nifty Down + VIX Down. Orderly pullback with option writers
                      in control.
                    </li>
                  </ul>
                </div>
              }
            />
          </div>
        </div>
      </section>

      {/* Middle Row: 4-Column Index F&O Intraday Deck */}
      <section
        aria-label="Index Intraday F&O Cards"
        className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
      >
        {data.indices.map((idx) => {
          const isUp = idx.chg_pct >= 0;
          const orbMeta = getOrbBadge(idx.orb_status);
          // Map track onto [-1.5σ, +1.5σ] so +/-1.0σ sit cleanly at 16.67% and 83.33%
          const clampedSigma = Math.max(-1.5, Math.min(1.5, idx.sigma_multiple));
          const spotDotPct = Math.max(
            2.5,
            Math.min(97.5, ((clampedSigma + 1.5) / 3.0) * 100)
          );
          const absSigma = Math.abs(idx.sigma_multiple);
          const isExpansion = absSigma >= 1.0;
          const sigmaColor = isExpansion
            ? "text-[#F59E0B]"
            : "text-[#CBD5E1]";

          return (
            <div
              key={idx.symbol}
              className="flex flex-col justify-between rounded-xl border border-[#1E2430] bg-[#0E1117] p-4"
            >
              <div>
                {/* Header */}
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-[14px] font-bold tracking-tight text-[#F5F5F5]">
                    {idx.symbol}
                  </h3>
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`rounded border px-2 py-0.5 text-[10px] font-bold ${orbMeta.cls}`}
                    >
                      {orbMeta.label}
                    </span>
                    <InfoTooltip
                      title="15m Opening Range Breakout (ORB)"
                      align="right"
                      wide
                      content={
                        <div className="space-y-2 text-[11px] leading-relaxed text-[#CBD5E1]">
                          <p>
                            15-Minute Opening Range Breakout (9:15 to 9:30 AM IST). Shows whether
                            price has broken above the opening 15m high, below the opening 15m low,
                            or remains inside the opening range.
                          </p>
                          {idx.orb_high != null && idx.orb_low != null && (
                            <div className="flex items-center justify-between gap-3 rounded border border-[#1E2430] bg-black px-2.5 py-1.5 text-[11px] tabular-nums">
                              <span className="text-[#94A3B8]">
                                ORB High:{" "}
                                <strong className="font-semibold text-[#22C55E]">
                                  {idx.orb_high.toLocaleString("en-IN", {
                                    minimumFractionDigits: 2,
                                    maximumFractionDigits: 2,
                                  })}
                                </strong>
                              </span>
                              <span className="text-[#94A3B8]">
                                ORB Low:{" "}
                                <strong className="font-semibold text-[#EF4444]">
                                  {idx.orb_low.toLocaleString("en-IN", {
                                    minimumFractionDigits: 2,
                                    maximumFractionDigits: 2,
                                  })}
                                </strong>
                              </span>
                            </div>
                          )}
                        </div>
                      }
                    />
                  </div>
                </div>

                {/* Price Row */}
                <div className="mt-2 flex items-baseline gap-2 tabular-nums">
                  <span className="text-[20px] font-bold tracking-tight text-[#FFFFFF]">
                    {formatNum(idx.ltp)}
                  </span>
                  <span
                    className={`text-[12px] font-semibold ${
                      isUp ? "text-[#22C55E]" : "text-[#EF4444]"
                    }`}
                  >
                    {isUp ? "+" : ""}
                    {formatNum(idx.chg_pts)} ({isUp ? "+" : ""}
                    {idx.chg_pct.toFixed(2)}%)
                  </span>
                </div>

                {/* 1-Sigma Expected Move Track */}
                <div className="mt-3.5">
                  <div className="flex items-center justify-between gap-1 text-[11px] tabular-nums">
                    <div className="flex items-center gap-1 text-[#94A3B8]">
                      <span>
                        1σ Move (±{idx.daily_sigma_pct.toFixed(2)}%)
                      </span>
                      <InfoTooltip
                        title="1-Sigma Daily Expected Move"
                        align="left"
                        wide
                        content={
                          <div className="space-y-1.5">
                            <p>
                              Calculated as Prev Close x (Monthly ATM IV / sqrt(252)). Represents
                              the ~68% expected single-day price range using{" "}
                              {idx.atm_iv ? `${idx.atm_iv.toFixed(2)}% Monthly ATM IV` : "India VIX"}.{" "}
                              Uses the current monthly expiry ATM IV benchmark so weekly expiry
                              decay does not distort daily ranges.
                            </p>
                            <p className="border-t border-[#1E2430] pt-1.5 text-[#CBD5E1]">
                              <strong className="font-semibold text-[#F5F5F5]">
                                Actionable read:
                              </strong>{" "}
                              Staying inside +/-1.0σ favors range-bound option selling; breaking
                              past +/-1.0σ warns of trend expansion.
                            </p>
                          </div>
                        }
                      />
                    </div>
                    <span className={`font-bold ${sigmaColor}`}>
                      {idx.sigma_multiple >= 0 ? "+" : ""}
                      {idx.sigma_multiple.toFixed(2)}σ
                    </span>
                  </div>

                  <div className="relative mt-2 h-2.5 w-full rounded-full border border-[#1E2430] bg-[#080B10]">
                    {/* Inner [-1.0σ, +1.0σ] expected zone */}
                    <div
                      aria-hidden="true"
                      className="absolute inset-y-0 bg-[#1B2230]"
                      style={{ left: "16.67%", width: "66.66%" }}
                    />
                    {/* Active move fill from 0σ center */}
                    <div
                      className={`absolute inset-y-0 ${
                        isExpansion
                          ? "bg-[#F59E0B]/80"
                          : idx.sigma_multiple >= 0
                            ? "bg-[#16A34A]/80"
                            : "bg-[#DC2626]/80"
                      }`}
                      style={{
                        left: `${Math.min(50, spotDotPct)}%`,
                        width: `${Math.abs(spotDotPct - 50)}%`,
                      }}
                    />
                    {/* -1.0σ boundary tick at 16.67% */}
                    <div
                      aria-hidden="true"
                      className="absolute top-[-3px] bottom-[-3px] left-[16.67%] w-px -translate-x-1/2 bg-[#475569]"
                    />
                    {/* 0σ Prev Close center tick */}
                    <div
                      aria-hidden="true"
                      title="Prev Close (0σ)"
                      className="absolute top-[-4px] bottom-[-4px] left-1/2 w-px -translate-x-1/2 bg-[#64748B]"
                    />
                    {/* +1.0σ boundary tick at 83.33% */}
                    <div
                      aria-hidden="true"
                      className="absolute top-[-3px] bottom-[-3px] left-[83.33%] w-px -translate-x-1/2 bg-[#475569]"
                    />
                    {/* Live spot marker */}
                    <div
                      aria-hidden="true"
                      className={`absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 ${
                        isExpansion
                          ? "border-[#F59E0B] bg-[#FEF3C7] shadow-[0_0_8px_rgba(245,158,11,0.85)]"
                          : idx.sigma_multiple >= 0
                            ? "border-[#22C55E] bg-white"
                            : "border-[#EF4444] bg-white"
                      }`}
                      style={{ left: `${spotDotPct}%` }}
                    />
                  </div>

                  <div className="relative mt-2 h-4 text-[10px] tabular-nums text-[#8A93A5]">
                    <span className="absolute left-[16.67%] -translate-x-1/3 whitespace-nowrap">
                      -1σ: {formatNum(idx.lower_1sigma)}
                    </span>
                    <span className="absolute left-1/2 -translate-x-1/2 text-[9px] text-[#64748B]">
                      0σ
                    </span>
                    <span className="absolute right-[16.67%] translate-x-1/3 whitespace-nowrap">
                      +1σ: {formatNum(idx.upper_1sigma)}
                    </span>
                  </div>
                </div>
              </div>

              {/* Bottom Settled OI Wall Strip */}
              <div className="mt-3 rounded-lg border border-[#1E2430] bg-[#080B10] px-2.5 py-2">
                <div className="flex items-center justify-between gap-1.5">
                  <div className="flex items-center gap-1">
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                      Settled OI Walls
                    </span>
                    <InfoTooltip
                      title="Settled EOD OI Walls (Intraday Reference)"
                      align="left"
                      wide
                      content="Uses the latest settled Bhavcopy strikes with the highest Call OI (resistance) and Put OI (support). If live price approaches a wall on weak momentum, it often stalls or reverses. If live price breaks past a wall, trapped option writers may hedge and accelerate the move."
                    />
                  </div>
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[9px] font-bold ${getWallBadgeClass(
                      idx.wall_status
                    )}`}
                  >
                    {idx.wall_status}
                  </span>
                </div>
                <div className="mt-1.5 grid grid-cols-2 gap-2 text-[11px] tabular-nums">
                  <div>
                    <span className="text-[#8A93A5]">Put </span>
                    <span className="font-semibold text-[#22C55E]">
                      {idx.put_wall !== null
                        ? idx.put_wall.toLocaleString("en-IN")
                        : "--"}
                    </span>
                    {idx.put_wall_dist_pct !== null && (
                      <span className="ml-1 text-[10px] text-[#8A93A5]">
                        ({idx.put_wall_dist_pct >= 0 ? "+" : ""}
                        {idx.put_wall_dist_pct.toFixed(2)}%)
                      </span>
                    )}
                  </div>
                  <div className="text-right">
                    <span className="text-[#8A93A5]">Call </span>
                    <span className="font-semibold text-[#EF4444]">
                      {idx.call_wall !== null
                        ? idx.call_wall.toLocaleString("en-IN")
                        : "--"}
                    </span>
                    {idx.call_wall_dist_pct !== null && (
                      <span className="ml-1 text-[10px] text-[#8A93A5]">
                        ({idx.call_wall_dist_pct >= 0 ? "+" : ""}
                        {idx.call_wall_dist_pct.toFixed(2)}%)
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </section>

      {/* Bottom Row: 60% Nifty 50 Points Contributors | 40% Intraday Sector Momentum */}
      <section
        aria-label="Index Contributors and Sector Momentum"
        className="grid grid-cols-1 gap-4 lg:grid-cols-[3fr_2fr]"
      >
        {/* Left: Nifty 50 Points Contributors */}
        <div className="flex flex-col rounded-lg border border-[#1E2430] bg-[#0E1117]">
          <div className="flex items-center justify-between border-b border-[#1E2430] px-5 py-3.5">
            <div className="flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-[#10B981]" />
              <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
                Nifty 50 Points Contributors
              </h2>
              <InfoTooltip
                title="Nifty 50 Points Contributors"
                align="left"
                wide
                content="Estimates each constituent's exact index point impact using Nifty Prev Close x Indicative Nifty Weight % x Intraday Stock Return %. Click any bar to inspect its F&O OI chain."
              />
            </div>
            <span className="text-[11px] text-[#8A93A5]">
              Top 6 Drivers &amp; Drags · Click bar for OI Radar
            </span>
          </div>

          <div className="p-4">
            {contributorsSorted.length === 0 ? (
              <div className="flex h-[320px] items-center justify-center text-[12px] text-[#8A93A5]">
                No constituent point contribution data available.
              </div>
            ) : (
              <div ref={contribChartRef} className="h-[320px] w-full" />
            )}
          </div>
        </div>

        {/* Right: Intraday Sector Momentum */}
        <div className="flex flex-col rounded-lg border border-[#1E2430] bg-[#0E1117]">
          <div className="flex items-center justify-between border-b border-[#1E2430] px-5 py-3.5">
            <div className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-[#F59E0B]" />
              <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
                Intraday Sector Momentum
              </h2>
              <InfoTooltip
                title="Intraday Sector Momentum"
                align="right"
                wide
                content="Ranks the 8 core NSE sectoral indices by live session % change. Focus long setups on stocks inside the top 2 leading sectors and short setups inside the weakest sectors."
              />
            </div>
            <span className="text-[11px] text-[#8A93A5]">8 NSE Sectors</span>
          </div>

          <div className="divide-y divide-[#1E2430] px-5 py-1">
            {data.sectors.map((sec) => {
              const isUp = sec.chg_pct >= 0;
              const barPct = Math.min(
                100,
                (Math.abs(sec.chg_pct) / maxSectorAbs) * 100
              );
              return (
                <div
                  key={sec.name}
                  className="grid grid-cols-[minmax(0,1fr)_96px_68px] items-center gap-3 py-2.5 text-[12px] tabular-nums"
                >
                  <div className="min-w-0">
                    <div className="truncate font-semibold text-[#F5F5F5]">
                      {sec.name}
                    </div>
                    <div className="text-[10px] text-[#8A93A5]">
                      {formatNum(sec.ltp)}
                    </div>
                  </div>

                  <div className="flex h-2 w-full items-center overflow-hidden rounded-full bg-[#1C212B]">
                    <div
                      className={`h-full rounded-full ${
                        isUp ? "bg-[#16A34A]" : "bg-[#DC2626]"
                      }`}
                      style={{ width: `${Math.max(4, barPct)}%` }}
                    />
                  </div>

                  <span
                    className={`text-right font-bold ${
                      isUp ? "text-[#22C55E]" : "text-[#EF4444]"
                    }`}
                  >
                    {isUp ? "+" : ""}
                    {sec.chg_pct.toFixed(2)}%
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <IndexPulseGuideModal
        open={guideOpen}
        onClose={() => setGuideOpen(false)}
      />
    </div>
  );
}
