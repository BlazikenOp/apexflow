import { useMemo, useState } from "react";
import { HelpCircle, RotateCcw, Search, Table2, X } from "lucide-react";
import type { IntradayPulseResponse, IntradayScannerStock } from "../../lib/api";
import { InfoTooltip } from "../InfoTooltip";
import { IntradayGuideModal } from "./IntradayGuideModal";

interface LiquidityScannerTabProps {
  data: IntradayPulseResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onSelectStock: (symbol: string) => void;
}

type QuickFilter = "all" | "rvol" | "orb" | "wall" | "sigma";
type SortField = "turnover" | "rvol" | "chg" | "vwap" | "sigma";

function isWallSqueeze(wallStatus: string): boolean {
  return (
    wallStatus === "Call Wall Breach" ||
    wallStatus === "Put Wall Breakdown" ||
    wallStatus === "Near Call Wall" ||
    wallStatus === "Near Put Wall"
  );
}

function getOrbPill(orbStatus: IntradayScannerStock["orb_status"]): {
  label: string;
  cls: string;
} {
  switch (orbStatus) {
    case "ORB High Breakout":
      return {
        label: "ORB High",
        cls: "border-[#166534] bg-[#07150E] text-[#22C55E]",
      };
    case "ORB Low Breakdown":
      return {
        label: "ORB Low",
        cls: "border-[#991B1B] bg-[#16080A] text-[#EF4444]",
      };
    case "Above ORB":
      return {
        label: "Above ORB · <VWAP",
        cls: "border-[#854D0E] bg-[#171207] text-[#F59E0B]",
      };
    case "Below ORB":
      return {
        label: "Below ORB · >VWAP",
        cls: "border-[#854D0E] bg-[#171207] text-[#F59E0B]",
      };
    default:
      return {
        label: "Inside",
        cls: "border-[#253042] bg-[#11151E] text-[#94A3B8]",
      };
  }
}

function getWallBadgeClass(wallStatus: string): string {
  if (wallStatus === "Call Wall Breach") {
    return "border-[#166534] bg-[#07150E] text-[#22C55E]";
  }
  if (wallStatus === "Put Wall Breakdown") {
    return "border-[#991B1B] bg-[#16080A] text-[#EF4444]";
  }
  if (wallStatus === "Near Call Wall" || wallStatus === "Near Put Wall") {
    return "border-[#B45309] bg-[#1B1408] text-[#F59E0B]";
  }
  return "border-[#1E2430] bg-black text-[#8A93A5]";
}

