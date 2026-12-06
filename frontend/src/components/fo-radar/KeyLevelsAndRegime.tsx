import { AlertTriangle, Gauge } from "lucide-react";
import type {
  OIBuildupLabel,
  OIRadarResponse,
  RegimeLabel,
} from "../../lib/api";
import {
  formatCompactOI,
  formatSignedOI,
  getPcrMeta,
} from "../../lib/oiUtils";
import { InfoTooltip } from "../InfoTooltip";

interface KeyLevelsAndRegimeProps {
  data: OIRadarResponse | null;
  loading: boolean;
}

function getRegimePillStyle(label: RegimeLabel, active: boolean): string {
  if (!active) {
    return "border-[#1E2430] bg-black text-[#8A93A5]/60";
  }
  switch (label) {
    case "TRENDING":
      return "border-[#16A34A] bg-[#16A34A] text-white";
    case "CHOPPY":
    case "PINNING":
      return "border-[#D97706] bg-[#D97706] text-black";
  }
}

function getBuildupBadgeStyle(buildup: OIBuildupLabel): string {
  switch (buildup) {
    case "Long Buildup":
    case "Short Covering":
      return "bg-[#16A34A] text-white";
    case "Short Buildup":
      return "bg-[#DC2626] text-white";
    case "Long Unwinding":
      return "bg-[#EF4444] text-white";
  }
}

function formatSignedPct(val: number): string {
  const clean = Math.abs(val) < 0.005 ? 0 : val;
  if (clean === 0) return "0.00%";
  return `${clean > 0 ? "+" : ""}${clean.toFixed(2)}%`;
}

