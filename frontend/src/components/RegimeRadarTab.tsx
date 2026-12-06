import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  fetchFOSymbols,
  fetchIndicesPulse,
  fetchOIRadar,
  fetchTopSetups,
  type ExpiryCycle,
  type IndexPulseItem,
  type OIRadarResponse,
  type StockRegimeItem,
  type TopSetupItem,
} from "../lib/api";
import { ControlBar } from "./fo-radar/ControlBar";
import { DivergingOIChart } from "./fo-radar/DivergingOIChart";
import { IndicesPulseStrip } from "./fo-radar/IndicesPulseStrip";
import { KeyLevelsAndRegime } from "./fo-radar/KeyLevelsAndRegime";
import { StrikeOIHeatmap } from "./fo-radar/StrikeOIHeatmap";
import { TopSetupsStrip } from "./fo-radar/TopSetupsStrip";

interface RegimeRadarTabProps {
  selectedSymbol: string;
  onSelectSymbol: (symbol: string) => void;
  onDataLoaded?: () => void;
}

type StripMode = "indices" | "setups";

function getDefaultStrikeBounds(res: OIRadarResponse): {
  min: number | null;
  max: number | null;
} {
  const list = res.strikes;
  if (list.length === 0) return { min: null, max: null };
  let atmIdx = list.findIndex((s) => s.is_atm);
  if (atmIdx < 0) {
    atmIdx = list.reduce((bestIdx, item, idx) => {
      const bestDiff = Math.abs(list[bestIdx].strike - res.atm_strike);
      const curDiff = Math.abs(item.strike - res.atm_strike);
      return curDiff < bestDiff ? idx : bestIdx;
    }, 0);
  }
  const lowIdx = Math.max(0, atmIdx - 10);
  const highIdx = Math.min(list.length - 1, atmIdx + 10);
  return {
    min: list[lowIdx].strike,
    max: list[highIdx].strike,
  };
}

