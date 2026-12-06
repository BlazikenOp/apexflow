import { useEffect, useMemo, useRef, useState } from "react";
import * as echarts from "echarts";
import { BarChart3, HelpCircle, Minus, Plus, RotateCcw } from "lucide-react";
import type { OIRadarResponse, StrikeOIItem } from "../../lib/api";
import {
  formatCompactOI,
  formatSignedOI,
  getPcrMeta,
} from "../../lib/oiUtils";
import { InfoTooltip } from "../InfoTooltip";
import { OiGuideModal } from "../OiGuideModal";

interface DivergingOIChartProps {
  data: OIRadarResponse | null;
  strikes: StrikeOIItem[];
  minStrike: number | null;
  maxStrike: number | null;
  availableMinStrike: number | null;
  availableMaxStrike: number | null;
  onStepMin: (direction: -1 | 1) => void;
  onStepMax: (direction: -1 | 1) => void;
  onResetRange: () => void;
  loading: boolean;
}

type OIMode = "total" | "change";

function createStripeCanvas(
  bgHex: string,
  stripeHex: string
): HTMLCanvasElement | string {
  if (typeof document === "undefined") return bgHex;
  const canvas = document.createElement("canvas");
  canvas.width = 8;
  canvas.height = 8;
  const ctx = canvas.getContext("2d");
  if (!ctx) return bgHex;
  ctx.fillStyle = bgHex;
  ctx.fillRect(0, 0, 8, 8);
  ctx.strokeStyle = stripeHex;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(-2, 6);
  ctx.lineTo(6, -2);
  ctx.moveTo(0, 8);
  ctx.lineTo(8, 0);
  ctx.moveTo(2, 10);
  ctx.lineTo(10, 2);
  ctx.stroke();
  return canvas;
}

function formatStrikeLabel(item: StrikeOIItem): string {
  const base = Number.isInteger(item.strike)
    ? item.strike.toFixed(0)
    : item.strike.toFixed(1);
  const tags: string[] = [];
  if (item.is_atm) tags.push("{atm|ATM}");
  if (item.is_put_wall) tags.push("{pw|PW}");
  if (item.is_call_wall) tags.push("{cw|CW}");
  if (item.is_max_pain) tags.push("{mp|MP}");
  return tags.length > 0 ? `${tags.join(" ")}  ${base}` : base;
}