export function KeyLevelsAndRegime({
  data,
  loading,
}: KeyLevelsAndRegimeProps) {
  if (loading || !data) {
    return (
      <div className="flex flex-col gap-4 lg:col-span-4">
        <div className="h-[340px] animate-pulse rounded-lg border border-[#1E2430] bg-[#0E1117] p-5" />
        <div className="flex-1 animate-pulse rounded-lg border border-[#1E2430] bg-[#0E1117] p-5" />
      </div>
    );
  }

  const cleanSpotChg = Math.abs(data.spot_chg_pct) < 0.005 ? 0 : data.spot_chg_pct;
  const isSpotUp = cleanSpotChg >= 0;
  const { key_levels, regime, spot_price } = data;
  const callStrike = key_levels.call_wall.strike;
  const putStrike = key_levels.put_wall.strike;
  const maxPainStrike = key_levels.max_pain;
  const pcrMeta = getPcrMeta(key_levels.pcr_oi, key_levels.pcr_meaning);

  const upsidePts =
    key_levels.upside_pts ?? Number((callStrike - spot_price).toFixed(2));
  const downsidePts =
    key_levels.downside_pts ?? Number((spot_price - putStrike).toFixed(2));
  const insideWalls = upsidePts > 0 && downsidePts > 0;
  const longRr =
    key_levels.long_rr !== undefined
      ? key_levels.long_rr
      : insideWalls
        ? Number((upsidePts / downsidePts).toFixed(2))
        : null;
  const shortRr =
    key_levels.short_rr !== undefined
      ? key_levels.short_rr
      : insideWalls
        ? Number((downsidePts / upsidePts).toFixed(2))
        : null;
  const longFavorable = longRr !== null && longRr >= 1.5;
  const shortFavorable = shortRr !== null && shortRr >= 1.5;

  const nearCallWall =
    Math.abs(key_levels.call_wall.dist_pct) <= 0.35 ||
    spot_price >= callStrike;
  const nearPutWall =
    Math.abs(key_levels.put_wall.dist_pct) <= 0.35 || spot_price <= putStrike;
  const writerTrapLabel = nearCallWall
    ? "Call Writer Trap"
    : nearPutWall
      ? "Put Writer Trap"
      : null;

  const span = Math.max(callStrike - putStrike, 1);
  const clampPct = (val: number) => Math.max(18, Math.min(82, val));
  const spotTopPct = clampPct(((callStrike - spot_price) / span) * 100);
  const maxPainTopPct = clampPct(((callStrike - maxPainStrike) / span) * 100);

  return (
    <div className="flex flex-col gap-4 lg:col-span-4">
      {/* Visual Price-Zone & Risk-Reward Ladder */}
      <section
        aria-label="Price-Zone and Risk-Reward Ladder"
        className="rounded-lg border border-[#1E2430] bg-[#0E1117]"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1E2430] px-5 py-3.5">
          <div className="flex min-w-0 items-center gap-1.5">
            <h2 className="whitespace-nowrap text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
              Price-Zone Ladder
            </h2>
            <span className="truncate rounded border border-[#2A3242] bg-[#171B24] px-2 py-0.5 text-[10px] font-bold tracking-wide text-[#F5F5F5]">
              {data.symbol}
            </span>
            <InfoTooltip
              title="Price-Zone Ladder"
              align="left"
              content="Shows where Spot sits between the big Call Wall (ceiling) and Put Wall (floor), plus the Risk-to-Reward ratio to each level."
            />
          </div>

          {writerTrapLabel && (
            <div className="inline-flex items-center gap-1">
              <span className="inline-flex items-center gap-1 rounded bg-[#D97706] px-2 py-0.5 text-[10px] font-bold text-black">
                <AlertTriangle className="h-3 w-3" />
                {writerTrapLabel}
              </span>
              <InfoTooltip
                title="Writer Traps"
                align="right"
                wide
                content={
                  <ul className="space-y-1.5">
                    <li>
                      <strong className="text-[#EF4444]">
                        Put Writer Trap:
                      </strong>{" "}
                      Spot is pressing against or breaking below the biggest Put Wall. Trapped Put sellers rushing to exit can accelerate a downward move.
                    </li>
                    <li>
                      <strong className="text-[#10B981]">
                        Call Writer Trap:
                      </strong>{" "}
                      Spot is pressing against or breaking above the biggest Call Wall. Trapped Call sellers rushing to cover can fuel a fast upside squeeze.
                    </li>
                  </ul>
                }
              />
            </div>
          )}
        </div>

        <div className="p-4">
          {/* Dedicated Long & Short Risk-Reward Bar */}
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#2E3A4E] bg-[#131924] px-3 py-2">
            <div className="flex items-center gap-2">
              <span
                aria-hidden="true"
                className={`h-5 w-1 shrink-0 rounded-full ${
                  longFavorable
                    ? "bg-[#22C55E]"
                    : shortFavorable
                      ? "bg-[#EF4444]"
                      : "bg-[#64748B]"
                }`}
              />
              <div className="flex items-center gap-1.5">
                <span className="text-xs font-bold tracking-wide text-[#F8FAFC]">
                  OI Wall R:R
                </span>
                <InfoTooltip
                  title="OI Wall Risk : Reward (Long & Short)"
                  align="left"
                  wide
                  iconClassName="text-[#94A3B8] hover:text-white"
                  content={
                    <div>
                      <p className="leading-relaxed text-[#E5E7EB]">
                        Measures how much room Spot has left before hitting major
                        Call Wall resistance versus Put Wall support.
                      </p>
                      <ul className="mt-2 space-y-1.5 border-t border-[#1E2430] pt-2">
                        <li>
                          <strong className="text-[#22C55E]">
                            Long R:R
                          </strong>{" "}
                          <span className="text-[#CBD5E1]">
                            (1 : (Call Wall - Spot) / (Spot - Put Wall)):
                          </span>{" "}
                          Reward is upside to the Call Wall; risk is downside to
                          the Put Wall. Above 1 : 1.50 means Spot sits closer to
                          support with more upside room.
                        </li>
                        <li>
                          <strong className="text-[#EF4444]">
                            Short R:R
                          </strong>{" "}
                          <span className="text-[#CBD5E1]">
                            (1 : (Spot - Put Wall) / (Call Wall - Spot)):
                          </span>{" "}
                          Reward is downside to the Put Wall; risk is upside to
                          the Call Wall. Above 1 : 1.50 means Spot sits closer to
                          resistance with more downside room.
                        </li>
                      </ul>
                      <div className="mt-3 rounded-lg border border-[#253042] bg-[#080B10] p-2.5">
                        <div className="mb-2 flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[#94A3B8]">
                          <span className="h-1.5 w-1.5 rounded-full bg-[#38BDF8]" />
                          <span>CURRENT SNAPSHOT · {data.symbol}</span>
                        </div>
                        {insideWalls ? (
                          <div className="grid grid-cols-2 gap-2">
                            <div>
                              <div className="text-[11px] text-[#94A3B8]">
                                Upside to Call Wall
                              </div>
                              <div className="mt-0.5 text-xs font-bold tabular-nums text-[#22C55E]">
                                +{upsidePts.toFixed(2)} pts
                              </div>
                            </div>
                            <div>
                              <div className="text-[11px] text-[#94A3B8]">
                                Downside to Put Wall
                              </div>
                              <div className="mt-0.5 text-xs font-bold tabular-nums text-[#EF4444]">
                                -{downsidePts.toFixed(2)} pts
                              </div>
                            </div>
                          </div>
                        ) : (
                          <p className="text-[11px] leading-relaxed text-[#94A3B8]">
                            {callStrike === putStrike
                              ? "Call Wall and Put Wall share the same pinned strike, so R:R is N/A."
                              : "Spot is currently outside the active Call/Put Wall range, so R:R is marked N/A."}
                          </p>
                        )}
                      </div>
                    </div>
                  }
                />
              </div>
            </div>

            <div className="flex items-center gap-2 text-xs font-semibold tabular-nums">
              <div
                className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 ${
                  longFavorable
                    ? "border-[#166534] bg-[#07150E]"
                    : "border-[#1E2430] bg-[#0E1117]"
                }`}
              >
                <span className="text-[#22C55E]">Long</span>
                <span className="font-bold text-[#FFFFFF]">
                  {longRr !== null ? `1 : ${longRr.toFixed(2)}` : "N/A"}
                </span>
              </div>

              <div
                className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 ${
                  shortFavorable
                    ? "border-[#991B1B] bg-[#16080A]"
                    : "border-[#1E2430] bg-[#0E1117]"
                }`}
              >
                <span className="text-[#EF4444]">Short</span>
                <span className="font-bold text-[#FFFFFF]">
                  {shortRr !== null ? `1 : ${shortRr.toFixed(2)}` : "N/A"}
                </span>
              </div>
            </div>
          </div>

          <div className="relative flex flex-col justify-between overflow-hidden rounded-md border border-[#1E2430] bg-black">
            {/* Top: Solid Supply Zone */}
            <div className="relative z-10 flex items-center justify-between border-b border-[#1E2430] border-l-[3px] border-l-[#EF4444] bg-[#1A0D10] px-3.5 py-2.5">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-[#EF4444]">
                  Supply Zone · Call Wall
                </span>
                <div className="mt-0.5 text-[15px] font-bold tabular-nums text-[#F5F5F5]">
                  {callStrike.toLocaleString("en-IN")}
                </div>
              </div>
              <div className="text-right tabular-nums">
                <div className="text-[11px] font-semibold text-[#F5F5F5]">
                  {formatCompactOI(key_levels.call_wall.oi)}{" "}
                  <span
                    className={
                      key_levels.call_wall.oi_chg >= 0
                        ? "text-[#EF4444]"
                        : "text-[#10B981]"
                    }
                  >
                    ({formatSignedOI(key_levels.call_wall.oi_chg)})
                  </span>
                </div>
                <div className="text-[10px] text-[#8A93A5]">
                  {formatSignedPct(key_levels.call_wall.dist_pct)} vs Spot
                </div>
              </div>
            </div>

            {/* Middle Visual Price Track: Spot strictly LEFT, Max Pain strictly RIGHT */}
            <div className="relative h-36">
              <div
                aria-hidden="true"
                className="absolute bottom-0 left-1/2 top-0 w-px -translate-x-1/2 bg-[#1E2430]"
              />

              <div
                className="pointer-events-none absolute inset-x-3 z-10 flex -translate-y-1/2 items-center"
                style={{ top: `${maxPainTopPct}%` }}
              >
                <div className="h-px flex-1 border-t border-dashed border-[#D97706]/70" />
                <span className="ml-2 inline-flex shrink-0 items-center rounded bg-[#D97706] px-2 py-0.5 text-[10px] font-bold tabular-nums text-black shadow-sm">
                  MP {maxPainStrike.toLocaleString("en-IN")}
                </span>
              </div>

              <div
                className="absolute left-3 z-20 flex -translate-y-1/2 items-center"
                style={{ top: `${spotTopPct}%` }}
              >
                <div className="inline-flex items-center gap-1.5 rounded bg-[#F5F5F5] px-2.5 py-1 text-[11px] font-bold tabular-nums text-black shadow-[0_4px_12px_rgba(0,0,0,0.8)]">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      isSpotUp ? "bg-[#16A34A]" : "bg-[#DC2626]"
                    }`}
                  />
                  <span>
                    Spot{" "}
                    {spot_price.toLocaleString("en-IN", {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2,
                    })}
                  </span>
                  <span
                    className={
                      isSpotUp ? "text-[#16A34A]" : "text-[#DC2626]"
                    }
                  >
                    {formatSignedPct(data.spot_chg_pct)}
                  </span>
                </div>
              </div>
            </div>

            {/* Bottom: Solid Demand Zone */}
            <div className="relative z-10 flex items-center justify-between border-t border-[#1E2430] border-l-[3px] border-l-[#10B981] bg-[#0B1A13] px-3.5 py-2.5">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-[#10B981]">
                  Demand Zone · Put Wall
                </span>
                <div className="mt-0.5 text-[15px] font-bold tabular-nums text-[#F5F5F5]">
                  {putStrike.toLocaleString("en-IN")}
                </div>
              </div>
              <div className="text-right tabular-nums">
                <div className="text-[11px] font-semibold text-[#F5F5F5]">
                  {formatCompactOI(key_levels.put_wall.oi)}{" "}
                  <span
                    className={
                      key_levels.put_wall.oi_chg >= 0
                        ? "text-[#10B981]"
                        : "text-[#EF4444]"
                    }
                  >
                    ({formatSignedOI(key_levels.put_wall.oi_chg)})
                  </span>
                </div>
                <div className="text-[10px] text-[#8A93A5]">
                  {formatSignedPct(key_levels.put_wall.dist_pct)} vs Spot
                </div>
              </div>
            </div>
          </div>

          {/* Full-Expiry Total Call OI & Total Put OI Row */}
          <div className="mt-3 grid grid-cols-2 gap-2 border-t border-[#1E2430] pt-3">
            <div className="flex flex-col gap-0.5">
              <div className="flex items-center gap-1 text-[10px] font-medium text-[#8A93A5]">
                <span>Total Call OI</span>
                <InfoTooltip
                  title="Total Call OI"
                  align="left"
                  content="Sum of all open Call option contracts across every strike in the selected expiry."
                />
              </div>
              <span className="text-[13px] font-bold tabular-nums text-[#EF4444]">
                {formatCompactOI(key_levels.total_call_oi)}
              </span>
            </div>
            <div className="flex flex-col items-end gap-0.5 text-right">
              <div className="flex items-center justify-end gap-1 text-[10px] font-medium text-[#8A93A5]">
                <span>Total Put OI</span>
                <InfoTooltip
                  title="Total Put OI"
                  align="right"
                  content="Sum of all open Put option contracts across every strike in the selected expiry."
                />
              </div>
              <span className="text-[13px] font-bold tabular-nums text-[#10B981]">
                {formatCompactOI(key_levels.total_put_oi)}
              </span>
            </div>
          </div>

          {/* Compact Total PCR Footer with Plain-English Meaning */}
          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-[#1E2430]/70 pt-2.5 text-[12px]">
            <div className="flex items-center gap-1.5 text-[#8A93A5]">
              <span>Total PCR</span>
              <InfoTooltip
                title="Total PCR & 1D Chg PCR"
                align="left"
                wide
                content={
                  <ul className="space-y-1.5">
                    <li>
                      <strong className="text-[#F5F5F5]">
                        Total PCR:
                      </strong>{" "}
                      Total Put OI divided by Total Call OI across all strikes in the selected expiry. Above 1.20 shows strong Put support; below 0.85 shows Call-heavy resistance.
                    </li>
                    <li>
                      <strong className="text-[#F5F5F5]">
                        1D Chg PCR:
                      </strong>{" "}
                      Ratio of today&apos;s fresh Put OI change to Call OI change across all strikes in this expiry, showing which side writers added more today.
                    </li>
                  </ul>
                }
              />
            </div>
            <div className="flex flex-wrap items-center justify-end gap-1.5 tabular-nums">
              <span className={`font-semibold ${pcrMeta.textClass}`}>
                {key_levels.pcr_oi.toFixed(2)}
              </span>
              <span
                className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${pcrMeta.badgeClass}`}
              >
                {pcrMeta.label}
              </span>
              <span className="text-[10px] text-[#8A93A5]">
                1D Chg PCR: {key_levels.pcr_chg_oi.toFixed(2)}
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* Regime Score Card */}
      <section
        aria-label="Regime Score"
        className="flex flex-1 flex-col rounded-lg border border-[#1E2430] bg-[#0E1117]"
      >
        <div className="flex items-center justify-between border-b border-[#1E2430] px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Gauge className="h-4 w-4 text-[#F59E0B]" />
            <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
              Regime Score
            </h2>
            <InfoTooltip
              title="Regime Score (0-100)"
              align="left"
              wide
              content={
                <div className="space-y-2">
                  <p className="leading-relaxed text-[#E5E7EB]">
                    Scores trend strength from 0 to 100 using price momentum, Futures OI buildup, Options OI alignment, and distance from Max Pain.
                  </p>
                  <ul className="space-y-1 border-t border-[#1E2430] pt-2">
                    <li>
                      <strong className="text-[#10B981]">
                        Trending (&gt;= 70):
                      </strong>{" "}
                      Strong directional move backed by momentum, Futures buildup, and Options OI alignment.
                    </li>
                    <li>
                      <strong className="text-[#F59E0B]">
                        Choppy (&gt;= 35 and &lt; 70):
                      </strong>{" "}
                      Mixed or conflicting signals inside the wall range; higher risk of whipsaws.
                    </li>
                    <li>
                      <strong className="text-[#E5E7EB]">
                        Pinning (&lt; 35):
                      </strong>{" "}
                      Tightly compressed near Max Pain with heavy option-seller control on both sides.
                    </li>
                  </ul>
                </div>
              }
            />
          </div>
        </div>

        <div className="flex flex-1 flex-col justify-between p-5">
          <div className="flex items-baseline justify-between">
            <div className="tabular-nums">
              <span className="text-3xl font-semibold tracking-tight text-[#F5F5F5]">
                {regime.score}
              </span>
              <span className="ml-1 text-sm text-[#8A93A5]">/ 100</span>
            </div>
            <span className="text-[11px] font-medium text-[#8A93A5]">
              Market Regime
            </span>
          </div>

          <div className="mt-4 grid grid-cols-3 gap-2">
            {(["TRENDING", "CHOPPY", "PINNING"] as const).map((pill) => (
              <div
                key={pill}
                className={`rounded border py-1.5 text-center text-[10px] font-bold tracking-wide transition-colors duration-150 ${getRegimePillStyle(
                  pill,
                  regime.label === pill
                )}`}
              >
                {pill}
              </div>
            ))}
          </div>

          {/* Explicit Futures Buildup Row */}
          <div className="mt-3.5 flex items-center justify-between rounded-md border border-[#1E2430] bg-black px-3 py-2">
            <div className="flex items-center gap-1.5 text-[11px] text-[#8A93A5]">
              <span>Futures Buildup</span>
              <InfoTooltip
                title="Futures Buildup Guide"
                align="left"
                wide
                content={
                  <ul className="space-y-1.5">
                    <li>
                      <strong className="text-[#10B981]">
                        Long Buildup:
                      </strong>{" "}
                      Price rising + Futures OI rising. Fresh buying pushing the trend up.
                    </li>
                    <li>
                      <strong className="text-[#10B981]">
                        Short Covering:
                      </strong>{" "}
                      Price rising + Futures OI falling. Short sellers exiting positions, adding upward pressure.
                    </li>
                    <li>
                      <strong className="text-[#EF4444]">
                        Short Buildup:
                      </strong>{" "}
                      Price falling + Futures OI rising. Fresh short selling pushing the trend down.
                    </li>
                    <li>
                      <strong className="text-[#EF4444]">
                        Long Unwinding:
                      </strong>{" "}
                      Price falling + Futures OI falling. Buyers exiting positions, weakening support.
                    </li>
                  </ul>
                }
              />
            </div>
            <span
              className={`rounded px-2 py-0.5 text-[10px] font-bold ${getBuildupBadgeStyle(
                regime.oi_buildup
              )}`}
            >
              {regime.oi_buildup}
            </span>
          </div>

          <div className="mt-4 space-y-2 border-t border-[#1E2430] pt-3">
            {regime.factors.map((factor) => (
              <div
                key={factor.label}
                className="flex items-center justify-between text-[11px]"
              >
                <span className="text-[#8A93A5]">{factor.label}</span>
                <span
                  className={`font-semibold tabular-nums ${
                    factor.bias === "bullish"
                      ? "text-[#10B981]"
                      : factor.bias === "bearish"
                        ? "text-[#EF4444]"
                        : "text-[#F59E0B]"
                  }`}
                >
                  {factor.value}
                </span>
              </div>
            ))}

            {/* ATM IV vs 20D HV Row */}
            <div className="flex items-center justify-between pt-0.5 text-[11px]">
              <div className="flex items-center gap-1 text-[#8A93A5]">
                <span>ATM IV vs 20D HV</span>
                <InfoTooltip
                  title="ATM IV vs. 20D HV"
                  align="left"
                  wide
                  content={
                    <div className="space-y-2">
                      <p className="leading-relaxed text-[#E5E7EB]">
                        Compares expected movement against actual recent
                        movement:
                      </p>
                      <ul className="space-y-1 border-t border-[#1E2430] pt-2">
                        <li>
                          <strong className="text-[#F5F5F5]">ATM IV:</strong>{" "}
                          How much the options market expects this ticker to
                          move.
                        </li>
                        <li>
                          <strong className="text-[#F5F5F5]">20D HV:</strong>{" "}
                          How much this ticker actually moved over the last 20
                          trading days.
                        </li>
                        <li>
                          <strong className="text-[#EF4444]">
                            IV &gt; HV (Expensive):
                          </strong>{" "}
                          Options are pricing in bigger swings than recent
                          moves. Favors{" "}
                          <strong className="font-semibold text-[#F5F5F5]">
                            option sellers
                          </strong>{" "}
                          if movement stays normal.
                        </li>
                        <li>
                          <strong className="text-[#10B981]">
                            IV &lt; HV (Cheap):
                          </strong>{" "}
                          Options are pricing in smaller swings than recent
                          moves. Favors{" "}
                          <strong className="font-semibold text-[#F5F5F5]">
                            option buyers
                          </strong>{" "}
                          if big moves continue.
                        </li>
                      </ul>
                    </div>
                  }
                />
              </div>
              {data.atm_iv !== null && data.atm_iv !== undefined ? (
                <div className="flex items-center gap-1.5 tabular-nums">
                  <span className="font-semibold text-[#F5F5F5]">
                    {data.atm_iv.toFixed(2)}%
                    {data.hv_20 !== null && data.hv_20 !== undefined && (
                      <span className="font-normal text-[#8A93A5]">
                        {" "}
                        vs {data.hv_20.toFixed(2)}%
                      </span>
                    )}
                  </span>
                </div>
              ) : (
                <span className="font-medium text-[#8A93A5]">--</span>
              )}
            </div>

            {/* 1-Year IV Percentile (IVP) Row */}
            <div className="flex items-center justify-between text-[11px]">
              <div className="flex items-center gap-1 text-[#8A93A5]">
                <span>IV Percentile (1Y)</span>
                <InfoTooltip
                  title="IV Percentile (1Y)"
                  align="left"
                  wide
                  content={
                    <div className="space-y-2">
                      <p className="leading-relaxed text-[#E5E7EB]">
                        Shows the percentage of trading days over the past year
                        (252 sessions) when this ticker&apos;s front-month ATM
                        IV was lower than today.
                      </p>
                      <ul className="space-y-1 border-t border-[#1E2430] pt-2">
                        <li>
                          <strong className="text-[#10B981]">
                            Low (&lt;= 20%):
                          </strong>{" "}
                          Premiums are historically cheap. Advantage:{" "}
                          <strong className="font-semibold text-[#F5F5F5]">
                            Option Buyers
                          </strong>
                          .
                        </li>
                        <li>
                          <strong className="text-[#F59E0B]">
                            Moderate (&gt; 20% and &lt; 80%):
                          </strong>{" "}
                          Premiums are in their normal historical range.
                        </li>
                        <li>
                          <strong className="text-[#EF4444]">
                            High (&gt;= 80%):
                          </strong>{" "}
                          Premiums are historically expensive. Advantage:{" "}
                          <strong className="font-semibold text-[#F5F5F5]">
                            Option Sellers
                          </strong>
                          .
                        </li>
                        <li>
                          <strong className="text-[#F5F5F5]">
                            Expiry Note:
                          </strong>{" "}
                          Reflects the current monthly expiry with DTE &gt;= 5,
                          rolling to next month only in the final 4 days to
                          avoid expiry-week distortions. Switching the expiry
                          dropdown updates ATM IV, while IVP remains anchored to
                          the current monthly benchmark.
                        </li>
                      </ul>
                    </div>
                  }
                />
              </div>
              {data.iv_percentile !== null &&
              data.iv_percentile !== undefined ? (
                <div className="flex items-center gap-1.5 tabular-nums">
                  <span className="font-semibold text-[#F5F5F5]">
                    {data.iv_percentile.toFixed(1)}%
                  </span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[9px] font-bold ${
                      data.iv_percentile <= 20
                        ? "border border-[#10B981]/40 bg-[#0B1A13] text-[#10B981]"
                        : data.iv_percentile >= 80
                          ? "border border-[#EF4444]/40 bg-[#1A0D10] text-[#EF4444]"
                          : "border border-[#D97706]/40 bg-[#1B1408] text-[#F59E0B]"
                    }`}
                  >
                    {data.iv_percentile <= 20
                      ? "Low / Cheap"
                      : data.iv_percentile >= 80
                        ? "High / Expensive"
                        : "Moderate"}
                  </span>
                </div>
              ) : (
                <div className="flex items-center gap-1.5 tabular-nums">
                  <span className="font-medium text-[#8A93A5]">
                    Pending backfill
                  </span>
                  {data.iv_status && (
                    <span
                      className={`rounded px-1.5 py-0.5 text-[9px] font-semibold ${
                        data.iv_status.includes("Cheap")
                          ? "border border-[#10B981]/40 bg-[#0B1A13] text-[#10B981]"
                          : data.iv_status.includes("Expensive")
                            ? "border border-[#EF4444]/40 bg-[#1A0D10] text-[#EF4444]"
                            : "border border-[#D97706]/40 bg-[#1B1408] text-[#F59E0B]"
                      }`}
                    >
                      {data.iv_status} vs HV
                    </span>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
