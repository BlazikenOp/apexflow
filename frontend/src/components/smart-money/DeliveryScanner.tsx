import { useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  HelpCircle,
  ScanLine,
  Search,
  TrendingDown,
  TrendingUp,
  X,
} from "lucide-react";
import type { DeliverySignal, DeliverySpikeItem } from "../../lib/api";
import { InfoTooltip } from "../InfoTooltip";
import { MiniSparkline } from "../MiniSparkline";
import { DeliverySpikeGuideModal } from "./DeliverySpikeGuideModal";

interface DeliveryScannerProps {
  items: DeliverySpikeItem[];
  loading: boolean;
  onSelectStock: (symbol: string) => void;
}

type ViewMode = "split" | "table";
type UniverseScope = "spikes" | "all";
type SignalFilter =
  | "ALL"
  | "ACCUMULATION"
  | "BREAKOUT"
  | "DISTRIBUTION"
  | "BREAKDOWN";
type SortField =
  | "ltp"
  | "chg_pct"
  | "delivery_pct"
  | "vol_ratio"
  | "smart_money_score";
type SortDirection = "asc" | "desc";

const SIGNAL_FILTERS: { id: SignalFilter; label: string }[] = [
  { id: "ALL", label: "All" },
  { id: "ACCUMULATION", label: "Accumulation" },
  { id: "BREAKOUT", label: "Breakout" },
  { id: "DISTRIBUTION", label: "Distribution" },
  { id: "BREAKDOWN", label: "Breakdown" },
];

const SPLIT_GRID_CLASS =
  "grid grid-cols-[32px_minmax(0,1fr)_64px_76px_64px_52px] items-center gap-2";

function isSpikeStock(item: DeliverySpikeItem): boolean {
  return item.is_spike ?? item.signal !== "Neutral";
}

function getSignalBadgeLabel(
  item: Pick<DeliverySpikeItem, "signal" | "is_override">
): string {
  if (item.is_override && item.signal === "Breakout") {
    return "BREAKOUT (BY OVERRIDE)";
  }
  if (item.is_override && item.signal === "Breakdown") {
    return "BREAKDOWN (BY OVERRIDE)";
  }
  return item.signal;
}

function getSignalBadgeClass(signal: DeliverySignal): string {
  switch (signal) {
    case "Accumulation":
      return "bg-[#15803D] text-white";
    case "Breakout":
      return "bg-[#2563EB] text-white";
    case "Distribution":
      return "bg-[#DC2626] text-white";
    case "Breakdown":
      return "bg-[#C2410C] text-white";
    default:
      return "border border-[#253042] bg-[#11151E] text-[#64748B]";
  }
}

function getSignalBarClass(signal: DeliverySignal): string {
  switch (signal) {
    case "Accumulation":
      return "bg-[#22C55E]";
    case "Breakout":
      return "bg-[#3B82F6]";
    case "Distribution":
      return "bg-[#EF4444]";
    case "Breakdown":
      return "bg-[#F97316]";
    default:
      return "bg-[#475569]";
  }
}

function getActiveFilterClass(filterId: SignalFilter, active: boolean): string {
  if (!active) {
    return "font-semibold text-[#8A93A5] hover:text-[#F5F5F5]";
  }
  switch (filterId) {
    case "ACCUMULATION":
      return "bg-[#15803D] font-bold text-white";
    case "BREAKOUT":
      return "bg-[#2563EB] font-bold text-white";
    case "DISTRIBUTION":
      return "bg-[#DC2626] font-bold text-white";
    case "BREAKDOWN":
      return "bg-[#C2410C] font-bold text-white";
    default:
      return "bg-[#F5F5F5] font-bold text-black";
  }
}

