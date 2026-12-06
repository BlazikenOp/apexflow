import { useEffect, useRef, useState } from "react";
import {
  fetchDeliverySpikes,
  fetchFIIHistory,
  fetchParticipants,
  fetchSectorRRG,
  type DeliverySpikeItem,
  type FIIHistoryPoint,
  type FOMarketBreadth,
  type ParticipantPosition,
  type SectorRRGItem,
} from "../lib/api";
import { ParticipantStrip } from "./smart-money/ParticipantStrip";
import { FIIHistoryChart } from "./smart-money/FIIHistoryChart";
import { BreadthAndDivergenceStrip } from "./smart-money/BreadthAndDivergenceStrip";
import { DeliveryScanner } from "./smart-money/DeliveryScanner";
import { SectorRRGChart } from "./smart-money/SectorRRGChart";
import { StockDetailDrawer } from "./StockDetailDrawer";

interface SmartMoneyTabProps {
  onOpenInOIRadar: (symbol: string) => void;
  onDataLoaded?: () => void;
}

export function SmartMoneyTab({
  onOpenInOIRadar,
  onDataLoaded,
}: SmartMoneyTabProps) {
  const onDataLoadedRef = useRef(onDataLoaded);
  onDataLoadedRef.current = onDataLoaded;
  const [participants, setParticipants] = useState<ParticipantPosition[]>([]);
  const [foBreadth, setFoBreadth] = useState<FOMarketBreadth | null>(null);
  const [fiiHistory, setFiiHistory] = useState<FIIHistoryPoint[]>([]);
  const [deliveryItems, setDeliveryItems] = useState<DeliverySpikeItem[]>([]);
  const [sectors, setSectors] = useState<SectorRRGItem[]>([]);
  const [benchmark, setBenchmark] = useState("NIFTY 50");
  const [niftyCoveragePct, setNiftyCoveragePct] = useState<number | undefined>(
    undefined
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [drawerSymbol, setDrawerSymbol] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function loadSmartMoney() {
      setLoading(true);
      setError(null);
      try {
        const [pRes, hRes, dRes, rRes] = await Promise.all([
          fetchParticipants(controller.signal),
          fetchFIIHistory(20, controller.signal),
          fetchDeliverySpikes(controller.signal),
          fetchSectorRRG(controller.signal),
        ]);
        setParticipants(pRes.participants);
        setFoBreadth(pRes.breadth ?? null);
        setFiiHistory(hRes.points);
        setDeliveryItems(dRes.items);
        setSectors(rRes.sectors);
        setBenchmark(rRes.benchmark);
        setNiftyCoveragePct(rRes.nifty_coverage_pct);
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
            : "Failed to load Smart Money & Rotation data."
        );
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void loadSmartMoney();
    return () => controller.abort();
  }, []);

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
      {/* 1) Sector RRG Quadrant (Top Hero Section) */}
      <SectorRRGChart
        sectors={sectors}
        benchmark={benchmark}
        niftyCoveragePct={niftyCoveragePct}
        loading={loading}
        onSelectStock={setDrawerSymbol}
      />

      {/* 2) FII / DII / PRO / CLIENT Strip */}
      <ParticipantStrip participants={participants} loading={loading} />

      {/* 3) 20-Day FII Index Futures vs. Nifty 50 History Chart */}
      <FIIHistoryChart points={fiiHistory} loading={loading} />

      {/* 4) F&O Market Breadth & FII vs. Retail Contrarian Meter */}
      <BreadthAndDivergenceStrip
        participants={participants}
        breadth={foBreadth}
        loading={loading}
      />

      {/* 4) Delivery Spike Scanner (Full Width) */}
      <DeliveryScanner
        items={deliveryItems}
        loading={loading}
        onSelectStock={setDrawerSymbol}
      />

      <StockDetailDrawer
        symbol={drawerSymbol}
        onClose={() => setDrawerSymbol(null)}
        onOpenInOIRadar={onOpenInOIRadar}
      />
    </div>
  );
}
