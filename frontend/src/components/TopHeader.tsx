import { Activity, RefreshCw } from "lucide-react";
import type { HealthStatus, IntradayPulseResponse } from "../lib/api";
import { InfoTooltip } from "./InfoTooltip";

export type WorkspaceMode = "eod" | "intraday";
export type EodSubTab = "smart-money" | "regime-radar" | "market-heatmap";
export type IntradaySubTab = "market-pulse" | "liquidity-scanner";
export type ApiConnectionState = "connecting" | "connected" | "error";

export interface TopHeaderProps {
  workspace: WorkspaceMode;
  onWorkspaceChange: (ws: WorkspaceMode) => void;
  eodTab: EodSubTab;
  onEodTabChange: (tab: EodSubTab) => void;
  intradayTab: IntradaySubTab;
  onIntradayTabChange: (tab: IntradaySubTab) => void;
  apiState: ApiConnectionState;
  health: HealthStatus | null;
  onRetryHealth: () => void;
  syncing: boolean;
  onSyncData: () => void;
  intradayData: IntradayPulseResponse | null;
  intradayRefreshing: boolean;
  onRefreshIntraday: () => void;
  now?: Date;
}

const FIXED_NSE_HOLIDAYS_MMDD = new Set([
  "01-26",
  "05-01",
  "08-15",
  "10-02",
  "12-25",
]);

function isTradingDayUtc(utcDate: Date): boolean {
  const dow = utcDate.getUTCDay();
  if (dow === 0 || dow === 6) return false;
  const mm = String(utcDate.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(utcDate.getUTCDate()).padStart(2, "0");
  return !FIXED_NSE_HOLIDAYS_MMDD.has(`${mm}-${dd}`);
}

function parseIsoUtc(dateStr: string): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr.trim());
  if (!m) return null;
  return new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
}

