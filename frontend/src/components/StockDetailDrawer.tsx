import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import * as echarts from "echarts";
import {
  CandlestickSeries,
  ColorType,
  createChart,
  HistogramSeries,
  LineSeries,
  type IChartApi,
} from "lightweight-charts";
import { ExternalLink, Radar, X } from "lucide-react";
import { fetchStockDetail, type StockDetailResponse } from "../lib/api";

interface StockDetailDrawerProps {
  symbol: string | null;
  onClose: () => void;
  onOpenInOIRadar: (symbol: string) => void;
}

function formatMarketCap(val: number | null): string {
  if (val === null || val <= 0) return "N/A";
  const cr = val / 1e7; // 1 Crore = 10^7 INR
  if (cr >= 1_00_000) return `₹${(cr / 1_00_000).toFixed(2)} L Cr`;
  return `₹${Math.round(cr).toLocaleString("en-IN")} Cr`;
}

function formatCompactVolume(val: number): string {
  if (val <= 0) return "N/A";
  if (val >= 1_00_00_000) return `${(val / 1_00_00_000).toFixed(2)} Cr`;
  if (val >= 1_00_000) return `${(val / 1_00_000).toFixed(2)} L`;
  if (val >= 1_000) return `${(val / 1_000).toFixed(1)} K`;
  return `${val}`;
}