export function DivergingOIChart({
  data,
  strikes,
  minStrike,
  maxStrike,
  availableMinStrike,
  availableMaxStrike,
  onStepMin,
  onStepMax,
  onResetRange,
  loading,
}: DivergingOIChartProps) {
  const [mode, setMode] = useState<OIMode>("total");
  const [overlayChg, setOverlayChg] = useState(true);
  const [guideOpen, setGuideOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const instanceRef = useRef<echarts.ECharts | null>(null);

  const stripePatterns = useMemo(
    () => ({
      put: createStripeCanvas("#064E3B", "#34D399"),
      call: createStripeCanvas("#7F1D1D", "#FCA5A5"),
    }),
    []
  );

  const chartHeight = Math.max(460, strikes.length * 20);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || loading || !data || strikes.length === 0) return;

    const instance =
      echarts.getInstanceByDom(el) ??
      echarts.init(el, undefined, { renderer: "canvas" });
    instanceRef.current = instance;

    const yLabels = strikes.map((s) => formatStrikeLabel(s));
    const useOverlay = mode === "total" && overlayChg;

    const markLines: Array<Record<string, unknown>> = [];
    strikes.forEach((s, idx) => {
      if (s.is_call_wall) {
        markLines.push({
          yAxis: idx,
          lineStyle: {
            color: "#EF4444",
            type: "dashed",
            width: 1,
            opacity: 0.7,
          },
          label: { show: false },
        });
      }
      if (s.is_put_wall) {
        markLines.push({
          yAxis: idx,
          lineStyle: {
            color: "#10B981",
            type: "dashed",
            width: 1,
            opacity: 0.7,
          },
          label: { show: false },
        });
      }
      if (s.is_atm) {
        markLines.push({
          yAxis: idx,
          lineStyle: {
            color: "#9CA3AF",
            type: "dashed",
            width: 1,
            opacity: 0.5,
          },
          label: { show: false },
        });
      }
    });

    const makePutWallLabel = (rawTotal: number, pos: "left" | "right") => ({
      show: true,
      position: pos,
      distance: 6,
      formatter: `PUT WALL · ${
        mode === "total" ? formatCompactOI(rawTotal) : formatSignedOI(rawTotal)
      }`,
      color: "#6EE7B7",
      fontFamily: "Inter, sans-serif",
      fontSize: 10,
      fontWeight: 700,
      backgroundColor: "#062116",
      borderColor: "#10B981",
      borderWidth: 1,
      borderRadius: 3,
      padding: [2, 5],
    });

    const makeCallWallLabel = (rawTotal: number, pos: "left" | "right") => ({
      show: true,
      position: pos,
      distance: 6,
      formatter: `CALL WALL · ${
        mode === "total" ? formatCompactOI(rawTotal) : formatSignedOI(rawTotal)
      }`,
      color: "#FCA5A5",
      fontFamily: "Inter, sans-serif",
      fontSize: 10,
      fontWeight: 700,
      backgroundColor: "#240B10",
      borderColor: "#EF4444",
      borderWidth: 1,
      borderRadius: 3,
      padding: [2, 5],
    });

    let maxAbs = 1;
    for (const s of strikes) {
      if (useOverlay) {
        maxAbs = Math.max(
          maxAbs,
          s.put_oi + Math.max(-s.put_oi_chg, 0),
          s.call_oi + Math.max(-s.call_oi_chg, 0)
        );
      } else if (mode === "total") {
        maxAbs = Math.max(maxAbs, s.put_oi, s.call_oi);
      } else {
        maxAbs = Math.max(
          maxAbs,
          Math.abs(s.put_oi_chg),
          Math.abs(s.call_oi_chg)
        );
      }
    }
    const bound = Math.ceil(maxAbs * 1.44);

    const series: echarts.SeriesOption[] = [];

    if (useOverlay) {
      const putBaseData: Record<string, unknown>[] = [];
      const putAddedData: Record<string, unknown>[] = [];
      const putUnwoundData: Record<string, unknown>[] = [];
      const callBaseData: Record<string, unknown>[] = [];
      const callAddedData: Record<string, unknown>[] = [];
      const callUnwoundData: Record<string, unknown>[] = [];

      for (const s of strikes) {
        const pTot = s.put_oi;
        const pChg = s.put_oi_chg;
        const pAdded = pChg > 0 ? Math.min(pChg, pTot) : 0;
        const pBase = pChg > 0 ? Math.max(pTot - pAdded, 0) : pTot;
        const pUnwound = pChg < 0 ? Math.abs(pChg) : 0;
        const pOuter = pUnwound > 0 ? "unwound" : pAdded > 0 ? "added" : "base";

        putBaseData.push({
          value: -pBase,
          itemStyle: {
            color: s.is_put_wall ? "#10B981" : "rgba(16, 185, 129, 0.72)",
            borderColor: s.is_put_wall ? "#6EE7B7" : "transparent",
            borderWidth: s.is_put_wall ? 1.5 : 0,
            borderRadius: pOuter === "base" ? [3, 0, 0, 3] : [0, 0, 0, 0],
          },
          label:
            s.is_put_wall && pOuter === "base"
              ? makePutWallLabel(pTot, "left")
              : { show: false },
        });
        putAddedData.push({
          value: -pAdded,
          itemStyle: {
            color:
              typeof stripePatterns.put === "string"
                ? stripePatterns.put
                : { image: stripePatterns.put, repeat: "repeat" },
            borderColor: pAdded > 0 ? "#34D399" : "transparent",
            borderWidth: pAdded > 0 ? 1 : 0,
            borderRadius: pOuter === "added" ? [3, 0, 0, 3] : [0, 0, 0, 0],
          },
          label:
            s.is_put_wall && pOuter === "added"
              ? makePutWallLabel(pTot, "left")
              : { show: false },
        });
        putUnwoundData.push({
          value: -pUnwound,
          itemStyle: {
            color: pUnwound > 0 ? "rgba(16, 185, 129, 0.08)" : "transparent",
            borderColor: pUnwound > 0 ? "#10B981" : "transparent",
            borderWidth: pUnwound > 0 ? 1.5 : 0,
            borderRadius: pOuter === "unwound" ? [3, 0, 0, 3] : [0, 0, 0, 0],
          },
          label:
            s.is_put_wall && pOuter === "unwound"
              ? makePutWallLabel(pTot, "left")
              : { show: false },
        });

        const cTot = s.call_oi;
        const cChg = s.call_oi_chg;
        const cAdded = cChg > 0 ? Math.min(cChg, cTot) : 0;
        const cBase = cChg > 0 ? Math.max(cTot - cAdded, 0) : cTot;
        const cUnwound = cChg < 0 ? Math.abs(cChg) : 0;
        const cOuter = cUnwound > 0 ? "unwound" : cAdded > 0 ? "added" : "base";

        callBaseData.push({
          value: cBase,
          itemStyle: {
            color: s.is_call_wall ? "#EF4444" : "rgba(239, 68, 68, 0.72)",
            borderColor: s.is_call_wall ? "#FCA5A5" : "transparent",
            borderWidth: s.is_call_wall ? 1.5 : 0,
            borderRadius: cOuter === "base" ? [0, 3, 3, 0] : [0, 0, 0, 0],
          },
          label:
            s.is_call_wall && cOuter === "base"
              ? makeCallWallLabel(cTot, "right")
              : { show: false },
        });
        callAddedData.push({
          value: cAdded,
          itemStyle: {
            color:
              typeof stripePatterns.call === "string"
                ? stripePatterns.call
                : { image: stripePatterns.call, repeat: "repeat" },
            borderColor: cAdded > 0 ? "#FCA5A5" : "transparent",
            borderWidth: cAdded > 0 ? 1 : 0,
            borderRadius: cOuter === "added" ? [0, 3, 3, 0] : [0, 0, 0, 0],
          },
          label:
            s.is_call_wall && cOuter === "added"
              ? makeCallWallLabel(cTot, "right")
              : { show: false },
        });
        callUnwoundData.push({
          value: cUnwound,
          itemStyle: {
            color: cUnwound > 0 ? "rgba(239, 68, 68, 0.08)" : "transparent",
            borderColor: cUnwound > 0 ? "#EF4444" : "transparent",
            borderWidth: cUnwound > 0 ? 1.5 : 0,
            borderRadius: cOuter === "unwound" ? [0, 3, 3, 0] : [0, 0, 0, 0],
          },
          label:
            s.is_call_wall && cOuter === "unwound"
              ? makeCallWallLabel(cTot, "right")
              : { show: false },
        });
      }

      series.push(
        {
          name: "Put Base OI",
          type: "bar",
          stack: "oi",
          barWidth: "62%",
          data: putBaseData as never,
          markLine: {
            silent: true,
            symbol: ["none", "none"],
            animation: false,
            data: markLines,
          },
        },
        {
          name: "Put OI Added",
          type: "bar",
          stack: "oi",
          barWidth: "62%",
          data: putAddedData as never,
        },
        {
          name: "Put OI Unwound",
          type: "bar",
          stack: "oi",
          barWidth: "62%",
          data: putUnwoundData as never,
        },
        {
          name: "Call Base OI",
          type: "bar",
          stack: "oi",
          barWidth: "62%",
          data: callBaseData as never,
        },
        {
          name: "Call OI Added",
          type: "bar",
          stack: "oi",
          barWidth: "62%",
          data: callAddedData as never,
        },
        {
          name: "Call OI Unwound",
          type: "bar",
          stack: "oi",
          barWidth: "62%",
          data: callUnwoundData as never,
        }
      );
    } else {
      const putSeriesData = strikes.map((s) => {
        const raw = mode === "total" ? s.put_oi : s.put_oi_chg;
        const plotVal = -raw;
        return {
          value: plotVal,
          itemStyle: {
            color: s.is_put_wall ? "#10B981" : "rgba(16, 185, 129, 0.72)",
            borderColor: s.is_put_wall ? "#6EE7B7" : "transparent",
            borderWidth: s.is_put_wall ? 1.5 : 0,
            borderRadius: raw >= 0 ? [3, 0, 0, 3] : [0, 3, 3, 0],
          },
          label: s.is_put_wall
            ? makePutWallLabel(raw, plotVal <= 0 ? "left" : "right")
            : { show: false },
        };
      });

      const callSeriesData = strikes.map((s) => {
        const raw = mode === "total" ? s.call_oi : s.call_oi_chg;
        return {
          value: raw,
          itemStyle: {
            color: s.is_call_wall ? "#EF4444" : "rgba(239, 68, 68, 0.72)",
            borderColor: s.is_call_wall ? "#FCA5A5" : "transparent",
            borderWidth: s.is_call_wall ? 1.5 : 0,
            borderRadius: raw >= 0 ? [0, 3, 3, 0] : [3, 0, 0, 3],
          },
          label: s.is_call_wall
            ? makeCallWallLabel(raw, raw >= 0 ? "right" : "left")
            : { show: false },
        };
      });

      series.push(
        {
          name: "Put OI",
          type: "bar",
          stack: "oi",
          barWidth: "62%",
          data: putSeriesData,
          markLine: {
            silent: true,
            symbol: ["none", "none"],
            animation: false,
            data: markLines,
          },
        },
        {
          name: "Call OI",
          type: "bar",
          stack: "oi",
          barWidth: "62%",
          data: callSeriesData,
        }
      );
    }

    instance.setOption(
      {
        backgroundColor: "#0E1117",
        animationDuration: 260,
        animationEasing: "cubicOut",
        grid: {
          top: 16,
          right: 20,
          bottom: 28,
          left: 118,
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
          borderColor: "#1E2430",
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
            if (idx === undefined || !strikes[idx]) return "";
            const row = strikes[idx];
            const strikePcr =
              row.call_oi > 0 ? (row.put_oi / row.call_oi).toFixed(2) : "--";
            const badges: string[] = [];
            if (row.is_atm)
              badges.push(
                '<span style="background:#1C212B;color:#E5E7EB;padding:1px 5px;border-radius:3px;font-size:9px;font-weight:700;">ATM</span>'
              );
            if (row.is_put_wall)
              badges.push(
                '<span style="background:#16A34A;color:#FFFFFF;padding:1px 5px;border-radius:3px;font-size:9px;font-weight:700;">PUT WALL</span>'
              );
            if (row.is_call_wall)
              badges.push(
                '<span style="background:#DC2626;color:#FFFFFF;padding:1px 5px;border-radius:3px;font-size:9px;font-weight:700;">CALL WALL</span>'
              );
            if (row.is_max_pain)
              badges.push(
                '<span style="background:#D97706;color:#000000;padding:1px 5px;border-radius:3px;font-size:9px;font-weight:700;">MAX PAIN</span>'
              );

            return `
              <div style="min-width:236px;font-family:Inter,sans-serif;font-variant-numeric:tabular-nums;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;padding-bottom:6px;border-bottom:1px solid #1E2430;">
                  <span style="font-weight:700;color:#F5F5F5;">Strike ${row.strike.toLocaleString("en-IN")}</span>
                  <div style="display:flex;gap:4px;">${badges.join("")}</div>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#EF4444;font-weight:600;">Call OI</span>
                  <span style="color:#F5F5F5;">${row.call_oi.toLocaleString("en-IN")} <span style="color:${
                    row.call_oi_chg >= 0 ? "#EF4444" : "#10B981"
                  };">(${row.call_oi_chg >= 0 ? "+" : ""}${row.call_oi_chg.toLocaleString("en-IN")})</span></span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#10B981;font-weight:600;">Put OI</span>
                  <span style="color:#F5F5F5;">${row.put_oi.toLocaleString("en-IN")} <span style="color:${
                    row.put_oi_chg >= 0 ? "#10B981" : "#EF4444"
                  };">(${row.put_oi_chg >= 0 ? "+" : ""}${row.put_oi_chg.toLocaleString("en-IN")})</span></span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;color:#8A93A5;padding-top:4px;border-top:1px solid #1E2430;">
                  <span>Activity · PCR ${strikePcr}</span>
                  <span style="color:#F5F5F5;font-weight:600;">${row.buildup}</span>
                </div>
              </div>
            `;
          },
        },
        xAxis: {
          type: "value",
          min: -bound,
          max: bound,
          splitLine: {
            lineStyle: { color: "#171D28" },
          },
          axisLine: { lineStyle: { color: "#1E2430" } },
          axisLabel: {
            color: "#8A93A5",
            fontFamily: "Inter, sans-serif",
            fontSize: 10,
            formatter: (val: number) =>
              mode === "total"
                ? formatCompactOI(Math.abs(val))
                : formatSignedOI(val < 0 ? -val : val),
          },
        },
        yAxis: {
          type: "category",
          data: yLabels,
          axisTick: { show: false },
          axisLine: {
            lineStyle: { color: "#2A3242" },
          },
          axisLabel: {
            color: "#8A93A5",
            fontFamily: "Inter, sans-serif",
            fontSize: 10,
            rich: {
              atm: {
                color: "#E5E7EB",
                backgroundColor: "#1C212B",
                padding: [1, 4],
                borderRadius: 2,
                fontSize: 9,
                fontWeight: 700,
              },
              pw: {
                color: "#FFFFFF",
                backgroundColor: "#16A34A",
                padding: [1, 4],
                borderRadius: 2,
                fontSize: 9,
                fontWeight: 700,
              },
              cw: {
                color: "#FFFFFF",
                backgroundColor: "#DC2626",
                padding: [1, 4],
                borderRadius: 2,
                fontSize: 9,
                fontWeight: 700,
              },
              mp: {
                color: "#000000",
                backgroundColor: "#D97706",
                padding: [1, 4],
                borderRadius: 2,
                fontSize: 9,
                fontWeight: 700,
              },
            },
          },
        },
        series,
      },
      true
    );

    instance.resize();

    const observer = new ResizeObserver(() => {
      instance.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
    };
  }, [data, strikes, loading, mode, overlayChg, stripePatterns, chartHeight]);

  useEffect(() => {
    return () => {
      instanceRef.current?.dispose();
      instanceRef.current = null;
    };
  }, []);

  const step = data?.strike_step ?? 50;
  const canMinDown =
    minStrike !== null &&
    availableMinStrike !== null &&
    minStrike > availableMinStrike;
  const canMinUp =
    minStrike !== null &&
    maxStrike !== null &&
    minStrike + step * 2 <= maxStrike;
  const canMaxDown =
    minStrike !== null &&
    maxStrike !== null &&
    maxStrike - step * 2 >= minStrike;
  const canMaxUp =
    maxStrike !== null &&
    availableMaxStrike !== null &&
    maxStrike < availableMaxStrike;

  const isSpotUp = (data?.spot_chg_pct ?? 0) >= 0;

  const rangeMetrics = useMemo(() => {
    let callOi = 0;
    let putOi = 0;
    let callOiChg = 0;
    let putOiChg = 0;
    for (const s of strikes) {
      callOi += s.call_oi;
      putOi += s.put_oi;
      callOiChg += s.call_oi_chg;
      putOiChg += s.put_oi_chg;
    }
    const pcr = callOi > 0 ? putOi / callOi : 1.0;
    const chgPcr =
      Math.abs(callOiChg) > 0
        ? putOiChg / Math.abs(callOiChg)
        : putOiChg > 0
          ? 1.5
          : 1.0;
    return { callOi, putOi, pcr, callOiChg, putOiChg, chgPcr };
  }, [strikes]);

  const activePcrValue = mode === "total" ? rangeMetrics.pcr : rangeMetrics.chgPcr;
  const pcrMeta = getPcrMeta(activePcrValue);
  const totalChgPcrMeta = getPcrMeta(
    data?.key_levels.pcr_chg_oi ?? 1.0,
    data?.key_levels.pcr_chg_meaning
  );

  return (
    <section
      aria-label="Diverging OI Walls Chart"
      className="flex flex-col overflow-hidden rounded-lg border border-[#1E2430] bg-[#0E1117] lg:col-span-8"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <BarChart3 className="h-4 w-4 text-[#F5F5F5]" />
          <h2 className="text-base font-semibold tracking-tight text-[#F5F5F5]">
            Diverging OI Walls
          </h2>
          {data ? (
            <span className="inline-flex items-center gap-1 rounded-md border border-[#334155] bg-[#1B2230] px-2.5 py-0.5 text-[12px] font-semibold leading-snug text-[#F8FAFC]">
              <span>{data.symbol}</span>
              <span className="text-[10px] font-medium text-[#94A3B8]">
                · {data.exchange}
              </span>
            </span>
          ) : null}
          <InfoTooltip
            title="Call & Put OI Walls"
            align="left"
            content="Green bars on the left show Put sellers (support). Red bars on the right show Call sellers (resistance)."
          />
          <button
            type="button"
            onClick={() => setGuideOpen(true)}
            className="pressable inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-[#60A5FA] hover:bg-[#171B24] hover:text-[#93C5FD]"
          >
            <HelpCircle className="h-3.5 w-3.5" />
            <span>How to read this?</span>
          </button>
          {data && (
            <span className="hidden rounded bg-[#1C212B] px-2 py-0.5 text-[10px] font-semibold tabular-nums text-[#E5E7EB] sm:inline">
              Exp {data.expiry_date}
            </span>
          )}
        </div>

        {/* Mode Controls: Overlay 1D Chg + Total OI | 1D OI Change */}
        <div className="flex flex-wrap items-center gap-2">
          {mode === "total" && (
            <button
              type="button"
              onClick={() => setOverlayChg((prev) => !prev)}
              aria-pressed={overlayChg}
              className={`pressable inline-flex cursor-pointer items-center gap-1.5 rounded border px-2.5 py-1 text-[11px] font-medium transition-colors duration-150 ${
                overlayChg
                  ? "border-[#334155] bg-[#1B2230] font-semibold text-[#F8FAFC]"
                  : "border-[#1E2430] bg-black text-[#8A93A5] hover:border-[#2A3242] hover:text-[#F5F5F5]"
              }`}
            >
              <span
                className="h-2.5 w-2.5 rounded-[2px] border border-[#6EE7B7]"
                style={{
                  backgroundImage: overlayChg
                    ? "repeating-linear-gradient(-45deg, #064E3B, #064E3B 2px, #34D399 2px, #34D399 4px)"
                    : "none",
                }}
              />
              <span>Overlay 1D Chg</span>
            </button>
          )}

          <div className="relative grid grid-cols-2 rounded border border-[#1E2430] bg-black p-0.5">
            <div
              aria-hidden="true"
              className="segmented-pill pointer-events-none absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-[3px] bg-[#F5F5F5]"
              style={{
                transform: `translate3d(${mode === "total" ? 0 : 100}%, 0, 0)`,
              }}
            />
            {(
              [
                { id: "total", label: "Total OI" },
                { id: "change", label: "1D OI Change" },
              ] as const
            ).map((item) => {
              const active = mode === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setMode(item.id)}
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
        </div>
      </div>

      {/* Strike Range Toolbar */}
      {!loading && data && minStrike !== null && maxStrike !== null && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#1E2430] px-5 py-2.5 text-[11px]">
          <div className="flex items-center gap-2">
            <span className="font-semibold text-[#E5E7EB]">
              Strike Range
            </span>
            <span className="rounded bg-[#171B24] px-2 py-0.5 text-[10px] tabular-nums text-[#8A93A5]">
              {strikes.length} strikes · step {step}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Min Strike Stepper */}
            <div className="inline-flex items-center overflow-hidden rounded border border-[#1E2430] bg-black">
              <span className="border-r border-[#1E2430] px-2 py-1 text-[10px] font-semibold uppercase text-[#8A93A5]">
                Min
              </span>
              <button
                type="button"
                onClick={() => onStepMin(-1)}
                disabled={!canMinDown}
                aria-label="Decrease minimum strike"
                className="pressable inline-flex cursor-pointer items-center justify-center px-1.5 py-1 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5] disabled:cursor-not-allowed disabled:opacity-35"
              >
                <Minus className="h-3 w-3" />
              </button>
              <span className="min-w-[60px] px-1.5 text-center font-semibold tabular-nums text-[#F5F5F5]">
                {minStrike.toLocaleString("en-IN")}
              </span>
              <button
                type="button"
                onClick={() => onStepMin(1)}
                disabled={!canMinUp}
                aria-label="Increase minimum strike"
                className="pressable inline-flex cursor-pointer items-center justify-center px-1.5 py-1 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5] disabled:cursor-not-allowed disabled:opacity-35"
              >
                <Plus className="h-3 w-3" />
              </button>
            </div>

            <span className="text-[10px] text-[#8A93A5]">to</span>

            {/* Max Strike Stepper */}
            <div className="inline-flex items-center overflow-hidden rounded border border-[#1E2430] bg-black">
              <span className="border-r border-[#1E2430] px-2 py-1 text-[10px] font-semibold uppercase text-[#8A93A5]">
                Max
              </span>
              <button
                type="button"
                onClick={() => onStepMax(-1)}
                disabled={!canMaxDown}
                aria-label="Decrease maximum strike"
                className="pressable inline-flex cursor-pointer items-center justify-center px-1.5 py-1 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5] disabled:cursor-not-allowed disabled:opacity-35"
              >
                <Minus className="h-3 w-3" />
              </button>
              <span className="min-w-[60px] px-1.5 text-center font-semibold tabular-nums text-[#F5F5F5]">
                {maxStrike.toLocaleString("en-IN")}
              </span>
              <button
                type="button"
                onClick={() => onStepMax(1)}
                disabled={!canMaxUp}
                aria-label="Increase maximum strike"
                className="pressable inline-flex cursor-pointer items-center justify-center px-1.5 py-1 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5] disabled:cursor-not-allowed disabled:opacity-35"
              >
                <Plus className="h-3 w-3" />
              </button>
            </div>

            <button
              type="button"
              onClick={onResetRange}
              className="pressable inline-flex cursor-pointer items-center gap-1 rounded border border-[#1E2430] bg-black px-2.5 py-1 text-[11px] font-medium text-[#E5E7EB] hover:border-[#2A3242] hover:bg-[#171B24]"
            >
              <RotateCcw className="h-3 w-3 text-[#8A93A5]" />
              <span>Reset</span>
            </button>
          </div>
        </div>
      )}

      {/* Unified Chart Canvas Area + Legend */}
      <div className="border-t border-[#1E2430] px-3 pt-2 pb-3">
        {loading || !data ? (
          <div className="h-[460px] w-full animate-pulse bg-[#0E1117]" />
        ) : (
          <div
            ref={containerRef}
            style={{ height: `${chartHeight}px` }}
            className="w-full"
          />
        )}

        {/* Legend Row */}
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-2 text-[11px] text-[#8A93A5]">
          <div className="flex flex-wrap items-center gap-3 text-[11px] font-medium">
            <span className="inline-flex items-center gap-1.5 text-[#10B981]">
              <span className="h-2 w-2 rounded-sm bg-[#10B981]" />
              Put OI (Support)
            </span>
            <span className="inline-flex items-center gap-1.5 text-[#EF4444]">
              <span className="h-2 w-2 rounded-sm bg-[#EF4444]" />
              Call OI (Resistance)
            </span>
            {mode === "total" && overlayChg && (
              <>
                <span className="inline-flex items-center gap-1.5 text-[#E5E7EB]">
                  <span
                    className="h-2.5 w-3.5 rounded-[2px] border border-[#6EE7B7]"
                    style={{
                      backgroundImage:
                        "repeating-linear-gradient(-45deg, #064E3B, #064E3B 2px, #34D399 2px, #34D399 4px)",
                    }}
                  />
                  +1D Added
                </span>
                <span className="inline-flex items-center gap-1.5 text-[#8A93A5]">
                  <span className="h-2.5 w-3.5 rounded-[2px] border-[1.5px] border-[#EF4444] bg-[#EF4444]/10" />
                  -1D Unwound
                </span>
              </>
            )}
          </div>
          <div className="flex items-center gap-2 text-[10px] font-medium">
            <span className="rounded bg-[#1C212B] px-1.5 py-0.5 font-semibold text-[#E5E7EB]">
              ATM
            </span>
            <span className="rounded bg-[#16A34A] px-1.5 py-0.5 font-bold text-white">
              PW Put Wall
            </span>
            <span className="rounded bg-[#DC2626] px-1.5 py-0.5 font-bold text-white">
              CW Call Wall
            </span>
            <span className="rounded bg-[#D97706] px-1.5 py-0.5 font-bold text-black">
              MP Max Pain
            </span>
          </div>
        </div>
      </div>

      {/* Unified Metrics Footer */}
      {!loading && data && (
        <div className="border-t border-[#1E2430] px-5 py-3.5">
          {/* Row 1: Selected Strike Range Metrics + Spot Price */}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <div className="flex flex-col gap-1">
              <div className="flex items-center gap-1 text-[11px] text-[#8A93A5]">
                <span>
                  {mode === "total" ? "Range Call OI" : "Range Call OI Chg"}
                </span>
                <InfoTooltip
                  title={mode === "total" ? "Range Call OI" : "Range Call OI Chg"}
                  align="left"
                  content={
                    mode === "total"
                      ? "Sum of Call Open Interest for only the strikes visible inside your selected Min to Max Strike Range. Updates live when you adjust the range."
                      : "Net 1-day Call OI change across only the strikes visible inside your selected Min to Max Strike Range. Updates live when you adjust the range."
                  }
                />
              </div>
              <span className="text-[15px] font-bold tabular-nums text-[#EF4444]">
                {mode === "total"
                  ? formatCompactOI(rangeMetrics.callOi)
                  : formatSignedOI(rangeMetrics.callOiChg)}
              </span>
            </div>

            <div className="flex flex-col gap-1">
              <div className="flex items-center gap-1 text-[11px] text-[#8A93A5]">
                <span>
                  {mode === "total" ? "Range Put OI" : "Range Put OI Chg"}
                </span>
                <InfoTooltip
                  title={mode === "total" ? "Range Put OI" : "Range Put OI Chg"}
                  align="left"
                  content={
                    mode === "total"
                      ? "Sum of Put Open Interest for only the strikes visible inside your selected Min to Max Strike Range. Updates live when you adjust the range."
                      : "Net 1-day Put OI change across only the strikes visible inside your selected Min to Max Strike Range. Updates live when you adjust the range."
                  }
                />
              </div>
              <span className="text-[15px] font-bold tabular-nums text-[#10B981]">
                {mode === "total"
                  ? formatCompactOI(rangeMetrics.putOi)
                  : formatSignedOI(rangeMetrics.putOiChg)}
              </span>
            </div>

            <div className="flex flex-col gap-1">
              <div className="flex items-center gap-1 text-[11px] text-[#8A93A5]">
                <span>
                  {mode === "total" ? "Range PCR" : "Range 1D Chg PCR"}
                </span>
                <InfoTooltip
                  title={mode === "total" ? "Range PCR" : "Range 1D Chg PCR"}
                  align="left"
                  content={
                    mode === "total"
                      ? "Range Put OI divided by Range Call OI for your selected Min to Max Strike Range. Compare with Total PCR under Price-Zone Ladder to see local support vs. overhead resistance."
                      : "Ratio of Put OI change to Call OI change across your selected Min to Max Strike Range, showing where writers added more today."
                  }
                />
              </div>
              <div className="flex flex-wrap items-center gap-1.5 tabular-nums">
                <span className={`text-[15px] font-bold ${pcrMeta.textClass}`}>
                  {activePcrValue.toFixed(2)}
                </span>
                <span
                  className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${pcrMeta.badgeClass}`}
                >
                  {pcrMeta.label}
                </span>
              </div>
            </div>

            <div className="flex flex-col gap-1">
              <span className="text-[11px] text-[#8A93A5]">Spot Price</span>
              <div className="flex items-baseline gap-1.5 tabular-nums">
                <span className="text-[15px] font-bold text-[#F5F5F5]">
                  {data.spot_price.toLocaleString("en-IN", {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}
                </span>
                <span
                  className={`text-[11px] font-semibold ${
                    isSpotUp ? "text-[#10B981]" : "text-[#EF4444]"
                  }`}
                >
                  {isSpotUp ? "+" : ""}
                  {data.spot_chg_pct.toFixed(2)}%
                </span>
              </div>
            </div>
          </div>

          {/* Row 2 (1D OI Change mode only): Full-Expiry 1D OI Change Totals */}
          {mode === "change" && (
            <div className="mt-3 grid grid-cols-2 gap-3 border-t border-[#1E2430]/70 pt-3 lg:grid-cols-4">
              <div className="flex flex-col gap-1">
                <div className="flex items-center gap-1 text-[11px] text-[#8A93A5]">
                  <span>Total Call OI Chg</span>
                  <InfoTooltip
                    title="Total Call OI Chg"
                    align="left"
                    content="Net 1-day Call OI change summed across ALL strikes in the selected expiry chain, not just your visible strike range."
                  />
                </div>
                <span className="text-[15px] font-bold tabular-nums text-[#EF4444]">
                  {formatSignedOI(data.key_levels.total_call_oi_chg)}
                </span>
              </div>

              <div className="flex flex-col gap-1">
                <div className="flex items-center gap-1 text-[11px] text-[#8A93A5]">
                  <span>Total Put OI Chg</span>
                  <InfoTooltip
                    title="Total Put OI Chg"
                    align="left"
                    content="Net 1-day Put OI change summed across ALL strikes in the selected expiry chain, not just your visible strike range."
                  />
                </div>
                <span className="text-[15px] font-bold tabular-nums text-[#10B981]">
                  {formatSignedOI(data.key_levels.total_put_oi_chg)}
                </span>
              </div>

              <div className="flex flex-col gap-1">
                <div className="flex items-center gap-1 text-[11px] text-[#8A93A5]">
                  <span>Total 1D Chg PCR</span>
                  <InfoTooltip
                    title="Total 1D Chg PCR"
                    align="left"
                    content="Full-expiry ratio of today's Put OI change to Call OI change across all strikes in this expiry."
                  />
                </div>
                <div className="flex flex-wrap items-center gap-1.5 tabular-nums">
                  <span
                    className={`text-[15px] font-bold ${totalChgPcrMeta.textClass}`}
                  >
                    {data.key_levels.pcr_chg_oi.toFixed(2)}
                  </span>
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${totalChgPcrMeta.badgeClass}`}
                  >
                    {totalChgPcrMeta.label}
                  </span>
                </div>
              </div>

              <div className="hidden items-center lg:flex">
                <span className="text-[11px] text-[#8A93A5]">
                  All Strikes (Full Expiry)
                </span>
              </div>
            </div>
          )}
        </div>
      )}

      <OiGuideModal open={guideOpen} onClose={() => setGuideOpen(false)} />
    </section>
  );
}