function formatUtcIso(d: Date): string {
  const y = d.getUTCFullYear();
  const m = String(d.getUTCMonth() + 1).padStart(2, "0");
  const day = String(d.getUTCDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function getExpectedLatestEodDateIst(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(now);
  const get = (type: string) =>
    parts.find((p) => p.type === type)?.value ?? "00";
  const todayIso = `${get("year")}-${get("month")}-${get("day")}`;
  const hour = Number(get("hour")) % 24;
  const minute = Number(get("minute"));
  const mins = hour * 60 + minute;

  const cursor = parseIsoUtc(todayIso) ?? new Date();
  if (isTradingDayUtc(cursor) && mins >= 19 * 60 + 30) {
    return formatUtcIso(cursor);
  }
  for (let i = 0; i < 14; i++) {
    cursor.setUTCDate(cursor.getUTCDate() - 1);
    if (isTradingDayUtc(cursor)) {
      return formatUtcIso(cursor);
    }
  }
  return todayIso;
}

export function countTradingSessionsBehind(
  marketDateStr: string,
  expectedDateStr: string
): number {
  const cur = parseIsoUtc(marketDateStr);
  const exp = parseIsoUtc(expectedDateStr);
  if (!cur || !exp) return 1;
  if (cur.getTime() >= exp.getTime()) return 0;

  let behind = 0;
  const probe = new Date(cur.getTime());
  for (let i = 0; i < 90; i++) {
    probe.setUTCDate(probe.getUTCDate() + 1);
    if (probe.getTime() > exp.getTime()) break;
    if (isTradingDayUtc(probe)) {
      behind += 1;
    }
  }
  return behind;
}

export interface EodBadgeMeta {
  label: "UPDATED" | "STALE" | "MOCK";
  isCurrent: boolean;
  sessionsBehind: number;
  expectedDate: string;
  tooltip: string;
}

export function getEodBadgeMeta(
  health: HealthStatus,
  now: Date = new Date()
): EodBadgeMeta {
  const expectedDate =
    health.expected_market_date ?? getExpectedLatestEodDateIst(now);
  if (health.data_mode !== "live") {
    return {
      label: "MOCK",
      isCurrent: false,
      sessionsBehind: 0,
      expectedDate,
      tooltip: "Connected in mock fallback mode (no live EOD sync).",
    };
  }

  const clientBehind = countTradingSessionsBehind(
    health.market_date,
    expectedDate
  );
  const sessionsBehind =
    typeof health.sessions_behind === "number"
      ? Math.max(clientBehind, health.sessions_behind)
      : clientBehind;
  const isStale =
    health.eod_status === "STALE" || sessionsBehind > 0;

  const lastAttemptTxt = health.last_sync_attempt_ist
    ? ` · Last sync attempt: ${health.last_sync_attempt_ist}`
    : "";
  const errTxt = health.last_sync_error
    ? ` · Error: ${health.last_sync_error}`
    : "";

  if (!isStale) {
    return {
      label: "UPDATED",
      isCurrent: true,
      sessionsBehind: 0,
      expectedDate,
      tooltip: `EOD data current through ${health.market_date}${lastAttemptTxt}`,
    };
  }

  const countLabel =
    sessionsBehind === 1
      ? "1 trading session behind"
      : `${Math.max(1, sessionsBehind)} trading sessions behind`;
  return {
    label: "STALE",
    isCurrent: false,
    sessionsBehind: Math.max(1, sessionsBehind),
    expectedDate,
    tooltip: `EOD data stale: ${countLabel} (expected ${expectedDate})${lastAttemptTxt}${errTxt}`,
  };
}

const EOD_TABS: { id: EodSubTab; label: string }[] = [
  { id: "smart-money", label: "Smart Money & Rotation" },
  { id: "regime-radar", label: "F&O OI & Regime Radar" },
  { id: "market-heatmap", label: "Market Heatmap" },
];

const INTRADAY_TABS: { id: IntradaySubTab; label: string }[] = [
  { id: "market-pulse", label: "Index & Market Pulse" },
  { id: "liquidity-scanner", label: "Nifty 50 Liquidity & Breakout Scanner" },
];

export function TopHeader({
  workspace,
  onWorkspaceChange,
  eodTab,
  onEodTabChange,
  intradayTab,
  onIntradayTabChange,
  apiState,
  health,
  onRetryHealth,
  syncing,
  onSyncData,
  intradayData,
  intradayRefreshing,
  onRefreshIntraday,
  now,
}: TopHeaderProps) {
  const eodBadge = health ? getEodBadgeMeta(health, now) : null;
  const effectiveMarketStatus =
    intradayData?.market_status ?? health?.market_status ?? "CLOSED";
  const effectiveSessionState =
    intradayData?.session_state ??
    health?.session_state ??
    (effectiveMarketStatus === "OPEN" ? "LIVE" : "LAST_SESSION");
  const isMarketOpen = effectiveSessionState === "LIVE";
  const isSettling = effectiveSessionState === "SETTLING";
  const intradaySessionDate =
    intradayData?.session_date ?? health?.market_date ?? "--";

  const vixVal =
    workspace === "intraday" && intradayData
      ? intradayData.india_vix_value
      : health?.india_vix?.value;
  const vixChg =
    workspace === "intraday" && intradayData
      ? intradayData.india_vix_chg_pct
      : health?.india_vix?.chg_pct;
  const vixPercentile = health?.india_vix?.percentile;

  return (
    <header className="sticky top-0 z-40">
      {/* Row 1: Primary Workspace Navbar */}
      <div className="h-14 border-b border-[#1E2430] bg-black/95 backdrop-blur-md">
        <div className="mx-auto flex h-full max-w-[1440px] items-center justify-between gap-2.5 px-4 xl:gap-4 xl:px-6">
          {/* Left: Wordmark + Terminal Badge */}
          <div className="flex shrink-0 items-center gap-2 whitespace-nowrap">
            <span className="text-[15px] font-semibold tracking-[-0.03em] text-[#F5F5F5]">
              APEXFLOW
            </span>
            <span className="inline-flex items-center rounded bg-[#1C212B] px-2 py-0.5 text-[10px] font-semibold tracking-wider text-[#E5E7EB]">
              NSE F&amp;O
            </span>
          </div>

          {/* Center: 2-Way Workspace Switcher */}
          <nav
            aria-label="Workspace mode"
            className="flex items-center gap-1 rounded-lg border border-[#1E2430] bg-[#0B0E14] p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={workspace === "eod"}
              onClick={() => onWorkspaceChange("eod")}
              className={`pressable cursor-pointer whitespace-nowrap rounded-[6px] px-3.5 py-1 text-xs transition-colors duration-150 ${
                workspace === "eod"
                  ? "bg-[#F5F5F5] font-bold text-black"
                  : "font-medium text-[#8A93A5] hover:text-[#F5F5F5]"
              }`}
            >
              EOD Analysis
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={workspace === "intraday"}
              onClick={() => onWorkspaceChange("intraday")}
              className={`pressable inline-flex cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-[6px] px-3.5 py-1 text-xs transition-colors duration-150 ${
                workspace === "intraday"
                  ? "bg-[#F5F5F5] font-bold text-black"
                  : "font-medium text-[#8A93A5] hover:text-[#F5F5F5]"
              }`}
            >
              {isMarketOpen && (
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 rounded-full bg-[#22C55E] animate-pulse"
                />
              )}
              <span>Intraday Analysis</span>
            </button>
          </nav>

          {/* Right: Persistent India VIX Barometer + Contextual Status Controls */}
          <div className="flex shrink-0 items-center justify-end gap-2">
            {vixVal !== undefined && vixChg !== undefined && (() => {
              const accentBarClass =
                vixVal > 20
                  ? "bg-[#EF4444]"
                  : vixVal < 14
                    ? "bg-[#10B981]"
                    : "bg-[#F59E0B]";
              const chgColorClass =
                vixChg < 0
                  ? "text-[#10B981]"
                  : vixChg > 0
                    ? "text-[#EF4444]"
                    : "text-[#94A3B8]";
              const hasPctl =
                vixPercentile !== null && vixPercentile !== undefined;
              const pctlDisplay = hasPctl
                ? `${vixPercentile!.toFixed(1)}%`
                : "--";

              return (
                <div className="hidden items-center gap-3 rounded-lg border border-[#2E3A4E] bg-[#131924] px-3 py-1.5 tabular-nums md:flex">
                  <div
                    aria-hidden="true"
                    className={`h-7 w-1 shrink-0 rounded-full ${accentBarClass}`}
                  />

                  <div className="flex flex-col">
                    <span className="whitespace-nowrap text-[10px] font-semibold uppercase leading-tight tracking-wider text-[#94A3B8]">
                      INDIA VIX
                    </span>
                    <div className="flex items-baseline gap-1.5 whitespace-nowrap leading-tight">
                      <span className="text-sm font-bold text-[#FFFFFF]">
                        {vixVal.toFixed(2)}
                      </span>
                      <span
                        className={`text-[11px] font-semibold ${chgColorClass}`}
                      >
                        {vixChg >= 0 ? "+" : ""}
                        {vixChg.toFixed(2)}%
                      </span>
                    </div>
                  </div>

                  <div
                    aria-hidden="true"
                    className="h-7 w-px shrink-0 bg-[#253042]"
                  />

                  <div className="flex flex-col">
                    <span className="whitespace-nowrap text-[10px] font-semibold uppercase leading-tight tracking-wider text-[#94A3B8]">
                      VIX PERCENTILE
                    </span>
                    <div className="flex items-center gap-1 leading-tight">
                      <span className="text-sm font-bold text-[#FFFFFF]">
                        {pctlDisplay}
                      </span>
                      <InfoTooltip
                        ariaLabel="India VIX and 1-Year VIX Percentile"
                        align="right"
                        wide
                        content={
                          <div>
                            <div>
                              <p className="mb-1 text-[11px] font-semibold tracking-tight text-[#F5F5F5]">
                                India VIX
                              </p>
                              <p className="mb-1.5 text-[#E5E7EB]">
                                Measures expected 30-day volatility in Nifty 50
                                priced by index options.
                              </p>
                              <ul className="space-y-1">
                                <li>
                                  <strong className="text-[#10B981]">
                                    Calm (&lt; 14):
                                  </strong>{" "}
                                  Low expected swings; markets tend to move
                                  smoothly.
                                </li>
                                <li>
                                  <strong className="text-[#F59E0B]">
                                    Normal (&gt;= 14 and &lt;= 20):
                                  </strong>{" "}
                                  Standard two-way volatility environment.
                                </li>
                                <li>
                                  <strong className="text-[#EF4444]">
                                    Elevated (&gt; 20):
                                  </strong>{" "}
                                  High fear or sharp directional swings
                                  expected.
                                </li>
                              </ul>
                            </div>

                            <div className="mt-2.5 border-t border-[#1E2430] pt-2.5">
                              <p className="mb-1 text-[11px] font-semibold tracking-tight text-[#F5F5F5]">
                                VIX Percentile (1Y)
                              </p>
                              <p className="mb-1.5 text-[#E5E7EB]">
                                Shows the percentage of trading days over the
                                past year (252 sessions) when India VIX closed
                                lower than today.
                              </p>
                              <ul className="space-y-1">
                                <li>
                                  <strong className="text-[#10B981]">
                                    Low (&lt;= 20%):
                                  </strong>{" "}
                                  Market volatility is historically calm.
                                </li>
                                <li>
                                  <strong className="text-[#EF4444]">
                                    High (&gt;= 80%):
                                  </strong>{" "}
                                  Market fear or uncertainty is historically
                                  elevated.
                                </li>
                              </ul>
                            </div>
                          </div>
                        }
                      />
                    </div>
                  </div>
                </div>
              );
            })()}

            {workspace === "eod" ? (
              <>
                <button
                  type="button"
                  disabled={syncing || apiState === "error"}
                  onClick={onSyncData}
                  title="Fetch latest NSE & BSE EOD Bhavcopy data"
                  className="pressable inline-flex cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-full border border-[#1E2430] bg-[#0E1117] px-2.5 py-1 text-[11px] font-medium text-[#E5E7EB] hover:border-[#2A3242] hover:bg-[#171B24] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <RefreshCw
                    className={`h-3 w-3 ${syncing ? "animate-spin text-[#F59E0B]" : ""}`}
                  />
                  <span className="hidden sm:inline">
                    {syncing ? "Syncing..." : "Sync Data"}
                  </span>
                </button>

                <button
                  type="button"
                  onClick={onRetryHealth}
                  title={
                    apiState === "connected" && eodBadge
                      ? eodBadge.tooltip
                      : "Click to re-check API health"
                  }
                  className="pressable inline-flex cursor-pointer items-center gap-2 whitespace-nowrap rounded-full border border-[#1E2430] bg-[#0E1117] px-3 py-1 text-[11px] hover:border-[#2A3242] hover:bg-[#171B24]"
                >
                  {apiState === "connecting" && (
                    <>
                      <span className="relative flex h-2 w-2">
                        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#F59E0B] opacity-75" />
                        <span className="relative inline-flex h-2 w-2 rounded-full bg-[#F59E0B]" />
                      </span>
                      <span className="font-semibold text-[#F5F5F5]">
                        Waking API
                      </span>
                    </>
                  )}

                  {apiState === "connected" && health && eodBadge && (
                    <>
                      <span
                        className={`h-2 w-2 rounded-full ${
                          eodBadge.isCurrent ? "bg-[#16A34A]" : "bg-[#D97706]"
                        }`}
                      />
                      <span className="tabular-nums font-semibold text-[#F5F5F5]">
                        {health.market_date}
                      </span>
                      <span
                        className={`hidden rounded px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide sm:inline ${
                          eodBadge.isCurrent
                            ? "bg-[#16A34A] text-white"
                            : "bg-[#D97706] text-black"
                        }`}
                      >
                        {eodBadge.label}
                      </span>
                    </>
                  )}

                  {apiState === "error" && (
                    <>
                      <Activity className="h-3 w-3 text-[#DC2626]" />
                      <span className="font-semibold text-[#DC2626]">
                        API Offline
                      </span>
                    </>
                  )}
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  disabled={intradayRefreshing || apiState === "error"}
                  onClick={onRefreshIntraday}
                  title="Force refresh intraday pulse (30s cooldown)"
                  className="pressable inline-flex cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-full border border-[#1E2430] bg-[#0E1117] px-2.5 py-1 text-[11px] font-medium text-[#E5E7EB] hover:border-[#2A3242] hover:bg-[#171B24] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <RefreshCw
                    className={`h-3 w-3 ${
                      intradayRefreshing ? "animate-spin text-[#22C55E]" : ""
                    }`}
                  />
                  <span className="hidden sm:inline">
                    {intradayRefreshing ? "Refreshing..." : "Refresh"}
                  </span>
                </button>

                {isMarketOpen ? (
                  <div className="inline-flex items-center gap-2 whitespace-nowrap rounded-full border border-[#166534] bg-[#07150E] px-3 py-1 text-[11px] font-semibold tabular-nums text-[#22C55E]">
                    <span className="h-2 w-2 rounded-full bg-[#22C55E] animate-pulse" />
                    <span>MARKET OPEN · 3M AUTO</span>
                  </div>
                ) : isSettling ? (
                  <div className="inline-flex items-center gap-2 whitespace-nowrap rounded-full border border-[#B45309] bg-[#1B1408] px-3 py-1 text-[11px] font-semibold tabular-nums text-[#F59E0B]">
                    <span className="h-2 w-2 rounded-full bg-[#F59E0B]" />
                    <span>SETTLING · {intradaySessionDate}</span>
                  </div>
                ) : (
                  <div className="inline-flex items-center gap-2 whitespace-nowrap rounded-full border border-[#2E3A4E] bg-[#0E1117] px-3 py-1 text-[11px] font-semibold tabular-nums text-[#CBD5E1]">
                    <span className="h-2 w-2 rounded-full bg-[#F59E0B]" />
                    <span>LAST SESSION · {intradaySessionDate}</span>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </div>

      {/* Row 2: Slim Contextual Sub-Navigation Bar */}
      <div className="border-b border-[#1E2430] bg-[#07090F]">
        <nav
          aria-label="Workspace sub-navigation"
          className="mx-auto flex max-w-[1440px] items-center gap-6 overflow-x-auto px-4 xl:px-6"
        >
          {workspace === "eod"
            ? EOD_TABS.map((tab) => {
                const active = eodTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => onEodTabChange(tab.id)}
                    className={`cursor-pointer whitespace-nowrap border-b-2 py-2.5 text-xs font-semibold transition-colors duration-150 ${
                      active
                        ? "border-[#FFFFFF] text-[#FFFFFF]"
                        : "border-transparent text-[#8A93A5] hover:text-[#E5E7EB]"
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })
            : INTRADAY_TABS.map((tab) => {
                const active = intradayTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => onIntradayTabChange(tab.id)}
                    className={`cursor-pointer whitespace-nowrap border-b-2 py-2.5 text-xs font-semibold transition-colors duration-150 ${
                      active
                        ? "border-[#FFFFFF] text-[#FFFFFF]"
                        : "border-transparent text-[#8A93A5] hover:text-[#E5E7EB]"
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
        </nav>
      </div>
    </header>
  );
}