export function DeliveryScanner({
  items,
  loading,
  onSelectStock,
}: DeliveryScannerProps) {
  const [viewMode, setViewMode] = useState<ViewMode>("split");
  const [scope, setScope] = useState<UniverseScope>("spikes");
  const [query, setQuery] = useState("");
  const [signalFilter, setSignalFilter] = useState<SignalFilter>("ALL");
  const [sortField, setSortField] = useState<SortField>("smart_money_score");
  const [sortDir, setSortDir] = useState<SortDirection>("desc");
  const [guideOpen, setGuideOpen] = useState(false);

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortDir((prev) => (prev === "desc" ? "asc" : "desc"));
    } else {
      setSortField(field);
      setSortDir("desc");
    }
  };

  const {
    accumulationSpikes,
    breakoutSpikes,
    distributionSpikes,
    breakdownSpikes,
    spikesCount,
  } = useMemo(() => {
    const accum = items
      .filter((i) => i.signal === "Accumulation")
      .sort((a, b) => b.smart_money_score - a.smart_money_score);

    const brkOut = items
      .filter((i) => i.signal === "Breakout")
      .sort((a, b) => b.smart_money_score - a.smart_money_score);

    const dist = items
      .filter((i) => i.signal === "Distribution")
      .sort((a, b) => b.smart_money_score - a.smart_money_score || b.vol_ratio - a.vol_ratio);

    const brkDown = items
      .filter((i) => i.signal === "Breakdown")
      .sort((a, b) => b.smart_money_score - a.smart_money_score || b.vol_ratio - a.vol_ratio);

    const spikes = items.filter(isSpikeStock).length;

    return {
      accumulationSpikes: accum,
      breakoutSpikes: brkOut,
      distributionSpikes: dist,
      breakdownSpikes: brkDown,
      spikesCount: spikes,
    };
  }, [items]);

  const filteredAndSorted = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = items.filter((item) => {
      if (scope === "spikes" && !isSpikeStock(item)) {
        return false;
      }
      if (
        signalFilter !== "ALL" &&
        item.signal.toUpperCase() !== signalFilter
      ) {
        return false;
      }
      if (!q) return true;
      return (
        item.symbol.toLowerCase().includes(q) ||
        item.sector.toLowerCase().includes(q)
      );
    });

    return [...filtered].sort((a, b) => {
      const diff = a[sortField] - b[sortField];
      return sortDir === "asc" ? diff : -diff;
    });
  }, [items, scope, query, signalFilter, sortField, sortDir]);

  const renderSortIcon = (field: SortField) => {
    if (sortField !== field) {
      return <ArrowUpDown className="h-3 w-3 opacity-40" />;
    }
    return sortDir === "asc" ? (
      <ArrowUp className="h-3 w-3 text-[#10B981]" />
    ) : (
      <ArrowDown className="h-3 w-3 text-[#10B981]" />
    );
  };

  const renderSplitQuadrant = (opts: {
    title: string;
    subtitle: string;
    emptyText: string;
    rows: DeliverySpikeItem[];
    isBullish: boolean;
    accentTextCls: string;
    countBadgeCls: string;
    showColHeader?: boolean;
  }) => {
    const Icon = opts.isBullish ? TrendingUp : TrendingDown;
    return (
      <div className="flex flex-col">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1E2430] bg-black/60 px-5 py-2.5">
          <div className="flex items-center gap-2">
            <Icon className={`h-3.5 w-3.5 shrink-0 ${opts.accentTextCls}`} />
            <span className={`text-[12px] font-semibold ${opts.accentTextCls}`}>
              {opts.title}
            </span>
            <span
              className={`rounded px-1.5 py-0.5 text-[10px] font-bold tabular-nums text-white ${opts.countBadgeCls}`}
            >
              {opts.rows.length}
            </span>
          </div>
          <span className="text-[10px] font-normal tabular-nums text-[#64748B]">
            {opts.subtitle}
          </span>
        </div>

        {opts.showColHeader && (
          <div
            className={`${SPLIT_GRID_CLASS} border-b border-[#1E2430] bg-black/30 px-5 py-2 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]`}
          >
            <span>#</span>
            <span>Stock</span>
            <span className="text-center">Trend</span>
            <span className="text-right">Delivery %</span>
            <span className="text-right">Volume</span>
            <span className="text-right">Score</span>
          </div>
        )}

        <div className="divide-y divide-[#1E2430]">
          {loading ? (
            Array.from({ length: 3 }).map((_, idx) => (
              <div
                key={idx}
                className="h-[52px] animate-pulse bg-[#0E1117] px-5 py-2.5"
              />
            ))
          ) : opts.rows.length === 0 ? (
            <div className="px-5 py-4 text-[11px] text-[#8A93A5]">
              {opts.emptyText}
            </div>
          ) : (
            opts.rows.map((row, idx) => (
              <button
                key={row.symbol}
                type="button"
                onClick={() => onSelectStock(row.symbol)}
                className={`${SPLIT_GRID_CLASS} w-full cursor-pointer px-5 py-2.5 text-left transition-colors duration-150 hover:bg-[#171B24]`}
              >
                <span className="text-[11px] font-semibold tabular-nums text-[#8A93A5]">
                  #{String(idx + 1).padStart(2, "0")}
                </span>
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-[12px] font-semibold text-[#F5F5F5]">
                      {row.symbol}
                    </span>
                    <span
                      className={`shrink-0 text-[11px] font-semibold tabular-nums ${
                        opts.isBullish ? "text-[#10B981]" : "text-[#EF4444]"
                      }`}
                    >
                      {opts.isBullish ? "+" : ""}
                      {row.chg_pct.toFixed(2)}%
                    </span>
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5">
                    <p className="truncate text-[10px] text-[#8A93A5]">
                      {row.sector}
                    </p>
                    <span
                      className={`shrink-0 whitespace-nowrap rounded px-1.5 py-[1px] text-[9px] font-bold uppercase tracking-wide ${getSignalBadgeClass(
                        row.signal
                      )}`}
                    >
                      {getSignalBadgeLabel(row)}
                    </span>
                  </div>
                </div>
                <div className="flex justify-center">
                  <MiniSparkline
                    seed={row.symbol}
                    bullish={opts.isBullish}
                    width={52}
                    height={18}
                  />
                </div>
                <span className="text-right text-[12px] font-medium tabular-nums text-[#F5F5F5]">
                  {row.delivery_pct.toFixed(1)}%
                </span>
                <span className="text-right text-[12px] font-medium tabular-nums text-[#8A93A5]">
                  {row.vol_ratio.toFixed(2)}x
                </span>
                <span
                  className={`text-right text-[12px] font-bold tabular-nums ${opts.accentTextCls}`}
                >
                  {row.smart_money_score}
                </span>
              </button>
            ))
          )}
        </div>
      </div>
    );
  };

  return (
    <section
      aria-label="Delivery Spike Scanner"
      className="flex flex-col rounded-lg border border-[#1E2430] bg-[#0E1117]"
    >
      {/* Header with inline plain-English subtitle + Split Boards | Full Table Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E2430] px-5 py-3.5">
        <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <ScanLine className="h-4 w-4 shrink-0 text-[#10B981]" />
            <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
              Delivery Spike Scanner
            </h2>
            {!loading && (
              <span className="rounded bg-[#1C212B] px-1.5 py-0.5 text-[10px] font-semibold tabular-nums text-[#E5E7EB]">
                {viewMode === "split" ? spikesCount : filteredAndSorted.length}
              </span>
            )}
            <button
              type="button"
              onClick={() => setGuideOpen(true)}
              className="pressable inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-[#60A5FA] hover:bg-[#171B24] hover:text-[#93C5FD]"
            >
              <HelpCircle className="h-3.5 w-3.5" />
              <span>How to read this?</span>
            </button>
          </div>
          <p className="text-[12px] text-[#8A93A5]">
            Stocks seeing unusually high delivery buying or selling vs. their
            20-day average. Spots real accumulation, not just intraday noise.
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {/* SPLIT BOARDS | FULL TABLE Toggle with Solid #F5F5F5 Active Pill */}
          <div className="relative grid grid-cols-2 rounded border border-[#1E2430] bg-black p-0.5">
            <div
              aria-hidden="true"
              className="segmented-pill pointer-events-none absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-[3px] bg-[#F5F5F5]"
              style={{
                transform: `translate3d(${viewMode === "split" ? 0 : 100}%, 0, 0)`,
              }}
            />
            {(
              [
                { id: "split", label: "Split Boards" },
                { id: "table", label: "Full Table" },
              ] as const
            ).map((mode) => {
              const active = viewMode === mode.id;
              return (
                <button
                  key={mode.id}
                  type="button"
                  onClick={() => setViewMode(mode.id)}
                  className={`pressable relative z-10 cursor-pointer whitespace-nowrap px-3 py-0.5 text-[11px] ${
                    active
                      ? "font-bold text-black"
                      : "font-medium text-[#8A93A5] hover:text-[#F5F5F5]"
                  }`}
                >
                  {mode.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* View Mode 1: Symmetric 2x2 Split Momentum Boards (Zero hidden spikes) */}
      {viewMode === "split" ? (
        <div className="grid flex-1 grid-cols-1 divide-y divide-[#1E2430] lg:grid-cols-2 lg:divide-x lg:divide-y-0">
          {/* Left Column: Bullish Spikes (Accumulation + Breakout) */}
          <div className="flex flex-col divide-y divide-[#1E2430]">
            {renderSplitQuadrant({
              title: "Bullish Accumulation",
              subtitle: "Price >= +0.5% · Vol >= 1.2x · Del >= 55%",
              emptyText: "No stocks met Accumulation criteria today.",
              rows: accumulationSpikes,
              isBullish: true,
              accentTextCls: "text-[#10B981]",
              countBadgeCls: "bg-[#15803D]",
              showColHeader: true,
            })}
            {renderSplitQuadrant({
              title: "Bullish Breakout Momentum",
              subtitle: "Price >= +0.5% · Vol >= 1.5x · Del 25% to <55%",
              emptyText: "No stocks met Breakout criteria today.",
              rows: breakoutSpikes,
              isBullish: true,
              accentTextCls: "text-[#3B82F6]",
              countBadgeCls: "bg-[#2563EB]",
            })}
          </div>

          {/* Right Column: Bearish Spikes (Distribution + Breakdown) */}
          <div className="flex flex-col divide-y divide-[#1E2430]">
            {renderSplitQuadrant({
              title: "Bearish Distribution",
              subtitle: "Price <= -0.5% · Vol >= 1.2x · Del >= 55%",
              emptyText: "No stocks met Distribution criteria today.",
              rows: distributionSpikes,
              isBullish: false,
              accentTextCls: "text-[#EF4444]",
              countBadgeCls: "bg-[#DC2626]",
              showColHeader: true,
            })}
            {renderSplitQuadrant({
              title: "Bearish Breakdown Momentum",
              subtitle: "Price <= -0.5% · Vol >= 1.5x · Del 25% to <55%",
              emptyText: "No stocks met Breakdown criteria today.",
              rows: breakdownSpikes,
              isBullish: false,
              accentTextCls: "text-[#F97316]",
              countBadgeCls: "bg-[#C2410C]",
            })}
          </div>
        </div>
      ) : (
        /* View Mode 2: Full Filterable & Sortable Table (All ~200+ F&O Stocks) */
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1E2430] bg-black/50 px-5 py-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#8A93A5]" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Filter symbol / sector"
                  aria-label="Filter by symbol or sector"
                  className="h-7 w-48 rounded border border-[#1E2430] bg-black pl-8 pr-7 text-[11px] text-[#F5F5F5] placeholder:text-[#8A93A5] focus:border-[#2A3242] focus:outline-none"
                />
                {query && (
                  <button
                    type="button"
                    onClick={() => setQuery("")}
                    aria-label="Clear search"
                    className="pressable absolute right-1.5 top-1/2 -translate-y-1/2 cursor-pointer rounded p-0.5 text-[#8A93A5] hover:text-[#F5F5F5]"
                  >
                    <X className="h-3 w-3" />
                  </button>
                )}
              </div>

              {/* Spikes Only | All F&O Universe Pill */}
              <div
                role="group"
                aria-label="Universe scope"
                className="flex items-center rounded border border-[#1E2430] bg-black p-0.5"
              >
                <button
                  type="button"
                  onClick={() => setScope("spikes")}
                  className={`pressable cursor-pointer rounded-[3px] px-2.5 py-0.5 text-[10px] tabular-nums transition-colors duration-150 ${
                    scope === "spikes"
                      ? "bg-[#F5F5F5] font-bold text-black"
                      : "font-semibold text-[#8A93A5] hover:text-[#F5F5F5]"
                  }`}
                >
                  Spikes Only ({spikesCount})
                </button>
                <button
                  type="button"
                  onClick={() => setScope("all")}
                  className={`pressable cursor-pointer rounded-[3px] px-2.5 py-0.5 text-[10px] tabular-nums transition-colors duration-150 ${
                    scope === "all"
                      ? "bg-[#F5F5F5] font-bold text-black"
                      : "font-semibold text-[#8A93A5] hover:text-[#F5F5F5]"
                  }`}
                >
                  All F&amp;O ({items.length})
                </button>
              </div>
            </div>

            <div
              role="group"
              aria-label="Filter by signal"
              className="flex items-center rounded border border-[#1E2430] bg-black p-0.5"
            >
              {SIGNAL_FILTERS.map((filter) => {
                const active = signalFilter === filter.id;
                return (
                  <button
                    key={filter.id}
                    type="button"
                    onClick={() => setSignalFilter(filter.id)}
                    className={`pressable cursor-pointer rounded-[3px] px-2.5 py-0.5 text-[10px] transition-colors duration-150 ${getActiveFilterClass(
                      filter.id,
                      active
                    )}`}
                  >
                    {filter.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="max-h-[540px] overflow-auto">
            <table className="w-full border-collapse text-left">
              <thead className="sticky top-0 z-10 bg-[#0E1117]">
                <tr className="border-b border-[#1E2430] text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                  <th className="px-5 py-2.5">Symbol</th>
                  <th className="px-3 py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => handleSort("ltp")}
                      className="pressable inline-flex cursor-pointer items-center gap-1 hover:text-[#F5F5F5]"
                    >
                      LTP {renderSortIcon("ltp")}
                    </button>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => handleSort("chg_pct")}
                      className="pressable inline-flex cursor-pointer items-center gap-1 hover:text-[#F5F5F5]"
                    >
                      Chg % {renderSortIcon("chg_pct")}
                    </button>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <div className="inline-flex items-center justify-end gap-1">
                      <button
                        type="button"
                        onClick={() => handleSort("delivery_pct")}
                        className="pressable inline-flex cursor-pointer items-center gap-1 hover:text-[#F5F5F5]"
                      >
                        Delivery % {renderSortIcon("delivery_pct")}
                      </button>
                      <InfoTooltip
                        title="Delivery %"
                        content="Percentage of today's shares actually taken home for delivery instead of squared off intraday. Higher values point to real buying or selling."
                      />
                    </div>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <div className="inline-flex items-center justify-end gap-1">
                      <button
                        type="button"
                        onClick={() => handleSort("vol_ratio")}
                        className="pressable inline-flex cursor-pointer items-center gap-1 hover:text-[#F5F5F5]"
                      >
                        Volume Ratio {renderSortIcon("vol_ratio")}
                      </button>
                      <InfoTooltip
                        title="Volume Ratio"
                        content="Today's volume compared to its 20-day average. Anything above 1.5x means unusually heavy participation."
                      />
                    </div>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <div className="inline-flex items-center justify-end gap-1">
                      <button
                        type="button"
                        onClick={() => handleSort("smart_money_score")}
                        className="pressable inline-flex cursor-pointer items-center gap-1 hover:text-[#F5F5F5]"
                      >
                        Score {renderSortIcon("smart_money_score")}
                      </button>
                      <InfoTooltip
                        title="Accumulation Score"
                        align="right"
                        wide
                        content="0 to 100 composite score combining Volume Ratio vs. 20D average, Delivery %, and price magnitude. Active spikes (Accumulation, Breakout, Distribution, Breakdown) score 40 to 100; Neutral stocks cap at 0 to 39."
                      />
                    </div>
                  </th>
                  <th className="px-5 py-2.5 text-right">
                    <div className="inline-flex items-center justify-end gap-1">
                      <span>Signal</span>
                      <InfoTooltip
                        title="Scanner Signals (Exact Criteria)"
                        align="right"
                        wide
                        content={
                          <ul className="space-y-1.5 text-[11px] leading-relaxed">
                            <li>
                              <strong className="font-semibold text-[#22C55E]">
                                ACCUMULATION:
                              </strong>{" "}
                              Price &gt;= +0.5%, Vol &gt;= 1.2x, Delivery &gt;= 55%.
                              Quiet institutional buying into demat accounts.
                            </li>
                            <li>
                              <strong className="font-semibold text-[#3B82F6]">
                                BREAKOUT:
                              </strong>{" "}
                              Price &gt;= +0.5%, Vol &gt;= 1.5x, Delivery 25% to &lt;55%.
                              High-volume bullish momentum backed by meaningful delivery.
                            </li>
                            <li>
                              <strong className="font-semibold text-[#EF4444]">
                                DISTRIBUTION:
                              </strong>{" "}
                              Price &lt;= -0.5%, Vol &gt;= 1.2x, Delivery &gt;= 55%.
                              Heavy institutional selling into weakness.
                            </li>
                            <li>
                              <strong className="font-semibold text-[#F97316]">
                                BREAKDOWN:
                              </strong>{" "}
                              Price &lt;= -0.5%, Vol &gt;= 1.5x, Delivery 25% to &lt;55%.
                              High-volume bearish momentum selloff backed by meaningful
                              delivery.
                            </li>
                            <li>
                              <strong className="font-semibold text-[#F59E0B]">
                                Extreme Move Override:
                              </strong>{" "}
                              |Price| &gt;= 3%, Vol &gt;= 2.0x, Delivery &gt;= 20%, and
                              Vol x Delivery &gt;= 45% qualify as{" "}
                              <strong className="font-semibold text-[#3B82F6]">
                                BREAKOUT (BY OVERRIDE)
                              </strong>{" "}
                              or{" "}
                              <strong className="font-semibold text-[#F97316]">
                                BREAKDOWN (BY OVERRIDE)
                              </strong>{" "}
                              to catch heavy panic/euphoria moves diluted by intraday
                              scalping.
                            </li>
                            <li>
                              <strong className="font-semibold text-[#94A3B8]">
                                NEUTRAL:
                              </strong>{" "}
                              Below thresholds or pure intraday churn. Excluded from
                              Spikes Only.
                            </li>
                          </ul>
                        }
                      />
                    </div>
                  </th>
                </tr>
              </thead>

              <tbody className="divide-y divide-[#1E2430]">
                {filteredAndSorted.length === 0 ? (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-5 py-12 text-center text-[12px] text-[#8A93A5]"
                    >
                      No stocks match the active symbol/signal filter.
                    </td>
                  </tr>
                ) : (
                  filteredAndSorted.map((row) => {
                    const isUp = row.chg_pct >= 0;
                    return (
                      <tr
                        key={row.symbol}
                        onClick={() => onSelectStock(row.symbol)}
                        className="cursor-pointer transition-colors duration-150 hover:bg-[#171B24]"
                      >
                        <td className="px-5 py-2.5">
                          <div className="flex items-baseline gap-2">
                            <span className="text-[12px] font-semibold text-[#F5F5F5]">
                              {row.symbol}
                            </span>
                            <span className="text-[11px] text-[#8A93A5]">
                              {row.sector}
                            </span>
                          </div>
                        </td>

                        <td className="px-3 py-2.5 text-right text-[12px] tabular-nums text-[#F5F5F5]">
                          {row.ltp.toLocaleString("en-IN", {
                            minimumFractionDigits: 2,
                            maximumFractionDigits: 2,
                          })}
                        </td>

                        <td
                          className={`px-3 py-2.5 text-right text-[12px] font-semibold tabular-nums ${
                            isUp ? "text-[#10B981]" : "text-[#EF4444]"
                          }`}
                        >
                          {isUp ? "+" : ""}
                          {row.chg_pct.toFixed(2)}%
                        </td>

                        <td className="px-3 py-2.5 text-right">
                          <div className="inline-flex flex-col items-end gap-1">
                            <span className="text-[12px] tabular-nums text-[#F5F5F5]">
                              {row.delivery_pct.toFixed(1)}%
                            </span>
                            <div className="h-1 w-16 overflow-hidden rounded-full bg-[#1E2430]">
                              <div
                                className={`h-full rounded-full ${getSignalBarClass(
                                  row.signal
                                )}`}
                                style={{
                                  width: `${Math.min(row.delivery_pct, 100)}%`,
                                }}
                              />
                            </div>
                          </div>
                        </td>

                        <td className="px-3 py-2.5 text-right text-[12px] tabular-nums text-[#F5F5F5]">
                          {row.vol_ratio.toFixed(2)}x
                        </td>

                        <td
                          className={`px-3 py-2.5 text-right text-[12px] font-semibold tabular-nums ${
                            row.signal === "Neutral"
                              ? "text-[#8A93A5]"
                              : "text-[#F5F5F5]"
                          }`}
                        >
                          {row.smart_money_score}
                        </td>

                        <td className="px-5 py-2.5 text-right">
                          <span
                            className={`inline-flex items-center whitespace-nowrap rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${getSignalBadgeClass(
                              row.signal
                            )}`}
                          >
                            {getSignalBadgeLabel(row)}
                          </span>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </>
      )}

      <div className="mt-auto flex items-center justify-between border-t border-[#1E2430] px-5 py-3 text-[11px] text-[#8A93A5]">
        <span>Delivery % vs 20-day baseline · Click any stock to inspect chart</span>
        <span className="font-medium">NSE Cash · F&amp;O Universe</span>
      </div>

      <DeliverySpikeGuideModal
        open={guideOpen}
        onClose={() => setGuideOpen(false)}
      />
    </section>
  );
}