export function RegimeRadarTab({
  selectedSymbol,
  onSelectSymbol,
  onDataLoaded,
}: RegimeRadarTabProps) {
  const onDataLoadedRef = useRef(onDataLoaded);
  onDataLoadedRef.current = onDataLoaded;
  const [stripMode, setStripMode] = useState<StripMode>("indices");

  const [stocks, setStocks] = useState<string[]>([]);
  const [stockRegimes, setStockRegimes] = useState<StockRegimeItem[]>([]);
  const [loadingSymbols, setLoadingSymbols] = useState(true);

  const [indicesPulse, setIndicesPulse] = useState<IndexPulseItem[]>([]);
  const [loadingPulse, setLoadingPulse] = useState(true);

  const [topSetups, setTopSetups] = useState<TopSetupItem[]>([]);
  const [loadingSetups, setLoadingSetups] = useState(true);

  const [expiry, setExpiry] = useState<ExpiryCycle>("nearest");

  const [radarData, setRadarData] = useState<OIRadarResponse | null>(null);
  const [strikeMin, setStrikeMin] = useState<number | null>(null);
  const [strikeMax, setStrikeMax] = useState<number | null>(null);
  const [loadingRadar, setLoadingRadar] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const handleSymbolChange = (sym: string) => {
    setExpiry("nearest");
    onSelectSymbol(sym);
  };

  useEffect(() => {
    setExpiry("nearest");
  }, [selectedSymbol]);

  useEffect(() => {
    const controller = new AbortController();

    async function loadInitial() {
      setLoadingSymbols(true);
      setLoadingPulse(true);
      setLoadingSetups(true);
      try {
        const [symRes, pulseRes, setupsRes] = await Promise.all([
          fetchFOSymbols(controller.signal),
          fetchIndicesPulse(controller.signal),
          fetchTopSetups(controller.signal),
        ]);
        setStocks(symRes.stocks);
        setStockRegimes(symRes.stock_regimes ?? []);
        setIndicesPulse(pulseRes.indices);
        setTopSetups(setupsRes.setups);
        if (!controller.signal.aborted) {
          onDataLoadedRef.current?.();
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(
          err instanceof Error ? err.message : "Failed to load F&O metadata."
        );
      } finally {
        if (!controller.signal.aborted) {
          setLoadingSymbols(false);
          setLoadingPulse(false);
          setLoadingSetups(false);
        }
      }
    }

    void loadInitial();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function loadRadar() {
      setLoadingRadar(true);
      setError(null);
      try {
        const res = await fetchOIRadar(
          selectedSymbol,
          expiry,
          controller.signal
        );
        setRadarData(res);
        const defaults = getDefaultStrikeBounds(res);
        setStrikeMin(defaults.min);
        setStrikeMax(defaults.max);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(
          err instanceof Error ? err.message : "Failed to load OI Radar data."
        );
      } finally {
        if (!controller.signal.aborted) {
          setLoadingRadar(false);
        }
      }
    }

    void loadRadar();
    return () => controller.abort();
  }, [selectedSymbol, expiry]);

  const availableMinStrike =
    radarData && radarData.strikes.length > 0
      ? radarData.strikes[0].strike
      : null;
  const availableMaxStrike =
    radarData && radarData.strikes.length > 0
      ? radarData.strikes[radarData.strikes.length - 1].strike
      : null;

  const handleStepMin = useCallback(
    (direction: -1 | 1) => {
      if (!radarData || strikeMin === null || strikeMax === null) return;
      const list = radarData.strikes;
      const minIdx = list.findIndex((s) => s.strike >= strikeMin);
      const maxIdx = list.findIndex((s) => s.strike >= strikeMax);
      if (minIdx < 0 || maxIdx < 0) return;
      const nextIdx = Math.max(0, Math.min(maxIdx - 2, minIdx + direction));
      setStrikeMin(list[nextIdx].strike);
    },
    [radarData, strikeMin, strikeMax]
  );

  const handleStepMax = useCallback(
    (direction: -1 | 1) => {
      if (!radarData || strikeMin === null || strikeMax === null) return;
      const list = radarData.strikes;
      const minIdx = list.findIndex((s) => s.strike >= strikeMin);
      const maxIdx = list.findIndex((s) => s.strike >= strikeMax);
      if (minIdx < 0 || maxIdx < 0) return;
      const nextIdx = Math.min(
        list.length - 1,
        Math.max(minIdx + 2, maxIdx + direction)
      );
      setStrikeMax(list[nextIdx].strike);
    },
    [radarData, strikeMin, strikeMax]
  );

  const handleResetRange = useCallback(() => {
    if (!radarData) return;
    const defaults = getDefaultStrikeBounds(radarData);
    setStrikeMin(defaults.min);
    setStrikeMax(defaults.max);
  }, [radarData]);

  const filteredStrikes = useMemo(() => {
    if (!radarData) return [];
    if (strikeMin === null || strikeMax === null) return radarData.strikes;
    return radarData.strikes.filter(
      (s) => s.strike >= strikeMin && s.strike <= strikeMax
    );
  }, [radarData, strikeMin, strikeMax]);

  return (
    <div className="panel-enter space-y-4">
      {/* Segmented Strip Header: Indices (6) | Top Stock Setups */}
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="relative grid grid-cols-2 rounded border border-[#1E2430] bg-[#0E1117] p-0.5">
            <div
              aria-hidden="true"
              className="segmented-pill pointer-events-none absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-[3px] bg-[#F5F5F5]"
              style={{
                transform: `translate3d(${stripMode === "indices" ? 0 : 100}%, 0, 0)`,
              }}
            />
            {(
              [
                { id: "indices", label: "Indices (6)" },
                { id: "setups", label: "Top Stock Setups" },
              ] as const
            ).map((mode) => {
              const active = stripMode === mode.id;
              return (
                <button
                  key={mode.id}
                  type="button"
                  onClick={() => setStripMode(mode.id)}
                  className={`pressable relative z-10 cursor-pointer whitespace-nowrap px-3 py-1 text-[11px] ${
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

          <span className="text-[11px] text-[#8A93A5]">
            {stripMode === "setups"
              ? "Auto-picked from all F&O stocks: top 2 Bullish, top 2 Bearish, and top 2 Choppy/Pinning by Regime Score."
              : "Click any card to load its strike radar below"}
          </span>
        </div>

        {stripMode === "indices" ? (
          <IndicesPulseStrip
            indices={indicesPulse}
            selectedSymbol={selectedSymbol}
            onSelectSymbol={handleSymbolChange}
            loading={loadingPulse}
          />
        ) : (
          <TopSetupsStrip
            setups={topSetups}
            selectedSymbol={selectedSymbol}
            onSelectSymbol={handleSymbolChange}
            loading={loadingSetups}
            hideHeader
          />
        )}
      </div>

      <ControlBar
        stocks={stocks}
        stockRegimes={stockRegimes}
        selectedSymbol={selectedSymbol}
        onSelectSymbol={handleSymbolChange}
        expiry={expiry}
        availableExpiries={radarData?.available_expiries ?? []}
        onSelectExpiry={setExpiry}
        loadingSymbols={loadingSymbols}
      />

      {error ? (
        <div className="rounded-lg border border-[#EF4444]/35 bg-[#0E1117] p-6 text-center">
          <p className="text-[12px] font-medium text-[#EF4444]">{error}</p>
          <p className="mt-1 text-[12px] text-[#8A93A5]">
            Confirm FastAPI is running on port 8000 and retry.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <DivergingOIChart
              data={radarData}
              strikes={filteredStrikes}
              minStrike={strikeMin}
              maxStrike={strikeMax}
              availableMinStrike={availableMinStrike}
              availableMaxStrike={availableMaxStrike}
              onStepMin={handleStepMin}
              onStepMax={handleStepMax}
              onResetRange={handleResetRange}
              loading={loadingRadar}
            />
            <KeyLevelsAndRegime data={radarData} loading={loadingRadar} />
          </div>

          <StrikeOIHeatmap
            data={radarData}
            strikes={filteredStrikes}
            loading={loadingRadar}
          />
        </>
      )}
    </div>
  );
}
