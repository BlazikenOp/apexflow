import { useCallback, useEffect, useRef, useState } from "react";
import {
  TopHeader,
  type ApiConnectionState,
  type EodSubTab,
  type IntradaySubTab,
  type WorkspaceMode,
} from "./components/TopHeader";
import { SmartMoneyTab } from "./components/SmartMoneyTab";
import { RegimeRadarTab } from "./components/RegimeRadarTab";
import { MarketHeatmapTab } from "./components/MarketHeatmapTab";
import { IntradayMarketPulseTab } from "./components/intraday/IntradayMarketPulseTab";
import { LiquidityScannerTab } from "./components/intraday/LiquidityScannerTab";
import {
  clearFrontendEodCache,
  fetchHealth,
  fetchIntradayPulse,
  fetchSyncStatus,
  prefetchRemainingEodTabs,
  triggerSync,
  type HealthStatus,
  type IntradayPulseResponse,
} from "./lib/api";

export function App() {
  const [workspace, setWorkspace] = useState<WorkspaceMode>("eod");
  const [eodTab, setEodTab] = useState<EodSubTab>("smart-money");
  const [intradayTab, setIntradayTab] = useState<IntradaySubTab>("market-pulse");

  const [selectedFoSymbol, setSelectedFoSymbol] = useState<string>("NIFTY");
  const [apiState, setApiState] = useState<ApiConnectionState>("connecting");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [showWakeBanner, setShowWakeBanner] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  const [intradayData, setIntradayData] =
    useState<IntradayPulseResponse | null>(null);
  const [intradayLoading, setIntradayLoading] = useState(false);
  const [intradayRefreshing, setIntradayRefreshing] = useState(false);
  const [intradayError, setIntradayError] = useState<string | null>(null);
  const intradayFetchedOnceRef = useRef(false);

  const retryTimerRef = useRef<number | null>(null);
  const slowTimerRef = useRef<number | null>(null);
  const hasReadyRef = useRef(false);
  const coldWaitingRef = useRef(false);
  const workspaceRef = useRef<WorkspaceMode>("eod");
  workspaceRef.current = workspace;
  const eodTabRef = useRef<EodSubTab>("smart-money");
  eodTabRef.current = eodTab;
  const selectedFoSymbolRef = useRef<string>("NIFTY");
  selectedFoSymbolRef.current = selectedFoSymbol;

  const clearHealthTimers = useCallback(() => {
    if (retryTimerRef.current !== null) {
      window.clearTimeout(retryTimerRef.current);
      retryTimerRef.current = null;
    }
    if (slowTimerRef.current !== null) {
      window.clearTimeout(slowTimerRef.current);
      slowTimerRef.current = null;
    }
  }, []);

  const loadIntradayPulse = useCallback(
    async (forceRefresh = false, silent = false, signal?: AbortSignal) => {
      if (forceRefresh) {
        setIntradayRefreshing(true);
      } else if (!silent) {
        setIntradayLoading(true);
      }
      if (!silent) {
        setIntradayError(null);
      }

      try {
        const res = await fetchIntradayPulse(forceRefresh, signal);
        setIntradayData(res);
        setIntradayError(null);
        intradayFetchedOnceRef.current = true;
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        if (!silent) {
          setIntradayError(
            err instanceof Error
              ? err.message
              : "Failed to load Intraday Market Pulse."
          );
        }
      } finally {
        if (!signal?.aborted) {
          setIntradayLoading(false);
          setIntradayRefreshing(false);
        }
      }
    },
    []
  );

  const checkHealth = useCallback(
    async (signal?: AbortSignal) => {
      clearHealthTimers();
      setApiState((prev) => (prev === "connected" ? prev : "connecting"));

      if (!hasReadyRef.current) {
        slowTimerRef.current = window.setTimeout(() => {
          coldWaitingRef.current = true;
          setShowWakeBanner(true);
        }, 4000);
      }

      try {
        const data = await fetchHealth(signal);
        if (slowTimerRef.current !== null) {
          window.clearTimeout(slowTimerRef.current);
          slowTimerRef.current = null;
        }
        if (signal?.aborted) return;

        setHealth(data);
        setApiState("connected");

        if (data.db_ready === false) {
          coldWaitingRef.current = true;
          setShowWakeBanner(true);
          retryTimerRef.current = window.setTimeout(() => {
            void checkHealth();
          }, 4000);
          return;
        }

        hasReadyRef.current = true;
        setShowWakeBanner(false);
        if (coldWaitingRef.current) {
          coldWaitingRef.current = false;
          setRefreshKey((k) => k + 1);
          if (workspaceRef.current === "intraday") {
            void loadIntradayPulse(false, false);
          }
        }
      } catch (error) {
        if (slowTimerRef.current !== null) {
          window.clearTimeout(slowTimerRef.current);
          slowTimerRef.current = null;
        }
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setApiState("error");
        coldWaitingRef.current = true;
        setShowWakeBanner(true);
        retryTimerRef.current = window.setTimeout(() => {
          void checkHealth();
        }, 4000);
      }
    },
    [clearHealthTimers, loadIntradayPulse]
  );

  useEffect(() => {
    const controller = new AbortController();
    void checkHealth(controller.signal);
    return () => {
      controller.abort();
      clearHealthTimers();
    };
  }, [checkHealth, clearHealthTimers]);

  // Lazy load intraday pulse when user enters Intraday workspace for the first time
  useEffect(() => {
    if (workspace !== "intraday" || intradayFetchedOnceRef.current) return;
    const controller = new AbortController();
    void loadIntradayPulse(false, false, controller.signal);
    return () => controller.abort();
  }, [workspace, loadIntradayPulse]);

  // Auto-refresh every 180s while viewing Intraday Analysis during open market hours
  const effectiveMarketStatus =
    intradayData?.market_status ?? health?.market_status ?? "CLOSED";
  useEffect(() => {
    if (workspace !== "intraday" || effectiveMarketStatus !== "OPEN") {
      return;
    }
    const timer = window.setInterval(() => {
      void loadIntradayPulse(false, true);
    }, 180_000);
    return () => window.clearInterval(timer);
  }, [workspace, effectiveMarketStatus, loadIntradayPulse]);

  const handleOpenInOIRadar = useCallback((symbol: string) => {
    setSelectedFoSymbol(symbol);
    setEodTab("regime-radar");
    setWorkspace("eod");
  }, []);

  const handleSmartMoneyLoaded = useCallback(() => {
    prefetchRemainingEodTabs("smart-money", selectedFoSymbolRef.current);
  }, []);

  const handleRegimeRadarLoaded = useCallback(() => {
    prefetchRemainingEodTabs("regime-radar", selectedFoSymbolRef.current);
  }, []);

  const handleHeatmapLoaded = useCallback(() => {
    prefetchRemainingEodTabs("market-heatmap", selectedFoSymbolRef.current);
  }, []);

  const handleSyncData = useCallback(async () => {
    if (syncing) return;
    setSyncing(true);
    try {
      const res = await triggerSync();
      if (res.status === "cooldown") {
        return;
      }
      for (let attempt = 0; attempt < 90; attempt++) {
        await new Promise((r) => setTimeout(r, 2000));
        const st = await fetchSyncStatus();
        if (!st.syncing) {
          if (st.last_sync_ok !== false) {
            clearFrontendEodCache();
            await checkHealth();
            setRefreshKey((k) => k + 1);
            if (workspaceRef.current !== "eod") {
              prefetchRemainingEodTabs(
                eodTabRef.current,
                selectedFoSymbolRef.current
              );
            }
          } else {
            await checkHealth();
          }
          break;
        }
      }
    } catch {
      await checkHealth();
    } finally {
      setSyncing(false);
    }
  }, [syncing, checkHealth]);

  return (
    <div className="min-h-screen bg-black text-[#F5F5F5]">
      <TopHeader
        workspace={workspace}
        onWorkspaceChange={setWorkspace}
        eodTab={eodTab}
        onEodTabChange={setEodTab}
        intradayTab={intradayTab}
        onIntradayTabChange={setIntradayTab}
        apiState={apiState}
        health={health}
        onRetryHealth={() => void checkHealth()}
        syncing={syncing}
        onSyncData={() => void handleSyncData()}
        intradayData={intradayData}
        intradayRefreshing={intradayRefreshing}
        onRefreshIntraday={() => void loadIntradayPulse(true, false)}
      />

      <main className="mx-auto max-w-[1440px] px-4 py-6 xl:px-6">
        {showWakeBanner && (
          <div
            role="status"
            aria-live="polite"
            className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#1E2430] bg-[#0E1117] px-4 py-3"
          >
            <div className="flex items-center gap-3">
              <span
                aria-hidden="true"
                className="h-2.5 w-2.5 shrink-0 animate-pulse rounded-full bg-[#3B82F6]"
              />
              <div>
                <p className="text-[12px] font-semibold text-[#F5F5F5]">
                  Waking up ApexFlow analytics server... First load after idle
                  can take 30 to 50 seconds.
                </p>
                <p className="mt-0.5 text-[11px] tabular-nums text-[#94A3B8]">
                  {health?.db_ready === false
                    ? "Initializing NSE/BSE market database in background. Retrying automatically every 4 seconds."
                    : "Retrying server connection automatically every 4 seconds."}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => void checkHealth()}
              className="pressable cursor-pointer rounded border border-[#2A3242] bg-black px-2.5 py-1 text-[11px] font-medium text-[#E5E7EB] hover:bg-[#171B24]"
            >
              Retry Now
            </button>
          </div>
        )}

        {workspace === "eod" ? (
          eodTab === "smart-money" ? (
            <SmartMoneyTab
              key={`sm-${refreshKey}`}
              onOpenInOIRadar={handleOpenInOIRadar}
              onDataLoaded={handleSmartMoneyLoaded}
            />
          ) : eodTab === "regime-radar" ? (
            <RegimeRadarTab
              key={`rr-${refreshKey}`}
              selectedSymbol={selectedFoSymbol}
              onSelectSymbol={setSelectedFoSymbol}
              onDataLoaded={handleRegimeRadarLoaded}
            />
          ) : (
            <MarketHeatmapTab
              key={`mh-${refreshKey}`}
              onOpenInOIRadar={handleOpenInOIRadar}
              onDataLoaded={handleHeatmapLoaded}
            />
          )
        ) : intradayTab === "market-pulse" ? (
          <IntradayMarketPulseTab
            data={intradayData}
            loading={intradayLoading}
            error={intradayError}
            onRetry={() => void loadIntradayPulse(true, false)}
            onSelectStock={handleOpenInOIRadar}
          />
        ) : (
          <LiquidityScannerTab
            data={intradayData}
            loading={intradayLoading}
            error={intradayError}
            onRetry={() => void loadIntradayPulse(true, false)}
            onSelectStock={handleOpenInOIRadar}
          />
        )}
      </main>
    </div>
  );
}

export default App;
