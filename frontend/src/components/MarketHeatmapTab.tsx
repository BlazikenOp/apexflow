import { useEffect, useMemo, useRef, useState } from "react";
import * as echarts from "echarts";
import { HelpCircle, LayoutGrid, RotateCcw, Search, X } from "lucide-react";
import {
  fetchFOHeatmap,
  type FOHeatmapResponse,
  type HeatmapBuildup,
  type HeatmapStockItem,
} from "../lib/api";
import { HeatmapGuideModal } from "./HeatmapGuideModal";
import { StockDetailDrawer } from "./StockDetailDrawer";

interface MarketHeatmapTabProps {
  onOpenInOIRadar: (symbol: string) => void;
  onDataLoaded?: () => void;
}

type HeatmapMode = "buildup" | "price" | "iv";
type QuickPriceFilter = "advancers" | "decliners" | null;
type QuickIVFilter = "cheap" | "expensive" | null;

function getPriceTileColor(chgPct: number): string {
  if (chgPct >= 3) return "#15803D";
  if (chgPct >= 1) return "#166534";
  if (chgPct > 0) return "#14532D";
  if (chgPct === 0) return "#1E2430";
  if (chgPct > -1) return "#7F1D1D";
  if (chgPct > -3) return "#991B1B";
  return "#DC2626";
}

function getBuildupTileMeta(buildup: HeatmapBuildup): {
  color: string;
  tag: string;
} {
  switch (buildup) {
    case "Long Buildup":
      return { color: "#15803D", tag: "LB" };
    case "Short Covering":
      return { color: "#1D4ED8", tag: "SC" };
    case "Short Buildup":
      return { color: "#B91C1C", tag: "SB" };
    case "Long Unwinding":
      return { color: "#B45309", tag: "LU" };
    case "Neutral":
      return { color: "#1E2430", tag: "NT" };
  }
}

function getIVPercentileColor(ivPctl: number | null | undefined): string {
  if (ivPctl === null || ivPctl === undefined) return "#1E2430";
  if (ivPctl <= 20) return "#15803D";
  if (ivPctl < 50) return "#115E59";
  if (ivPctl < 80) return "#B45309";
  return "#B91C1C";
}

function getIVPercentileTooltipColor(
  ivPctl: number | null | undefined
): string {
  if (ivPctl === null || ivPctl === undefined) return "#8A93A5";
  if (ivPctl <= 20) return "#10B981";
  if (ivPctl < 50) return "#2DD4BF";
  if (ivPctl < 80) return "#F59E0B";
  return "#EF4444";
}

type ActiveBuildupKey = Exclude<HeatmapBuildup, "Neutral">;

const BULLISH_ACTIONS: { key: ActiveBuildupKey; label: string; dotColor: string; activeClass: string }[] = [
  {
    key: "Long Buildup",
    label: "Long Buildup",
    dotColor: "bg-[#15803D]",
    activeClass: "border-[#22C55E] bg-[#15803D] text-white",
  },
  {
    key: "Short Covering",
    label: "Short Covering",
    dotColor: "bg-[#1D4ED8]",
    activeClass: "border-[#3B82F6] bg-[#1D4ED8] text-white",
  },
];

const BEARISH_ACTIONS: { key: ActiveBuildupKey; label: string; dotColor: string; activeClass: string }[] = [
  {
    key: "Short Buildup",
    label: "Short Buildup",
    dotColor: "bg-[#B91C1C]",
    activeClass: "border-[#EF4444] bg-[#B91C1C] text-white",
  },
  {
    key: "Long Unwinding",
    label: "Long Unwinding",
    dotColor: "bg-[#C2410C]",
    activeClass: "border-[#F97316] bg-[#C2410C] text-white",
  },
];

