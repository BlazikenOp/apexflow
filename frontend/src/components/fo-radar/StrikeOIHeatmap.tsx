import { useMemo } from "react";
import { Grid3X3 } from "lucide-react";
import type {
  OptionActivityLabel,
  OIRadarResponse,
  StrikeOIItem,
} from "../../lib/api";
import { formatCompactOI, formatSignedOI } from "../../lib/oiUtils";
import { InfoTooltip } from "../InfoTooltip";

interface StrikeOIHeatmapProps {
  data: OIRadarResponse | null;
  strikes?: StrikeOIItem[];
  loading: boolean;
}

function getOptionActivityBadgeClass(activity: OptionActivityLabel): string {
  switch (activity) {
    case "Put Writing":
      return "bg-[#16A34A] text-white";
    case "Call Unwinding":
      return "bg-[#059669] text-white";
    case "Call Writing":
      return "bg-[#DC2626] text-white";
    case "Put Unwinding":
      return "bg-[#EF4444] text-white";
    case "Balanced":
      return "bg-[#1C212B] text-[#8A93A5]";
  }
}

function computeHeatAlpha(value: number, maxVal: number): {
  ratio: number;
  alpha: string;
} {
  const ratio = Math.min(Math.max(Math.abs(value) / Math.max(maxVal, 1), 0), 1);
  const alpha = (0.06 + Math.pow(ratio, 0.7) * 0.66).toFixed(3);
  return { ratio, alpha };
}