function formatNum(val: number): string {
  return val.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export function LiquidityScannerTab({
  data,
  loading,
  error,
  onRetry,
  onSelectStock,
}: LiquidityScannerTabProps) {
  const [query, setQuery] = useState("");
  const [sortBy, setSortBy] = useState<SortField>("turnover");
  const [filter, setFilter] = useState<QuickFilter>("all");
  const [guideOpen, setGuideOpen] = useState(false);

  const counts = useMemo(() => {
    const list = data?.stocks ?? [];
    return {
      all: list.length,
      rvol: list.filter((s) => s.rvol !== null && s.rvol >= 1.5).length,
      orb: list.filter(
        (s) =>
          s.orb_status === "ORB High Breakout" ||
          s.orb_status === "ORB Low Breakdown"
      ).length,
      wall: list.filter((s) => isWallSqueeze(s.wall_status)).length,
      sigma: list.filter((s) => s.past_1sigma).length,
    };
  }, [data]);

  const rows = useMemo(() => {
    const base = data?.stocks ?? [];
    const trimmed = query.trim().toUpperCase();

    const filtered = base.filter((item) => {
      if (trimmed && !item.symbol.toUpperCase().includes(trimmed)) {
        return false;
      }
      if (filter === "rvol") {
        return item.rvol !== null && item.rvol >= 1.5;
      }
      if (filter === "orb") {
        return (
          item.orb_status === "ORB High Breakout" ||
          item.orb_status === "ORB Low Breakdown"
        );
      }
      if (filter === "wall") {
        return isWallSqueeze(item.wall_status);
      }
      if (filter === "sigma") {
        return item.past_1sigma;
      }
      return true;
    });

    const sorted = [...filtered];
    sorted.sort((a, b) => {
      switch (sortBy) {
        case "rvol":
          return (b.rvol ?? -1) - (a.rvol ?? -1);
        case "chg":
          return Math.abs(b.chg_pct) - Math.abs(a.chg_pct);
        case "vwap":
          return Math.abs(b.vwap_dist_pct) - Math.abs(a.vwap_dist_pct);
        case "sigma":
          return Math.abs(b.sigma_multiple ?? 0) - Math.abs(a.sigma_multiple ?? 0);
        case "turnover":
        default:
          return b.turnover_cr - a.turnover_cr;
      }
    });
    return sorted;
  }, [data, query, filter, sortBy]);

  const maxTurnover = useMemo(() => {
    const list = data?.stocks ?? [];
    return Math.max(1, ...list.map((s) => s.turnover_cr));
  }, [data]);

  const hasActiveFilter = filter !== "all" || query.trim() !== "";

  if (loading && !data) {
    return (
      <div className="panel-enter rounded-lg border border-[#1E2430] bg-[#0E1117] p-5">
        <div className="h-10 animate-pulse rounded bg-[#171B24]" />
        <div className="mt-4 h-[520px] animate-pulse rounded bg-black" />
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
          Retry Scanner
        </button>
      </div>
    );
  }

  return (
    <div className="panel-enter space-y-4">
      <section
        aria-label="Nifty 50 Liquidity and Breakout Scanner"
        className="overflow-hidden rounded-lg border border-[#1E2430] bg-[#0E1117]"
      >
        {/* Top Control Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E2430] px-5 py-3.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <Table2 className="h-4 w-4 text-[#10B981]" />
            <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
              Nifty 50 Liquidity &amp; Breakout Scanner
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

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative flex items-center">
              <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-[#8A93A5]" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search Nifty 50 stock..."
                aria-label="Search Nifty 50 stocks"
                className="h-[32px] w-48 rounded border border-[#1E2430] bg-black pl-8 pr-7 text-[11px] text-[#F5F5F5] placeholder-[#8A93A5] outline-none focus:border-[#334155]"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery("")}
                  aria-label="Clear search"
                  className="absolute right-2 cursor-pointer text-[#8A93A5] hover:text-[#F5F5F5]"
                >
                  <X className="h-3 w-3" />
                </button>
              )}
            </div>

            <div className="flex items-center gap-1.5">
              <span className="text-[11px] text-[#8A93A5]">Sort:</span>
              <select
                aria-label="Sort intraday stocks"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortField)}
                className="h-[32px] cursor-pointer rounded border border-[#1E2430] bg-black px-2.5 text-[11px] font-medium text-[#F5F5F5] outline-none hover:border-[#2A3242] focus:border-[#334155]"
              >
                <option value="turnover">Session Turnover (₹ Cr)</option>
                <option value="rvol">RVOL</option>
                <option value="chg">Price % Chg</option>
                <option value="vwap">VWAP Dist %</option>
                <option value="sigma">1σ Move</option>
              </select>
            </div>
          </div>
        </div>

        {/* Quick Filter Pills Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-[#1E2430] bg-black/50 px-5 py-2.5 text-[11px] tabular-nums">
          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                { id: "all", label: `All (${counts.all})` },
                { id: "rvol", label: `High RVOL >= 1.5x (${counts.rvol})` },
                { id: "orb", label: `ORB Breakouts (${counts.orb})` },
                { id: "wall", label: `OI Wall Squeezes (${counts.wall})` },
                { id: "sigma", label: `Past 1σ Move (${counts.sigma})` },
              ] as const
            ).map((pill) => {
              const active = filter === pill.id;
              return (
                <button
                  key={pill.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setFilter(pill.id)}
                  className={`pressable cursor-pointer rounded-full border px-3 py-1 text-[11px] font-semibold transition-colors duration-150 ${
                    active
                      ? "border-[#F5F5F5] bg-[#F5F5F5] text-black"
                      : "border-[#1E2430] bg-[#0E1117] text-[#CBD5E1] hover:border-[#2A3242] hover:bg-[#171B24]"
                  }`}
                >
                  {pill.label}
                </button>
              );
            })}
          </div>

          {hasActiveFilter && (
            <button
              type="button"
              onClick={() => {
                setFilter("all");
                setQuery("");
              }}
              className="pressable inline-flex cursor-pointer items-center gap-1 rounded border border-[#2A3242] bg-[#0E1117] px-2.5 py-1 text-[11px] font-semibold text-[#E5E7EB] hover:bg-[#171B24]"
            >
              <RotateCcw className="h-3 w-3" />
              <span>Reset</span>
            </button>
          )}
        </div>

        {/* Full-Width Interactive Scanner Table */}
        <div className="max-h-[680px] overflow-x-auto overflow-y-auto">
          {rows.length === 0 ? (
            <div className="flex h-64 flex-col items-center justify-center gap-2.5 text-center">
              <p className="text-[13px] font-medium text-[#E5E7EB]">
                No Nifty 50 stocks match the active intraday filters.
              </p>
              <button
                type="button"
                onClick={() => {
                  setFilter("all");
                  setQuery("");
                }}
                className="pressable cursor-pointer rounded border border-[#2A3242] bg-black px-3 py-1.5 text-[11px] font-semibold text-[#F5F5F5] hover:bg-[#171B24]"
              >
                Reset Filters
              </button>
            </div>
          ) : (
            <table className="w-full min-w-[880px] border-collapse text-left tabular-nums">
              <thead className="sticky top-0 z-10 border-b border-[#1E2430] bg-[#0B0E14] text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                <tr>
                  <th className="px-5 py-3">Stock</th>
                  <th className="px-3 py-3 text-right">LTP &amp; 1D%</th>
                  <th className="px-3 py-3 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      SESSION TURNOVER (₹ CR)
                      <InfoTooltip
                        title="Session Turnover (₹ Cr)"
                        align="right"
                        content="Cumulative cash traded value (Volume x Intraday VWAP) from 9:15 AM IST to the latest update."
                      />
                    </span>
                  </th>
                  <th className="px-3 py-3 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      RVOL
                      <InfoTooltip
                        title="Time-Adjusted RVOL"
                        align="right"
                        wide
                        content="Time-Adjusted Relative Volume. Compares today's volume so far against the 20-day average expected by this minute of the session. >= 1.50x flags unusual institutional participation."
                      />
                    </span>
                  </th>
                  <th className="px-3 py-3 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      Intraday VWAP
                      <InfoTooltip
                        title="Intraday VWAP"
                        align="right"
                        wide
                        content="Volume-Weighted Average Price from 9:15 AM IST. Above VWAP (+%) shows buyers control intraday tape; below VWAP (-%) shows sellers control tape."
                      />
                    </span>
                  </th>
                  <th className="px-3 py-3 text-center">
                    <span className="inline-flex items-center justify-center gap-1">
                      15m ORB
                      <InfoTooltip
                        title="15m Opening Range Breakout"
                        align="center"
                        wide
                        content={
                          <ul className="space-y-1.5 text-[11px] leading-relaxed">
                            <li>
                              <strong className="font-semibold text-[#22C55E]">
                                ORB High:
                              </strong>{" "}
                              Above 15m ORB High AND above VWAP (confirmed long breakout).
                            </li>
                            <li>
                              <strong className="font-semibold text-[#EF4444]">
                                ORB Low:
                              </strong>{" "}
                              Below 15m ORB Low AND below VWAP (confirmed short breakdown).
                            </li>
                            <li>
                              <strong className="font-semibold text-[#F59E0B]">
                                Above ORB · &lt;VWAP / Below ORB · &gt;VWAP:
                              </strong>{" "}
                              Outside 15m range without VWAP confirmation (unconfirmed; higher
                              fakeout risk).
                            </li>
                            <li>
                              <strong className="font-semibold text-[#CBD5E1]">
                                Inside:
                              </strong>{" "}
                              Trading inside the 9:15 to 9:30 AM opening range.
                            </li>
                          </ul>
                        }
                      />
                    </span>
                  </th>
                  <th className="px-5 py-3 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      F&amp;O Wall / 1σ Signal
                      <InfoTooltip
                        title="F&O Wall & 1-Sigma Signal"
                        align="right"
                        wide
                        content="Overlays live price onto settled EOD Call/Put OI walls and daily 1-sigma expected move. Flags stocks squeezing option writers or moving beyond normal daily volatility."
                      />
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1E2430] text-[12px]">
                {rows.map((row) => {
                  const isUp = row.chg_pct >= 0;
                  const turnPct = Math.min(
                    100,
                    (row.turnover_cr / maxTurnover) * 100
                  );
                  const orbMeta = getOrbPill(row.orb_status);
                  const isHighRvol = row.rvol !== null && row.rvol >= 1.5;
                  const isAboveVwap = row.vwap_dist_pct >= 0;

                  return (
                    <tr
                      key={row.symbol}
                      onClick={() => onSelectStock(row.symbol)}
                      className="cursor-pointer transition-colors duration-100 hover:bg-[#171B24]"
                    >
                      <td className="px-5 py-3">
                        <div className="font-bold text-[#F5F5F5]">
                          {row.symbol}
                        </div>
                        <div className="text-[10px] text-[#8A93A5]">
                          {row.sector}
                        </div>
                      </td>

                      <td className="px-3 py-3 text-right">
                        <div className="font-semibold text-[#F5F5F5]">
                          ₹{formatNum(row.ltp)}
                        </div>
                        <div
                          className={`text-[11px] font-semibold ${
                            isUp ? "text-[#22C55E]" : "text-[#EF4444]"
                          }`}
                        >
                          {isUp ? "+" : ""}
                          {row.chg_pct.toFixed(2)}%
                        </div>
                      </td>

                      <td className="px-3 py-3 text-right">
                        <div className="inline-flex flex-col items-end gap-1">
                          <span className="font-semibold text-[#F5F5F5]">
                            ₹{formatNum(row.turnover_cr)}
                          </span>
                          <div className="h-1 w-20 overflow-hidden rounded-full bg-[#1C212B]">
                            <div
                              className="h-full rounded-full bg-[#3B82F6]"
                              style={{ width: `${Math.max(4, turnPct)}%` }}
                            />
                          </div>
                        </div>
                      </td>

                      <td className="px-3 py-3 text-right">
                        {row.rvol !== null ? (
                          <span
                            className={`font-bold ${
                              row.rvol >= 2.0
                                ? "text-[#22C55E]"
                                : isHighRvol
                                  ? "text-[#F59E0B]"
                                  : "text-[#CBD5E1]"
                            }`}
                          >
                            {row.rvol.toFixed(2)}x
                          </span>
                        ) : (
                          <span className="text-[#8A93A5]">--</span>
                        )}
                      </td>

                      <td className="px-3 py-3 text-right">
                        <div className="font-medium text-[#F5F5F5]">
                          ₹{formatNum(row.vwap)}
                        </div>
                        <div
                          className={`text-[10px] font-semibold ${
                            isAboveVwap ? "text-[#22C55E]" : "text-[#EF4444]"
                          }`}
                        >
                          {isAboveVwap ? "+" : ""}
                          {row.vwap_dist_pct.toFixed(2)}%
                        </div>
                      </td>

                      <td className="px-3 py-3 text-center">
                        <span
                          className={`inline-flex whitespace-nowrap rounded border px-2 py-0.5 text-[10px] font-bold ${orbMeta.cls}`}
                        >
                          {orbMeta.label}
                        </span>
                      </td>

                      <td className="px-5 py-3 text-right">
                        <div className="inline-flex items-center justify-end gap-1.5">
                          <span
                            className={`rounded border px-2 py-0.5 text-[10px] font-semibold ${getWallBadgeClass(
                              row.wall_status
                            )}`}
                          >
                            {row.wall_status}
                          </span>
                          {row.sigma_multiple !== null && (
                            <span
                              className={`rounded border px-1.5 py-0.5 text-[10px] font-bold ${
                                row.past_1sigma
                                  ? row.sigma_multiple >= 0
                                    ? "border-[#B45309] bg-[#1B1408] text-[#F59E0B]"
                                    : "border-[#991B1B] bg-[#16080A] text-[#EF4444]"
                                  : "border-[#1E2430] bg-black text-[#8A93A5]"
                              }`}
                            >
                              {row.sigma_multiple >= 0 ? "+" : ""}
                              {row.sigma_multiple.toFixed(2)}σ
                            </span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </section>

      <IntradayGuideModal
        open={guideOpen}
        onClose={() => setGuideOpen(false)}
      />
    </div>
  );
}