export function MarketHeatmapTab({
  onOpenInOIRadar,
  onDataLoaded,
}: MarketHeatmapTabProps) {
  const onDataLoadedRef = useRef(onDataLoaded);
  onDataLoadedRef.current = onDataLoaded;
  const [data, setData] = useState<FOHeatmapResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [mode, setMode] = useState<HeatmapMode>("buildup");
  const [selectedSector, setSelectedSector] = useState<string>("ALL");
  const [query, setQuery] = useState("");
  const [selectedBuildups, setSelectedBuildups] = useState<HeatmapBuildup[]>([]);
  const [priceFilter, setPriceFilter] = useState<QuickPriceFilter>(null);
  const [ivFilter, setIvFilter] = useState<QuickIVFilter>(null);
  const [drawerSymbol, setDrawerSymbol] = useState<string | null>(null);
  const [guideOpen, setGuideOpen] = useState(false);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const instanceRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function loadHeatmap() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchFOHeatmap(controller.signal);
        setData(res);
        if (!controller.signal.aborted) {
          onDataLoadedRef.current?.();
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load F&O Market Heatmap."
        );
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void loadHeatmap();
    return () => controller.abort();
  }, []);

  const baseFilteredItems = useMemo(() => {
    if (!data) return [];
    const trimmed = query.trim().toUpperCase();
    return data.items.filter((item) => {
      if (selectedSector !== "ALL" && item.sector !== selectedSector) {
        return false;
      }
      if (trimmed && !item.symbol.toUpperCase().includes(trimmed)) {
        return false;
      }
      return true;
    });
  }, [data, selectedSector, query]);

  const buildupCounts = useMemo(() => {
    return {
      "Long Buildup": baseFilteredItems.filter(
        (i) => i.futures_buildup === "Long Buildup"
      ).length,
      "Short Covering": baseFilteredItems.filter(
        (i) => i.futures_buildup === "Short Covering"
      ).length,
      "Short Buildup": baseFilteredItems.filter(
        (i) => i.futures_buildup === "Short Buildup"
      ).length,
      "Long Unwinding": baseFilteredItems.filter(
        (i) => i.futures_buildup === "Long Unwinding"
      ).length,
    };
  }, [baseFilteredItems]);

  const oiFilteredItems = useMemo(() => {
    if (selectedBuildups.length === 0) return baseFilteredItems;
    const allowed = new Set(selectedBuildups);
    return baseFilteredItems.filter((item) =>
      allowed.has(item.futures_buildup)
    );
  }, [baseFilteredItems, selectedBuildups]);

  const activeSummary = useMemo(() => {
    return {
      advancers: oiFilteredItems.filter((i) => i.chg_pct > 0).length,
      decliners: oiFilteredItems.filter((i) => i.chg_pct < 0).length,
      ivCheap: oiFilteredItems.filter(
        (i) =>
          i.iv_percentile !== null &&
          i.iv_percentile !== undefined &&
          i.iv_percentile <= 20
      ).length,
      ivExpensive: oiFilteredItems.filter(
        (i) =>
          i.iv_percentile !== null &&
          i.iv_percentile !== undefined &&
          i.iv_percentile >= 80
      ).length,
    };
  }, [oiFilteredItems]);

  const filteredItems = useMemo(() => {
    return oiFilteredItems.filter((item) => {
      if (mode === "price" && priceFilter) {
        if (priceFilter === "advancers" && !(item.chg_pct > 0)) return false;
        if (priceFilter === "decliners" && !(item.chg_pct < 0)) return false;
      }
      if (mode === "iv" && ivFilter) {
        const p = item.iv_percentile;
        if (p === null || p === undefined) return false;
        if (ivFilter === "cheap" && !(p <= 20)) return false;
        if (ivFilter === "expensive" && !(p >= 80)) return false;
      }
      return true;
    });
  }, [oiFilteredItems, mode, priceFilter, ivFilter]);

  const hasActiveFilters =
    selectedSector !== "ALL" ||
    query.trim() !== "" ||
    selectedBuildups.length > 0 ||
    priceFilter !== null ||
    ivFilter !== null;

  const handleModeChange = (nextMode: HeatmapMode) => {
    setMode(nextMode);
    if (nextMode !== "price") setPriceFilter(null);
    if (nextMode !== "iv") setIvFilter(null);
  };

  const handleToggleBuildup = (action: HeatmapBuildup) => {
    setSelectedBuildups((prev) =>
      prev.includes(action)
        ? prev.filter((item) => item !== action)
        : [...prev, action]
    );
  };

  const handleResetFilters = () => {
    setQuery("");
    setSelectedSector("ALL");
    setSelectedBuildups([]);
    setPriceFilter(null);
    setIvFilter(null);
  };

  useEffect(() => {
    const el = containerRef.current;
    if (!el || loading || !data || filteredItems.length === 0) {
      if (instanceRef.current) {
        instanceRef.current.dispose();
        instanceRef.current = null;
      }
      return;
    }

    const instance =
      echarts.getInstanceByDom(el) ??
      echarts.init(el, undefined, { renderer: "canvas" });
    instanceRef.current = instance;

    const bySector = new Map<string, HeatmapStockItem[]>();
    for (const item of filteredItems) {
      const list = bySector.get(item.sector) ?? [];
      list.push(item);
      bySector.set(item.sector, list);
    }

    const sectorNodes = Array.from(bySector.entries()).map(
      ([sectorName, stocks]) => ({
        name: sectorName,
        children: stocks.map((stock) => {
          const buildupMeta = getBuildupTileMeta(stock.futures_buildup);
          const color =
            mode === "price"
              ? getPriceTileColor(stock.chg_pct)
              : mode === "iv"
                ? getIVPercentileColor(stock.iv_percentile)
                : buildupMeta.color;
          const sign = stock.chg_pct >= 0 ? "+" : "";

          let formatterStr: string;
          if (mode === "price") {
            formatterStr = `{sym|${stock.symbol}}\n{sub|${sign}${stock.chg_pct.toFixed(2)}%}`;
          } else if (mode === "iv") {
            if (stock.atm_iv !== null && stock.atm_iv !== undefined) {
              const ivChgTxt =
                stock.atm_iv_chg !== null && stock.atm_iv_chg !== undefined
                  ? ` (${stock.atm_iv_chg >= 0 ? "+" : ""}${stock.atm_iv_chg.toFixed(2)})`
                  : "";
              const ivpTxt =
                stock.iv_percentile !== null &&
                stock.iv_percentile !== undefined
                  ? `IVP ${stock.iv_percentile.toFixed(1)}%`
                  : "IVP --";
              formatterStr = `{sym|${stock.symbol}}\n{sub|${stock.atm_iv.toFixed(2)}%${ivChgTxt}}\n{meta|${ivpTxt}}`;
            } else {
              formatterStr = `{sym|${stock.symbol}}\n{sub|--}`;
            }
          } else {
            formatterStr = `{sym|${stock.symbol}}\n{sub|${buildupMeta.tag}}`;
          }

          return {
            name: stock.symbol,
            stockSymbol: stock.symbol,
            stockData: stock,
            value: Number(
              Math.sqrt(Math.max(stock.turnover_cr, 50)).toFixed(2)
            ),
            itemStyle: {
              color,
              borderColor: "#000000",
              borderWidth: 1.5,
            },
            label: {
              show: true,
              position: "inside" as const,
              formatter: formatterStr,
              rich: {
                sym: {
                  color: "#FFFFFF",
                  fontFamily: "Inter, sans-serif",
                  fontSize: 11,
                  fontWeight: 700,
                  lineHeight: 14,
                  align: "center" as const,
                },
                sub: {
                  color: "rgba(255, 255, 255, 0.94)",
                  fontFamily: "Inter, sans-serif",
                  fontSize: mode === "iv" ? 9.5 : 10,
                  fontWeight: 600,
                  lineHeight: 12,
                  align: "center" as const,
                },
                meta: {
                  color: "rgba(255, 255, 255, 0.85)",
                  fontFamily: "Inter, sans-serif",
                  fontSize: 9.5,
                  fontWeight: 600,
                  lineHeight: 12,
                  align: "center" as const,
                },
              },
            },
          };
        }),
      })
    );

    instance.setOption(
      {
        backgroundColor: "#000000",
        animationDuration: 260,
        tooltip: {
          trigger: "item",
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
            const p = params as {
              data?: {
                stockData?: HeatmapStockItem;
                name?: string;
              };
            };
            const s = p?.data?.stockData;
            if (!s) {
              return `<div style="font-family:Inter,sans-serif;font-weight:700;color:#F5F5F5;">${p?.data?.name ?? ""}</div>`;
            }
            const chgColor = s.chg_pct >= 0 ? "#10B981" : "#EF4444";
            const chgSign = s.chg_pct >= 0 ? "+" : "";
            const oiColor = s.futures_oi_chg_pct >= 0 ? "#10B981" : "#EF4444";
            const oiSign = s.futures_oi_chg_pct >= 0 ? "+" : "";
            const bMeta = getBuildupTileMeta(s.futures_buildup);

            const hasIv = s.atm_iv !== null && s.atm_iv !== undefined;
            const hasIvChg =
              s.atm_iv_chg !== null && s.atm_iv_chg !== undefined;
            const ivChgColor =
              hasIvChg && s.atm_iv_chg! > 0
                ? "#EF4444"
                : hasIvChg && s.atm_iv_chg! < 0
                  ? "#10B981"
                  : "#8A93A5";
            const ivChgSign = hasIvChg && s.atm_iv_chg! >= 0 ? "+" : "";
            const ivpColor = getIVPercentileTooltipColor(s.iv_percentile);
            const hasIvp =
              s.iv_percentile !== null && s.iv_percentile !== undefined;

            return `
              <div style="min-width:240px;font-family:Inter,sans-serif;font-variant-numeric:tabular-nums;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:6px;padding-bottom:6px;border-bottom:1px solid #1E2430;">
                  <div>
                    <div style="font-weight:700;font-size:13px;color:#F5F5F5;">${s.symbol}</div>
                    <div style="font-size:10px;color:#8A93A5;">${s.sector}</div>
                  </div>
                  <span style="background:${bMeta.color};color:#FFFFFF;padding:2px 6px;border-radius:4px;font-size:10px;font-weight:700;">
                    ${s.futures_buildup}
                  </span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#8A93A5;">LTP / 1D Chg</span>
                  <span style="font-weight:600;color:#F5F5F5;">
                    ₹${s.ltp.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    <span style="color:${chgColor};"> (${chgSign}${s.chg_pct.toFixed(2)}%)</span>
                  </span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#8A93A5;">Turnover</span>
                  <span style="font-weight:600;color:#F5F5F5;">₹${s.turnover_cr.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} Cr</span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#8A93A5;">Delivery %</span>
                  <span style="font-weight:600;color:#F5F5F5;">${s.delivery_pct.toFixed(1)}%</span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;">
                  <span style="color:#8A93A5;">Futures OI Chg</span>
                  <span style="font-weight:600;color:${oiColor};">${oiSign}${s.futures_oi_chg_pct.toFixed(2)}%</span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;padding-top:4px;border-top:1px solid #1E2430;">
                  <span style="color:#8A93A5;">ATM IV (1D Chg)</span>
                  <span style="font-weight:600;color:#F5F5F5;">
                    ${hasIv ? `${s.atm_iv!.toFixed(2)}%` : "--"}
                    ${hasIvChg ? `<span style="color:${ivChgColor};"> (${ivChgSign}${s.atm_iv_chg!.toFixed(2)})</span>` : ""}
                  </span>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:11px;">
                  <span style="color:#8A93A5;">IV Percentile (1Y)</span>
                  <span style="font-weight:700;color:${ivpColor};">${hasIvp ? `${s.iv_percentile!.toFixed(1)}%` : "--"}</span>
                </div>
              </div>
            `;
          },
        },
        series: [
          {
            type: "treemap",
            roam: false,
            nodeClick: false,
            width: "100%",
            height: "100%",
            breadcrumb: { show: false },
            labelLayout: { hideOverlap: true },
            levels: [
              {
                itemStyle: {
                  borderColor: "#000000",
                  borderWidth: 2,
                  gapWidth: 2,
                },
              },
              {
                upperLabel: {
                  show: true,
                  height: 22,
                  color: "#E5E7EB",
                  backgroundColor: "#111622",
                  fontFamily: "Inter, sans-serif",
                  fontSize: 11,
                  fontWeight: 600,
                  padding: [0, 8],
                },
                itemStyle: {
                  borderColor: "#000000",
                  borderWidth: 2,
                  gapWidth: 2,
                },
              },
              {
                itemStyle: {
                  borderColor: "#000000",
                  borderWidth: 1.5,
                  gapWidth: 2,
                },
              },
            ],
            data: sectorNodes,
          },
        ],
      },
      true
    );

    const handleClick = (params: unknown) => {
      const p = params as { data?: { stockSymbol?: string } };
      const sym = p?.data?.stockSymbol;
      if (sym) {
        setDrawerSymbol(sym);
      }
    };
    instance.off("click");
    instance.on("click", handleClick);

    const observer = new ResizeObserver(() => {
      instance.resize();
    });
    observer.observe(el);

    return () => {
      instance.off("click", handleClick);
      observer.disconnect();
    };
  }, [data, filteredItems, loading, mode]);

  useEffect(() => {
    return () => {
      instanceRef.current?.dispose();
      instanceRef.current = null;
    };
  }, []);

  const modeIndex = mode === "buildup" ? 0 : mode === "price" ? 1 : 2;

  if (error) {
    return (
      <div className="panel-enter rounded-lg border border-[#EF4444]/35 bg-[#0E1117] p-6 text-center">
        <p className="text-[12px] font-medium text-[#EF4444]">{error}</p>
        <p className="mt-1 text-[12px] text-[#8A93A5]">
          Confirm FastAPI is running on port 8000 and retry.
        </p>
      </div>
    );
  }

  return (
    <div className="panel-enter space-y-4">
      <section
        aria-label="NSE F&O Market Heatmap"
        className="overflow-hidden rounded-lg border border-[#1E2430] bg-[#0E1117]"
      >
        {/* Top Control Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E2430] px-5 py-3.5">
          {/* Left: Title + How to read? + 3-Mode Switcher */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <LayoutGrid className="h-4 w-4 text-[#10B981]" />
              <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
                F&amp;O Market Heatmap
              </h2>
              <button
                type="button"
                onClick={() => setGuideOpen(true)}
                className="pressable inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-[#60A5FA] hover:bg-[#171B24] hover:text-[#93C5FD]"
              >
                <HelpCircle className="h-3.5 w-3.5" />
                <span>How to read this?</span>
              </button>
            </div>

            <div className="relative grid grid-cols-3 rounded border border-[#1E2430] bg-black p-0.5">
              <div
                aria-hidden="true"
                className="segmented-pill pointer-events-none absolute inset-y-0.5 left-0.5 w-[calc(33.333%-2px)] rounded-[3px] bg-[#F5F5F5]"
                style={{
                  transform: `translate3d(${modeIndex * 100}%, 0, 0)`,
                }}
              />
              {(
                [
                  { id: "buildup", label: "Futures OI Buildup" },
                  { id: "price", label: "Price % Change" },
                  { id: "iv", label: "ATM IV & IVP" },
                ] as const
              ).map((item) => {
                const active = mode === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleModeChange(item.id)}
                    className={`pressable relative z-10 cursor-pointer whitespace-nowrap px-3 py-1 text-[11px] ${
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

          {/* Middle & Right: Sector Dropdown, Search Input, Interactive Quick Summary Filters */}
          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Filter heatmap by sector"
              value={selectedSector}
              onChange={(e) => setSelectedSector(e.target.value)}
              className="h-[32px] cursor-pointer rounded border border-[#1E2430] bg-black px-2.5 text-[11px] font-medium text-[#F5F5F5] outline-none hover:border-[#2A3242] focus:border-[#334155]"
            >
              <option value="ALL">
                All Sectors ({data?.items.length ?? 0})
              </option>
              {(data?.sectors ?? []).map((sec) => (
                <option key={sec} value={sec}>
                  {sec}
                </option>
              ))}
            </select>

            <div className="relative flex items-center">
              <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-[#8A93A5]" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search F&O stock..."
                aria-label="Filter heatmap stocks by symbol"
                className="h-[32px] w-44 rounded border border-[#1E2430] bg-black pl-8 pr-7 text-[11px] text-[#F5F5F5] placeholder-[#8A93A5] outline-none focus:border-[#334155]"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery("")}
                  aria-label="Clear stock search"
                  className="absolute right-2 cursor-pointer text-[#8A93A5] hover:text-[#F5F5F5]"
                >
                  <X className="h-3 w-3" />
                </button>
              )}
            </div>

            {mode === "price" && (
              <div className="flex items-center gap-2 text-[11px] tabular-nums">
                <button
                  type="button"
                  aria-pressed={priceFilter === "advancers"}
                  onClick={() =>
                    setPriceFilter((prev) =>
                      prev === "advancers" ? null : "advancers"
                    )
                  }
                  className={`pressable inline-flex cursor-pointer items-center gap-1 rounded border px-2.5 py-1 font-semibold transition-colors duration-150 ${
                    priceFilter === "advancers"
                      ? "border-[#22C55E] bg-[#15803D] text-white"
                      : "border-[#10B981]/35 bg-[#0B1A13] text-[#10B981] hover:border-[#22C55E]/70 hover:bg-[#0F261A]"
                  }`}
                >
                  Advancers {activeSummary.advancers}
                </button>
                <button
                  type="button"
                  aria-pressed={priceFilter === "decliners"}
                  onClick={() =>
                    setPriceFilter((prev) =>
                      prev === "decliners" ? null : "decliners"
                    )
                  }
                  className={`pressable inline-flex cursor-pointer items-center gap-1 rounded border px-2.5 py-1 font-semibold transition-colors duration-150 ${
                    priceFilter === "decliners"
                      ? "border-[#EF4444] bg-[#B91C1C] text-white"
                      : "border-[#EF4444]/35 bg-[#1A0D10] text-[#EF4444] hover:border-[#EF4444]/70 hover:bg-[#281216]"
                  }`}
                >
                  Decliners {activeSummary.decliners}
                </button>
              </div>
            )}

            {mode === "iv" && (
              <div className="flex items-center gap-2 text-[11px] tabular-nums">
                <button
                  type="button"
                  aria-pressed={ivFilter === "cheap"}
                  onClick={() =>
                    setIvFilter((prev) => (prev === "cheap" ? null : "cheap"))
                  }
                  className={`pressable inline-flex cursor-pointer items-center gap-1 rounded border px-2.5 py-1 font-semibold transition-colors duration-150 ${
                    ivFilter === "cheap"
                      ? "border-[#22C55E] bg-[#15803D] text-white"
                      : "border-[#10B981]/35 bg-[#0B1A13] text-[#10B981] hover:border-[#22C55E]/70 hover:bg-[#0F261A]"
                  }`}
                >
                  Cheap {activeSummary.ivCheap}
                </button>
                <button
                  type="button"
                  aria-pressed={ivFilter === "expensive"}
                  onClick={() =>
                    setIvFilter((prev) =>
                      prev === "expensive" ? null : "expensive"
                    )
                  }
                  className={`pressable inline-flex cursor-pointer items-center gap-1 rounded border px-2.5 py-1 font-semibold transition-colors duration-150 ${
                    ivFilter === "expensive"
                      ? "border-[#EF4444] bg-[#B91C1C] text-white"
                      : "border-[#EF4444]/35 bg-[#1A0D10] text-[#EF4444] hover:border-[#EF4444]/70 hover:bg-[#281216]"
                  }`}
                >
                  Expensive {activeSummary.ivExpensive}
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Multi-Select OI Action Filter Trays (Bullish & Bearish) */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E2430] bg-black/50 px-5 py-2.5 text-[11px] tabular-nums">
          <div className="flex flex-wrap items-center gap-3">
            {/* Bullish Tray */}
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[#166534] bg-[#07150E] px-2.5 py-1.5">
              <span className="pr-1 text-[11px] font-bold tracking-wider text-[#22C55E]">
                ▲ BULLISH
              </span>
              {BULLISH_ACTIONS.map((action) => {
                const active = selectedBuildups.includes(action.key);
                const count = buildupCounts[action.key];
                return (
                  <button
                    key={action.key}
                    type="button"
                    aria-pressed={active}
                    onClick={() => handleToggleBuildup(action.key)}
                    className={`pressable inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors duration-150 ${
                      active
                        ? action.activeClass
                        : "border-[#1E2430] bg-[#0E1117] text-[#CBD5E1] hover:border-[#2A3242] hover:bg-[#171B24]"
                    }`}
                  >
                    {!active && (
                      <span
                        className={`h-2 w-2 rounded-full ${action.dotColor}`}
                      />
                    )}
                    <span>
                      {action.label} ({count})
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Bearish Tray */}
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[#991B1B] bg-[#16080A] px-2.5 py-1.5">
              <span className="pr-1 text-[11px] font-bold tracking-wider text-[#EF4444]">
                ▼ BEARISH
              </span>
              {BEARISH_ACTIONS.map((action) => {
                const active = selectedBuildups.includes(action.key);
                const count = buildupCounts[action.key];
                return (
                  <button
                    key={action.key}
                    type="button"
                    aria-pressed={active}
                    onClick={() => handleToggleBuildup(action.key)}
                    className={`pressable inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors duration-150 ${
                      active
                        ? action.activeClass
                        : "border-[#1E2430] bg-[#0E1117] text-[#CBD5E1] hover:border-[#2A3242] hover:bg-[#171B24]"
                    }`}
                  >
                    {!active && (
                      <span
                        className={`h-2 w-2 rounded-full ${action.dotColor}`}
                      />
                    )}
                    <span>
                      {action.label} ({count})
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={handleResetFilters}
              className="pressable inline-flex cursor-pointer items-center gap-1 rounded border border-[#2A3242] bg-[#0E1117] px-2.5 py-1 text-[11px] font-semibold text-[#E5E7EB] hover:bg-[#171B24]"
            >
              <RotateCcw className="h-3 w-3" />
              <span>Reset Filters</span>
            </button>
          )}
        </div>

        {/* Treemap Canvas Area */}
        <div className="bg-black p-2">
          {loading ? (
            <div className="h-[640px] w-full animate-pulse bg-[#0E1117]" />
          ) : filteredItems.length === 0 ? (
            <div className="flex h-[640px] flex-col items-center justify-center gap-2.5 text-center">
              <p className="text-[13px] font-medium text-[#E5E7EB]">
                No F&amp;O stocks match the active filters.
              </p>
              <button
                type="button"
                onClick={handleResetFilters}
                className="pressable inline-flex cursor-pointer items-center gap-1.5 rounded border border-[#2A3242] bg-[#0E1117] px-3 py-1.5 text-[11px] font-semibold text-[#F5F5F5] hover:bg-[#171B24]"
              >
                <RotateCcw className="h-3 w-3" />
                <span>Reset Filters</span>
              </button>
            </div>
          ) : (
            <div ref={containerRef} className="h-[640px] w-full" />
          )}
        </div>

        {/* Color Legend Beneath Treemap */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#1E2430] px-5 py-3 text-[11px] text-[#8A93A5]">
          {mode === "price" ? (
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-semibold text-[#E5E7EB]">
                1D Price Change:
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#DC2626]" />
                &lt;= -3%
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#991B1B]" />
                -3% to -1%
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#7F1D1D]" />
                -1% to 0%
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#1E2430]" />
                0%
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#14532D]" />
                0% to +1%
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#166534]" />
                +1% to +3%
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#15803D]" />
                &gt;= +3%
              </span>
            </div>
          ) : mode === "iv" ? (
            <div className="flex flex-wrap items-center gap-4">
              <span className="font-semibold text-[#E5E7EB]">
                1-Year IV Percentile:
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#15803D]" />
                &lt;= 20% Cheap
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#115E59]" />
                20% to 50%
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#B45309]" />
                50% to 80%
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#B91C1C]" />
                &gt;= 80% Expensive
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#1E2430]" />
                No IV History
              </span>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-4">
              <span className="font-semibold text-[#E5E7EB]">
                Futures OI Buildup:
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#15803D]" />
                Long Buildup (LB)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#1D4ED8]" />
                Short Covering (SC)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#B91C1C]" />
                Short Buildup (SB)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#B45309]" />
                Long Unwinding (LU)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#1E2430]" />
                Neutral (NT)
              </span>
            </div>
          )}

          <span className="tabular-nums text-[10px] text-[#8A93A5]">
            Showing {filteredItems.length} of{" "}
            {data?.summary.total_stocks ?? 0} NSE F&amp;O stocks · Click any
            tile for chart
          </span>
        </div>
      </section>

      <StockDetailDrawer
        symbol={drawerSymbol}
        onClose={() => setDrawerSymbol(null)}
        onOpenInOIRadar={onOpenInOIRadar}
      />

      <HeatmapGuideModal
        open={guideOpen}
        onClose={() => setGuideOpen(false)}
        minPriceChgPct={data?.thresholds?.min_price_chg_pct ?? 0.5}
        minOiChgPct={data?.thresholds?.min_oi_chg_pct ?? 2.0}
      />
    </div>
  );
}