export function StrikeOIHeatmap({
  data,
  strikes,
  loading,
}: StrikeOIHeatmapProps) {
  const visibleStrikes = useMemo(
    () => strikes ?? data?.strikes ?? [],
    [strikes, data]
  );

  const maxMetrics = useMemo(() => {
    let maxPut = 1;
    let maxCall = 1;
    let maxPutChg = 1;
    let maxCallChg = 1;
    for (const s of visibleStrikes) {
      maxPut = Math.max(maxPut, s.put_oi);
      maxCall = Math.max(maxCall, s.call_oi);
      maxPutChg = Math.max(maxPutChg, Math.abs(s.put_oi_chg));
      maxCallChg = Math.max(maxCallChg, Math.abs(s.call_oi_chg));
    }
    return { maxPut, maxCall, maxPutChg, maxCallChg };
  }, [visibleStrikes]);

  return (
    <section
      aria-label="Strike-by-Strike OI Heatmap"
      className="rounded-lg border border-[#1E2430] bg-[#0E1117]"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1E2430] px-5 py-3.5">
        <div className="flex items-center gap-2">
          <Grid3X3 className="h-4 w-4 text-[#10B981]" />
          <h2 className="text-[14px] font-semibold tracking-tight text-[#F5F5F5]">
            Strike-by-Strike OI Heatmap
            {data ? (
              <span className="ml-1.5 text-[13px] font-medium text-[#8A93A5]">
                · {data.symbol}
              </span>
            ) : null}
          </h2>
          <InfoTooltip
            title="Strike OI Heatmap"
            align="left"
            content="Darker green or red shading shows where big option writers hold active positions across your selected strike range."
          />
        </div>

        <span className="text-[11px] tabular-nums text-[#8A93A5]">
          {visibleStrikes.length} Strikes in range
        </span>
      </div>

      {loading || !data ? (
        <div className="space-y-2 p-5">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              className="h-8 w-full animate-pulse rounded bg-[#171B24]"
            />
          ))}
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-[#1E2430] text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                <th className="px-5 py-2.5">Strike</th>
                <th className="px-3 py-2.5 text-right">Put OI</th>
                <th className="px-3 py-2.5 text-right">1D Put Chg</th>
                <th className="px-3 py-2.5 text-right">Call OI</th>
                <th className="px-3 py-2.5 text-right">1D Call Chg</th>
                <th className="px-3 py-2.5 text-right">Strike PCR</th>
                <th className="px-5 py-2.5 text-right">
                  <div className="inline-flex items-center justify-end gap-1">
                    <span>Option Activity</span>
                    <InfoTooltip
                      title="Option Activity Guide"
                      align="right"
                      wide
                      content={
                        <ul className="space-y-1.5 normal-case">
                          <li>
                            <strong className="text-[#10B981]">
                              Put Writing:
                            </strong>{" "}
                            Put OI rising strongly, showing sellers defending this level as support.
                          </li>
                          <li>
                            <strong className="text-[#10B981]">
                              Call Unwinding:
                            </strong>{" "}
                            Call sellers closing positions, easing overhead resistance.
                          </li>
                          <li>
                            <strong className="text-[#EF4444]">
                              Call Writing:
                            </strong>{" "}
                            Call OI rising strongly, showing sellers capping upside here.
                          </li>
                          <li>
                            <strong className="text-[#EF4444]">
                              Put Unwinding:
                            </strong>{" "}
                            Put sellers exiting positions, weakening support at this strike.
                          </li>
                          <li>
                            <strong className="text-[#D1D5DB]">
                              Balanced:
                            </strong>{" "}
                            Even or muted OI changes on both Call and Put sides.
                          </li>
                        </ul>
                      }
                    />
                  </div>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1E2430]">
              {visibleStrikes.map((row) => {
                const putHeat = computeHeatAlpha(row.put_oi, maxMetrics.maxPut);
                const callHeat = computeHeatAlpha(
                  row.call_oi,
                  maxMetrics.maxCall
                );
                const putChgHeat = computeHeatAlpha(
                  row.put_oi_chg,
                  maxMetrics.maxPutChg
                );
                const callChgHeat = computeHeatAlpha(
                  row.call_oi_chg,
                  maxMetrics.maxCallChg
                );

                const strikePcr =
                  row.call_oi > 0
                    ? (row.put_oi / row.call_oi).toFixed(2)
                    : "--";

                return (
                  <tr
                    key={row.strike}
                    className={`transition-colors duration-100 hover:bg-[#171B24] ${
                      row.is_atm ? "bg-[#171B24]/70" : ""
                    }`}
                  >
                    <td className="px-5 py-2">
                      <div className="flex items-center gap-2">
                        <span className="text-[12px] font-semibold tabular-nums text-[#F5F5F5]">
                          {row.strike.toLocaleString("en-IN")}
                        </span>
                        <div className="flex items-center gap-1">
                          {row.is_atm && (
                            <span className="rounded bg-[#1C212B] px-1.5 py-0.5 text-[9px] font-bold text-[#E5E7EB]">
                              ATM
                            </span>
                          )}
                          {row.is_put_wall && (
                            <span className="rounded bg-[#16A34A] px-1.5 py-0.5 text-[9px] font-bold text-white">
                              PW
                            </span>
                          )}
                          {row.is_call_wall && (
                            <span className="rounded bg-[#DC2626] px-1.5 py-0.5 text-[9px] font-bold text-white">
                              CW
                            </span>
                          )}
                          {row.is_max_pain && (
                            <span className="rounded bg-[#D97706] px-1.5 py-0.5 text-[9px] font-bold text-black">
                              MP
                            </span>
                          )}
                        </div>
                      </div>
                    </td>

                    <td
                      className={`px-3 py-2 text-right text-[12px] tabular-nums ${
                        putHeat.ratio > 0.45
                          ? "font-bold text-white"
                          : "font-medium text-[#F5F5F5]"
                      }`}
                      style={{
                        backgroundColor: `rgba(16, 185, 129, ${putHeat.alpha})`,
                      }}
                    >
                      {formatCompactOI(row.put_oi)}
                    </td>

                    <td
                      className={`px-3 py-2 text-right text-[12px] tabular-nums ${
                        putChgHeat.ratio > 0.45
                          ? "font-bold text-white"
                          : row.put_oi_chg >= 0
                            ? "font-medium text-[#10B981]"
                            : "font-medium text-[#EF4444]"
                      }`}
                      style={{
                        backgroundColor:
                          row.put_oi_chg >= 0
                            ? `rgba(16, 185, 129, ${putChgHeat.alpha})`
                            : `rgba(239, 68, 68, ${putChgHeat.alpha})`,
                      }}
                    >
                      {formatSignedOI(row.put_oi_chg)}
                    </td>

                    <td
                      className={`px-3 py-2 text-right text-[12px] tabular-nums ${
                        callHeat.ratio > 0.45
                          ? "font-bold text-white"
                          : "font-medium text-[#F5F5F5]"
                      }`}
                      style={{
                        backgroundColor: `rgba(239, 68, 68, ${callHeat.alpha})`,
                      }}
                    >
                      {formatCompactOI(row.call_oi)}
                    </td>

                    <td
                      className={`px-3 py-2 text-right text-[12px] tabular-nums ${
                        callChgHeat.ratio > 0.45
                          ? "font-bold text-white"
                          : row.call_oi_chg >= 0
                            ? "font-medium text-[#EF4444]"
                            : "font-medium text-[#10B981]"
                      }`}
                      style={{
                        backgroundColor:
                          row.call_oi_chg >= 0
                            ? `rgba(239, 68, 68, ${callChgHeat.alpha})`
                            : `rgba(16, 185, 129, ${callChgHeat.alpha})`,
                      }}
                    >
                      {formatSignedOI(row.call_oi_chg)}
                    </td>

                    <td className="px-3 py-2 text-right text-[12px] tabular-nums text-[#8A93A5]">
                      {strikePcr}
                    </td>

                    <td className="px-5 py-2 text-right">
                      <span
                        className={`inline-flex items-center rounded px-2 py-0.5 text-[10px] font-bold ${getOptionActivityBadgeClass(
                          row.buildup
                        )}`}
                      >
                        {row.buildup}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