export function StockDetailDrawer({
  symbol,
  onClose,
  onOpenInOIRadar,
}: StockDetailDrawerProps) {
  const [detail, setDetail] = useState<StockDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const tvContainerRef = useRef<HTMLDivElement | null>(null);
  const tvChartRef = useRef<IChartApi | null>(null);
  const delivChartRef = useRef<HTMLDivElement | null>(null);
  const delivInstanceRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!symbol) return;

    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [symbol, onClose]);

  useEffect(() => {
    if (!symbol) {
      setDetail(null);
      return;
    }

    const controller = new AbortController();
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchStockDetail(symbol!, controller.signal);
        setDetail(res);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(
          err instanceof Error ? err.message : "Failed to load stock details."
        );
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void load();
    return () => controller.abort();
  }, [symbol]);

  // TradingView Lightweight Charts Candlestick + Volume + 20/50 EMA + OI Walls
  useEffect(() => {
    const el = tvContainerRef.current;
    if (!el || loading || !detail || detail.ohlcv.length === 0) return;

    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: "#000000" },
        textColor: "#8A93A5",
        fontFamily: "Inter, sans-serif",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "#141821" },
        horzLines: { color: "#141821" },
      },
      crosshair: {
        vertLine: { color: "#2A3242" },
        horzLine: { color: "#2A3242" },
      },
      rightPriceScale: {
        borderColor: "#1E2430",
      },
      timeScale: {
        borderColor: "#1E2430",
        timeVisible: false,
      },
      width: el.clientWidth,
      height: 310,
    });
    tvChartRef.current = chart;

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#10B981",
      downColor: "#EF4444",
      borderUpColor: "#10B981",
      borderDownColor: "#EF4444",
      wickUpColor: "#10B981",
      wickDownColor: "#EF4444",
    });

    candleSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.08, bottom: 0.24 },
    });

    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "",
    });
    volumeSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.8, bottom: 0 },
    });

    const ema20Series = chart.addSeries(LineSeries, {
      color: "#F59E0B",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    const ema50Series = chart.addSeries(LineSeries, {
      color: "#3B82F6",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    candleSeries.setData(
      detail.ohlcv.map((b) => ({
        time: b.time,
        open: b.open,
        high: b.high,
        low: b.low,
        close: b.close,
      }))
    );

    volumeSeries.setData(
      detail.ohlcv.map((b) => ({
        time: b.time,
        value: b.volume,
        color:
          b.close >= b.open
            ? "rgba(16, 185, 129, 0.35)"
            : "rgba(239, 68, 68, 0.35)",
      }))
    );

    ema20Series.setData(
      detail.ohlcv
        .filter((b) => b.ema20 !== null)
        .map((b) => ({ time: b.time, value: b.ema20! }))
    );

    ema50Series.setData(
      detail.ohlcv
        .filter((b) => b.ema50 !== null)
        .map((b) => ({ time: b.time, value: b.ema50! }))
    );

    if (detail.fo_overlay) {
      if (detail.fo_overlay.put_wall > 0) {
        candleSeries.createPriceLine({
          price: detail.fo_overlay.put_wall,
          color: "#10B981",
          lineWidth: 1,
          lineStyle: 2,
          axisLabelVisible: true,
          title: "Put Wall",
        });
      }
      if (detail.fo_overlay.call_wall > 0) {
        candleSeries.createPriceLine({
          price: detail.fo_overlay.call_wall,
          color: "#EF4444",
          lineWidth: 1,
          lineStyle: 2,
          axisLabelVisible: true,
          title: "Call Wall",
        });
      }
    }

    chart.timeScale().fitContent();

    const observer = new ResizeObserver(() => {
      if (tvContainerRef.current) {
        chart.applyOptions({ width: tvContainerRef.current.clientWidth });
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      chart.remove();
      tvChartRef.current = null;
    };
  }, [detail, loading]);

  // 20-Day Delivery % Trend ECharts Bar Chart
  useEffect(() => {
    const el = delivChartRef.current;
    if (!el || loading || !detail || detail.delivery_history.length === 0) {
      return;
    }

    const instance =
      echarts.getInstanceByDom(el) ??
      echarts.init(el, undefined, { renderer: "canvas" });
    delivInstanceRef.current = instance;

    const history = detail.delivery_history;

    instance.setOption(
      {
        backgroundColor: "#000000",
        animationDuration: 250,
        grid: { top: 14, right: 14, bottom: 24, left: 38 },
        tooltip: {
          trigger: "axis",
          backgroundColor: "#0E1117",
          borderColor: "#1E2430",
          borderWidth: 1,
          textStyle: {
            color: "#F5F5F5",
            fontFamily: "Inter, sans-serif",
            fontSize: 11,
          },
          formatter: (params: unknown) => {
            const arr = params as { dataIndex?: number }[];
            const idx = arr?.[0]?.dataIndex;
            if (idx === undefined || !history[idx]) return "";
            const pt = history[idx];
            return `
              <div style="font-family:Inter,sans-serif;font-variant-numeric:tabular-nums;">
                <div style="font-weight:600;margin-bottom:4px;">${pt.date}</div>
                <div style="color:#10B981;">Delivery: <strong>${pt.delivery_pct.toFixed(1)}%</strong></div>
                <div style="color:#8A93A5;">Close: ₹${pt.close_price.toFixed(2)}</div>
                <div style="color:#8A93A5;">Volume: ${formatCompactVolume(pt.volume)}</div>
              </div>
            `;
          },
        },
        xAxis: {
          type: "category",
          data: history.map((d) => d.date.slice(5)),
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
          min: 0,
          max: 100,
          splitLine: { lineStyle: { color: "#141821" } },
          axisLabel: {
            color: "#8A93A5",
            fontFamily: "Inter, sans-serif",
            fontSize: 10,
            formatter: "{value}%",
          },
        },
        series: [
          {
            type: "bar",
            barWidth: "58%",
            data: history.map((d) => ({
              value: d.delivery_pct,
              itemStyle: {
                color: d.delivery_pct >= 55 ? "#16A34A" : "#3B82F6",
                borderRadius: [2, 2, 0, 0],
              },
            })),
          },
        ],
      },
      true
    );

    const observer = new ResizeObserver(() => instance.resize());
    observer.observe(el);

    return () => {
      observer.disconnect();
      instance.dispose();
      delivInstanceRef.current = null;
    };
  }, [detail, loading]);

  if (!symbol) return null;

  const isUp = (detail?.chg_pct ?? 0) >= 0;

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`${symbol} stock detail drawer`}
      className="fixed inset-0 z-[100] flex justify-end bg-black/75 backdrop-blur-xs"
      onClick={onClose}
    >
      <aside
        className="flex h-full w-full max-w-2xl flex-col overflow-y-auto border-l border-[#1E2430] bg-[#0E1117] shadow-[-20px_0_60px_rgba(0,0,0,0.9)]"
        style={{
          animation: "panelEnter 180ms cubic-bezier(0.23, 1, 0.32, 1) both",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Drawer Header */}
        <div className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-[#1E2430] bg-[#0E1117]/95 px-5 py-4 backdrop-blur-md">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-[17px] font-bold tracking-tight text-[#F5F5F5]">
                {symbol}
              </h2>
              <span className="rounded bg-[#1C212B] px-2 py-0.5 text-[10px] font-semibold text-[#E5E7EB]">
                {detail?.sector ?? "NSE"}
              </span>
            </div>
            {detail && (
              <div className="mt-1 flex items-baseline gap-2 tabular-nums">
                <span className="text-[15px] font-semibold text-[#F5F5F5]">
                  ₹
                  {detail.ltp.toLocaleString("en-IN", {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}
                </span>
                <span
                  className={`text-[12px] font-semibold ${
                    isUp ? "text-[#10B981]" : "text-[#EF4444]"
                  }`}
                >
                  {isUp ? "+" : ""}
                  {detail.chg_pct.toFixed(2)}%
                </span>
              </div>
            )}
          </div>

          <div className="flex items-center gap-2">
            {detail?.fo_overlay && (
              <button
                type="button"
                onClick={() => {
                  onOpenInOIRadar(symbol);
                  onClose();
                }}
                className="pressable inline-flex cursor-pointer items-center gap-1.5 rounded bg-[#F5F5F5] px-3 py-1.5 text-[11px] font-bold text-black hover:bg-white"
              >
                <Radar className="h-3.5 w-3.5" />
                <span>Open in OI Radar</span>
              </button>
            )}

            <a
              href={`https://in.tradingview.com/chart/?symbol=NSE:${encodeURIComponent(symbol)}`}
              target="_blank"
              rel="noopener noreferrer"
              className="pressable inline-flex items-center gap-1.5 rounded border border-[#1E2430] bg-black px-3 py-1.5 text-[11px] font-semibold text-[#E5E7EB] hover:border-[#2A3242] hover:bg-[#171B24]"
            >
              <span>TradingView</span>
              <ExternalLink className="h-3 w-3" />
            </a>

            <button
              type="button"
              onClick={onClose}
              aria-label="Close stock drawer"
              className="pressable cursor-pointer rounded p-1.5 text-[#8A93A5] hover:bg-[#171B24] hover:text-[#F5F5F5]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Drawer Body */}
        <div className="flex-1 space-y-4 p-5">
          {loading ? (
            <div className="space-y-4">
              <div className="h-[310px] animate-pulse rounded-md border border-[#1E2430] bg-black" />
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {[0, 1, 2, 3].map((idx) => (
                  <div
                    key={idx}
                    className="h-16 animate-pulse rounded-md border border-[#1E2430] bg-black"
                  />
                ))}
              </div>
              <div className="h-[170px] animate-pulse rounded-md border border-[#1E2430] bg-black" />
            </div>
          ) : error ? (
            <div className="rounded-md border border-[#EF4444]/35 bg-black p-6 text-center">
              <p className="text-[12px] font-medium text-[#EF4444]">{error}</p>
            </div>
          ) : detail ? (
            <>
              {/* 4-Stat Summary Strip */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-md border border-[#1E2430] bg-black p-3">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                    Market Cap
                  </span>
                  <div className="mt-1 text-[13px] font-semibold tabular-nums text-[#F5F5F5]">
                    {formatMarketCap(detail.fundamentals.market_cap)}
                  </div>
                </div>

                <div className="rounded-md border border-[#1E2430] bg-black p-3">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                    P/E Ratio
                  </span>
                  <div className="mt-1 text-[13px] font-semibold tabular-nums text-[#F5F5F5]">
                    {detail.fundamentals.pe_ratio !== null
                      ? detail.fundamentals.pe_ratio.toFixed(2)
                      : "N/A"}
                  </div>
                </div>

                <div className="rounded-md border border-[#1E2430] bg-black p-3">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                    52W Range
                  </span>
                  <div className="mt-1 text-[12px] font-semibold tabular-nums text-[#F5F5F5]">
                    {detail.fundamentals.week_52_low !== null &&
                    detail.fundamentals.week_52_high !== null
                      ? `${detail.fundamentals.week_52_low.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} to ${detail.fundamentals.week_52_high.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                      : "N/A"}
                  </div>
                </div>

                <div className="rounded-md border border-[#1E2430] bg-black p-3">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
                    20D Avg Vol
                  </span>
                  <div className="mt-1 text-[13px] font-semibold tabular-nums text-[#F5F5F5]">
                    {formatCompactVolume(detail.fundamentals.avg_20d_vol)}
                  </div>
                </div>
              </div>

              {/* TradingView Lightweight Charts Candlestick + EMAs + OI Walls */}
              <div className="rounded-md border border-[#1E2430] bg-black p-3">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <span className="font-semibold text-[#F5F5F5]">
                    6M Daily Price &amp; Volume
                  </span>
                  <div className="flex flex-wrap items-center gap-3 text-[10px] font-semibold">
                    <span className="inline-flex items-center gap-1 text-[#F59E0B]">
                      <span className="h-0.5 w-3 bg-[#F59E0B]" />
                      20 EMA
                    </span>
                    <span className="inline-flex items-center gap-1 text-[#3B82F6]">
                      <span className="h-0.5 w-3 bg-[#3B82F6]" />
                      50 EMA
                    </span>
                    {detail.fo_overlay && (
                      <>
                        <span className="text-[#10B981]">
                          Put Wall{" "}
                          {detail.fo_overlay.put_wall.toLocaleString("en-IN")}
                        </span>
                        <span className="text-[#EF4444]">
                          Call Wall{" "}
                          {detail.fo_overlay.call_wall.toLocaleString("en-IN")}
                        </span>
                      </>
                    )}
                  </div>
                </div>

                <div
                  ref={tvContainerRef}
                  className="h-[310px] w-full overflow-hidden"
                />
              </div>

              {/* 20-Day Delivery % Trend Bar Chart */}
              <div className="rounded-md border border-[#1E2430] bg-black p-3">
                <div className="mb-1 flex items-center justify-between text-[11px]">
                  <span className="font-semibold text-[#F5F5F5]">
                    20-Day Delivery % Trend
                  </span>
                  <span className="text-[10px] text-[#8A93A5]">
                    Green bars ≥ 55% delivery
                  </span>
                </div>
                <div ref={delivChartRef} className="h-[175px] w-full" />
              </div>
            </>
          ) : null}
        </div>
      </aside>
    </div>,
    document.body
  );
}
