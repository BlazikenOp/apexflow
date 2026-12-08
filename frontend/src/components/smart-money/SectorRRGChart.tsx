import { useEffect, useMemo, useRef, useState } from "react";
import * as echarts from "echarts";
import { ChevronDown, ChevronRight, Compass } from "lucide-react";
import {
  fetchSectorStocks,
  type RRGQuadrant,
  type SectorRRGItem,
  type SectorStockItem,
} from "../../lib/api";
import { InfoTooltip } from "../InfoTooltip";

interface SectorRRGChartProps {
  sectors: SectorRRGItem[];
  benchmark: string;
  niftyCoveragePct?: number;
  loading: boolean;
  onSelectStock: (symbol: string) => void;
}

const QUADRANT_ORDER: RRGQuadrant[] = [
  "Leading",
  "Improving",
  "Weakening",
  "Lagging",
];

function getQuadrantColor(quadrant: RRGQuadrant): string {
  switch (quadrant) {
    case "Leading":
      return "#10B981";
    case "Improving":
      return "#3B82F6";
    case "Weakening":
      return "#F59E0B";
    case "Lagging":
      return "#EF4444";
  }
}

function getQuadrantBadgeClass(quadrant: RRGQuadrant): string {
  switch (quadrant) {
    case "Leading":
      return "bg-[#16A34A] text-white";
    case "Improving":
      return "bg-[#3B82F6] text-white";
    case "Weakening":
      return "bg-[#D97706] text-black";
    case "Lagging":
      return "bg-[#DC2626] text-white";
  }
}

export function SectorRRGChart({
  sectors,
  benchmark,
  niftyCoveragePct,
  loading,
  onSelectStock,
}: SectorRRGChartProps) {
  const chartContainerRef = useRef<HTMLDivElement | null>(null);
  const chartInstanceRef = useRef<echarts.ECharts | null>(null);
  const [isolatedSector, setIsolatedSector] = useState<string | null>(null);
  const [stocksBySector, setStocksBySector] = useState<
    Record<string, SectorStockItem[]>
  >({});
  const [loadingSector, setLoadingSector] = useState<string | null>(null);
  const tailLength = sectors[0]?.tail.length || 10;

  const groupedSectors = useMemo(() => {
    const groups: Record<RRGQuadrant, SectorRRGItem[]> = {
      Leading: [],
      Improving: [],
      Weakening: [],
      Lagging: [],
    };
    for (const s of sectors) {
      groups[s.quadrant].push(s);
    }
    return groups;
  }, [sectors]);

  const handleSectorClick = async (sectorName: string) => {
    if (isolatedSector === sectorName) {
      setIsolatedSector(null);
      return;
    }
    setIsolatedSector(sectorName);
    if (!stocksBySector[sectorName]) {
      setLoadingSector(sectorName);
      try {
        const res = await fetchSectorStocks(sectorName);
        setStocksBySector((prev) => ({ ...prev, [sectorName]: res.stocks }));
      } catch {
        setStocksBySector((prev) => ({ ...prev, [sectorName]: [] }));
      } finally {
        setLoadingSector((cur) => (cur === sectorName ? null : cur));
      }
    }
  };

  useEffect(() => {
    const el = chartContainerRef.current;
    if (!el || loading || sectors.length === 0) return;

    const instance =
      echarts.getInstanceByDom(el) ??
      echarts.init(el, undefined, { renderer: "canvas" });
    chartInstanceRef.current = instance;

    let maxDx = 3.5;
    let maxDy = 2.5;
    for (const s of sectors) {
      for (const pt of s.tail) {
        maxDx = Math.max(maxDx, Math.abs(pt.rs_ratio - 100) + 0.8);
        maxDy = Math.max(maxDy, Math.abs(pt.rs_momentum - 100) + 0.6);
      }
    }
    const xMin = Number((100 - maxDx).toFixed(1));
    const xMax = Number((100 + maxDx).toFixed(1));
    const yMin = Number((100 - maxDy).toFixed(1));
    const yMax = Number((100 + maxDy).toFixed(1));

    const series: echarts.SeriesOption[] = [];

    series.push({
      type: "scatter",
      silent: true,
      symbolSize: 0,
      data: [[100, 100]],
      markLine: {
        silent: true,
        symbol: ["none", "none"],
        lineStyle: {
          color: "#2A3242",
          type: "dashed",
          width: 1,
        },
        label: { show: false },
        data: [{ xAxis: 100 }, { yAxis: 100 }],
      },
      markArea: {
        silent: true,
        itemStyle: { color: "transparent" },
        label: {
          fontFamily: "Inter, sans-serif",
          fontSize: 10,
          fontWeight: 700,
        },
        data: [
          [
            {
              coord: [xMin, 100],
              label: {
                position: "insideTopLeft",
                offset: [10, 10],
                color: "rgba(59, 130, 246, 0.88)",
                formatter: "IMPROVING",
              },
            },
            { coord: [100, yMax] },
          ],
          [
            {
              coord: [100, 100],
              label: {
                position: "insideTopRight",
                offset: [-10, 10],
                color: "rgba(16, 185, 129, 0.88)",
                formatter: "LEADING",
              },
            },
            { coord: [xMax, yMax] },
          ],
          [
            {
              coord: [xMin, yMin],
              label: {
                position: "insideBottomLeft",
                offset: [10, -10],
                color: "rgba(239, 68, 68, 0.85)",
                formatter: "LAGGING",
              },
            },
            { coord: [100, 100] },
          ],
          [
            {
              coord: [100, yMin],
              label: {
                position: "insideBottomRight",
                offset: [-10, -10],
                color: "rgba(245, 158, 11, 0.78)",
                formatter: "WEAKENING",
              },
            },
            { coord: [xMax, 100] },
          ],
        ],
      },
    });

    for (const sector of sectors) {
      const color = getQuadrantColor(sector.quadrant);
      const isDimmed =
        isolatedSector !== null && isolatedSector !== sector.sector;
      const tailPoints = sector.tail;

      for (let i = 0; i < tailPoints.length - 1; i++) {
        const progress = (i + 1) / (tailPoints.length - 1);
        const opacity = isDimmed ? 0.08 : 0.2 + progress * 0.75;
        series.push({
          type: "line",
          silent: true,
          symbol: "none",
          smooth: 0.25,
          z: isDimmed ? 1 : 3,
          lineStyle: {
            color,
            width: isDimmed ? 1 : 1.5 + progress * 1.2,
            opacity,
          },
          data: [
            [tailPoints[i].rs_ratio, tailPoints[i].rs_momentum],
            [tailPoints[i + 1].rs_ratio, tailPoints[i + 1].rs_momentum],
          ],
        });
      }

      series.push({
        type: "scatter",
        silent: true,
        z: isDimmed ? 1 : 4,
        symbolSize: 4,
        itemStyle: {
          color,
          opacity: isDimmed ? 0.08 : 0.4,
        },
        data: tailPoints
          .slice(0, -1)
          .map((pt) => [pt.rs_ratio, pt.rs_momentum]),
      });

      series.push({
        name: sector.sector,
        type: "scatter",
        z: isDimmed ? 2 : 6,
        symbolSize: isDimmed ? 7 : 11,
        itemStyle: {
          color,
          opacity: isDimmed ? 0.2 : 1,
          shadowBlur: isDimmed ? 0 : 12,
          shadowColor: color,
          borderColor: "#000000",
          borderWidth: 1.5,
        },
        label: {
          show: !isDimmed,
          position: "top",
          distance: 6,
          formatter: sector.sector.replace("NIFTY ", ""),
          color: "#F5F5F5",
          fontFamily: "Inter, sans-serif",
          fontSize: 10,
          fontWeight: 600,
        },
        data: [[sector.rs_ratio, sector.rs_momentum]],
      });
    }

    instance.setOption(
      {
        backgroundColor: "#000000",
        animationDuration: 350,
        animationEasing: "cubicOut",
        grid: {
          top: 22,
          right: 20,
          bottom: 32,
          left: 42,
        },
        tooltip: {
          trigger: "item",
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
            const p = params as { seriesName?: string };
            const meta = sectors.find((s) => s.sector === p.seriesName);
            if (!meta) return "";
            const qColor = getQuadrantColor(meta.quadrant);
            return `
              <div style="min-width:170px;font-family:Inter,sans-serif;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:6px;">
                  <span style="font-weight:600;color:#F5F5F5;">${meta.sector}</span>
                  <span style="font-size:10px;font-weight:700;color:${qColor};text-transform:uppercase;">${meta.quadrant}</span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;font-variant-numeric:tabular-nums;color:#8A93A5;margin-bottom:2px;">
                  <span>RS-Ratio</span>
                  <span style="color:#F5F5F5;font-weight:600;">${meta.rs_ratio.toFixed(2)}</span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;font-variant-numeric:tabular-nums;color:#8A93A5;">
                  <span>RS-Momentum</span>
                  <span style="color:#F5F5F5;font-weight:600;">${meta.rs_momentum.toFixed(2)}</span>
                </div>
              </div>
            `;
          },
        },
        xAxis: {
          type: "value",
          min: xMin,
          max: xMax,
          splitLine: {
            lineStyle: { color: "#141821", type: "solid" },
          },
          axisLine: { lineStyle: { color: "#1E2430" } },
          axisTick: { show: false },
          axisLabel: {
            color: "#8A93A5",
            fontFamily: "Inter, sans-serif",
            fontSize: 10,
          },
        },
        yAxis: {
          type: "value",
          min: yMin,
          max: yMax,
          splitLine: {
            lineStyle: { color: "#141821", type: "solid" },
          },
          axisLine: { lineStyle: { color: "#1E2430" } },
          axisTick: { show: false },
          axisLabel: {
            color: "#8A93A5",
            fontFamily: "Inter, sans-serif",
            fontSize: 10,
          },
        },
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
  }, [sectors, loading, isolatedSector]);

  useEffect(() => {
    return () => {
      chartInstanceRef.current?.dispose();
      chartInstanceRef.current = null;
    };
  }, []);

  return (
    <section
      aria-label="Sector RRG Quadrant Hero"
      className="grid grid-cols-1 gap-4 lg:grid-cols-12"
    >
      {/* Left 8 Cols: Apache ECharts RRG Plot */}
      <div className="flex flex-col rounded-lg border border-[#1E2430] bg-[#0E1117] lg:col-span-8 lg:h-[600px]">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1E2430] px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Compass className="h-4 w-4 text-[#F59E0B]" />
            <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
              Sector RRG Quadrant
            </h2>
            <InfoTooltip
              title="Sector Rotation (RRG)"
              align="left"
              wide
              content={
                <div className="space-y-1.5">
                  <p>
                    Tracks short-term{" "}
                    <strong className="font-semibold text-[#F5F5F5]">
                      daily EOD
                    </strong>{" "}
                    sector rotation vs. Nifty 50 (not weekly bars), computed
                    over a 3-month daily close window.
                  </p>
                  <p>
                    Both{" "}
                    <strong className="font-semibold text-[#F5F5F5]">
                      RS-Ratio
                    </strong>{" "}
                    and{" "}
                    <strong className="font-semibold text-[#F5F5F5]">
                      RS-Momentum
                    </strong>{" "}
                    use a 10-session SMA normalized to 100 with 3-session EMA
                    smoothing, plotting a {tailLength}-session tail.
                  </p>
                  <p className="text-[#CBD5E1]">
                    Watch Blue (Improving) sectors moving into Green (Leading).
                  </p>
                </div>
              }
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {isolatedSector && (
              <button
                type="button"
                onClick={() => setIsolatedSector(null)}
                className="pressable cursor-pointer rounded bg-[#1C212B] px-2 py-0.5 text-[10px] font-semibold text-[#E5E7EB] hover:bg-[#2A3242]"
              >
                Show All Sectors
              </button>
            )}
            <span className="text-[11px] font-medium text-[#8A93A5]">
              vs{" "}
              <span className="font-semibold text-[#F5F5F5]">{benchmark}</span>{" "}
              · Daily · 10D SMA / 3D EMA · {tailLength}-session tail
            </span>
          </div>
        </div>

        <div className="flex flex-1 flex-col p-4">
          {loading ? (
            <div className="h-[440px] w-full flex-1 animate-pulse rounded-md border border-[#1E2430] bg-black lg:h-full" />
          ) : (
            <div
              ref={chartContainerRef}
              className="h-[440px] w-full flex-1 overflow-hidden rounded-md border border-[#1E2430] bg-black lg:h-full"
            />
          )}
        </div>
      </div>

      {/* Right 4 Cols: Sector Rotation Summary with Expandable Constituents */}
      <div className="flex flex-col rounded-lg border border-[#1E2430] bg-[#0E1117] lg:col-span-4 lg:h-[600px]">
        <div className="flex items-center justify-between border-b border-[#1E2430] px-5 py-3.5">
          <div className="flex items-center gap-1.5">
            <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
              Sector Rotation Summary
            </h2>
            <InfoTooltip
              title="Nifty 50 Sector Weightage"
              align="right"
              wide
              content="The Nifty % pill next to each sector shows how much of the Nifty 50 index comes from that sector (e.g., Banking drives ~33%, while Realty has 0%). Expand any sector to see individual stock weights."
            />
          </div>
          <div className="flex items-center gap-1 text-[11px] text-[#8A93A5]">
            <span>RS-Ratio / Mom</span>
            <InfoTooltip
              title="RS-Ratio & Momentum"
              align="right"
              wide
              content="Daily EOD calculation (10-session SMA normalized to 100 with 3-session EMA smoothing). RS-Ratio above 100 means the sector is beating Nifty 50; Mom above 100 means its relative momentum is rising."
            />
          </div>
        </div>

        <div className="flex-1 divide-y divide-[#1E2430] overflow-y-auto px-4 py-1.5">
          {loading
            ? Array.from({ length: 4 }).map((_, idx) => (
                <div key={idx} className="py-3">
                  <div className="h-4 w-24 animate-pulse rounded bg-[#171B24]" />
                  <div className="mt-2 h-8 animate-pulse rounded bg-[#171B24]" />
                </div>
              ))
            : QUADRANT_ORDER.map((quadrant) => {
                const list = groupedSectors[quadrant];
                if (list.length === 0) return null;
                return (
                  <div key={quadrant} className="py-2">
                    <div className="mb-1 flex items-center justify-between">
                      <span
                        className={`inline-flex items-center rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${getQuadrantBadgeClass(
                          quadrant
                        )}`}
                      >
                        {quadrant}
                      </span>
                      <span className="text-[10px] font-medium text-[#8A93A5]">
                        Click sector for stocks
                      </span>
                    </div>

                    <div className="space-y-1">
                      {list.map((s) => {
                        const isSelected = isolatedSector === s.sector;
                        const isDimmed =
                          isolatedSector !== null && !isSelected;
                        const constituents = stocksBySector[s.sector] ?? [];
                        const isLoadingSec = loadingSector === s.sector;

                        return (
                          <div key={s.sector} className="space-y-1">
                            <button
                              type="button"
                              onClick={() => void handleSectorClick(s.sector)}
                              className={`pressable flex w-full cursor-pointer items-center justify-between rounded px-2.5 py-1.5 text-left transition-all duration-150 ${
                                isSelected
                                  ? "bg-[#F5F5F5] text-black"
                                  : "bg-black text-[#F5F5F5] hover:bg-[#171B24]"
                              } ${isDimmed ? "opacity-45" : "opacity-100"}`}
                            >
                              <div className="flex min-w-0 items-center gap-1.5">
                                {isSelected ? (
                                  <ChevronDown className="h-3.5 w-3.5 shrink-0" />
                                ) : (
                                  <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#8A93A5]" />
                                )}
                                <span
                                  className={`truncate text-[12px] ${
                                    isSelected ? "font-bold" : "font-semibold"
                                  }`}
                                >
                                  {s.sector}
                                </span>
                                <span
                                  title={
                                    s.nifty_weight_pct > 0
                                      ? "Share of Nifty 50 Index coming from this sector"
                                      : "Part of Nifty 500 sector universe (no Nifty 50 constituents)"
                                  }
                                  className={`shrink-0 rounded px-1.5 py-0.5 text-[9px] font-semibold tabular-nums ${
                                    isSelected
                                      ? "bg-black/15 text-black"
                                      : "bg-[#171B24] text-[#8A93A5]"
                                  }`}
                                >
                                  {s.nifty_weight_pct > 0
                                    ? `Nifty ${s.nifty_weight_pct.toFixed(2)}%`
                                    : "Not in Nifty 50"}
                                </span>
                              </div>
                              <span
                                className={`text-[11px] font-medium tabular-nums ${
                                  isSelected ? "text-black" : "text-[#8A93A5]"
                                }`}
                              >
                                {s.rs_ratio.toFixed(2)} · {s.rs_momentum.toFixed(2)}
                              </span>
                            </button>

                            {isSelected && (
                              <div className="rounded border border-[#1E2430] bg-black p-1.5">
                                {isLoadingSec ? (
                                  <div className="space-y-1 p-1">
                                    {[0, 1, 2].map((i) => (
                                      <div
                                        key={i}
                                        className="h-6 animate-pulse rounded bg-[#171B24]"
                                      />
                                    ))}
                                  </div>
                                ) : constituents.length === 0 ? (
                                  <p className="py-2 text-center text-[11px] text-[#8A93A5]">
                                    No constituent data found.
                                  </p>
                                ) : (
                                  <div className="divide-y divide-[#1E2430]/70">
                                    <div className="grid grid-cols-[minmax(0,1fr)_62px_52px_40px_36px] gap-1.5 px-2 py-1 text-[9px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                                      <span>Stock / Wt</span>
                                      <span className="text-right">LTP</span>
                                      <span className="text-right">Chg %</span>
                                      <span className="text-right">Deliv</span>
                                      <span className="text-right">Vol</span>
                                    </div>
                                    {constituents.map((st) => {
                                      const up = st.chg_pct >= 0;
                                      return (
                                        <button
                                          key={st.symbol}
                                          type="button"
                                          onClick={() => onSelectStock(st.symbol)}
                                          className="grid w-full cursor-pointer grid-cols-[minmax(0,1fr)_62px_52px_40px_36px] items-center gap-1.5 rounded px-2 py-1.5 text-left text-[11px] tabular-nums transition-colors duration-100 hover:bg-[#171B24]"
                                        >
                                          <div className="min-w-0">
                                            <div className="truncate font-semibold text-[#F5F5F5]">
                                              {st.symbol}
                                            </div>
                                            <div className="mt-0.5 flex items-center gap-1 text-[9px]">
                                              <span className="text-[#8A93A5]">
                                                Wt{" "}
                                                {st.sector_weight_pct > 0
                                                  ? `${st.sector_weight_pct.toFixed(2)}%`
                                                  : "--"}
                                              </span>
                                              {st.nifty_weight_pct !== null &&
                                                st.nifty_weight_pct > 0 && (
                                                  <span className="rounded bg-[#1B2230] px-1 text-[#60A5FA]">
                                                    N50{" "}
                                                    {st.nifty_weight_pct.toFixed(
                                                      2
                                                    )}
                                                    %
                                                  </span>
                                                )}
                                            </div>
                                          </div>
                                          <span className="text-right text-[#F5F5F5]">
                                            {st.ltp.toLocaleString("en-IN", {
                                              minimumFractionDigits: 2,
                                              maximumFractionDigits: 2,
                                            })}
                                          </span>
                                          <span
                                            className={`text-right font-semibold ${
                                              up
                                                ? "text-[#10B981]"
                                                : "text-[#EF4444]"
                                            }`}
                                          >
                                            {up ? "+" : ""}
                                            {st.chg_pct.toFixed(2)}%
                                          </span>
                                          <span className="text-right text-[#8A93A5]">
                                            {st.delivery_pct.toFixed(1)}%
                                          </span>
                                          <span className="text-right text-[#8A93A5]">
                                            {st.vol_ratio.toFixed(1)}x
                                          </span>
                                        </button>
                                      );
                                    })}
                                  </div>
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
        </div>

        <div className="shrink-0 border-t border-[#1E2430] px-4 py-2.5 text-[11px] leading-snug text-[#8A93A5]">
          Tracks {sectors.length} core NSE sectoral indices (Nifty 500 universe,
          covering{" "}
          <span className="font-semibold text-[#CBD5E1] tabular-nums">
            ~
            {Math.round(
              niftyCoveragePct ??
                sectors.reduce((sum, s) => sum + s.nifty_weight_pct, 0)
            )}
            %
          </span>{" "}
          of Nifty 50 based on indicative weights; Realty sits outside Nifty
          50). Remaining Nifty 50 weight is in NBFCs, Telecom, Construction
          &amp; Consumer.
        </div>
      </div>
    </section>
  );
}
