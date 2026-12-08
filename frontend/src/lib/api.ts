export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export interface IndiaVIXInfo {
  value: number;
  chg_pct: number;
  regime: "Low Vol" | "Normal" | "Elevated";
  percentile?: number | null;
}

export interface HealthStatus {
  status: string;
  db_ready?: boolean;
  syncing?: boolean;
  market_date: string;
  data_mode: string;
  market_status?: "OPEN" | "CLOSED";
  session_state?: "LIVE" | "SETTLING" | "LAST_SESSION";
  eod_status?: "UPDATED" | "STALE" | "MOCK";
  expected_market_date?: string | null;
  sessions_behind?: number;
  last_sync_attempt_ist?: string | null;
  last_sync_ok?: boolean | null;
  last_sync_error?: string | null;
  india_vix?: IndiaVIXInfo | null;
}

export type OptNetBias = "Bullish" | "Bearish" | "Hedged" | "Neutral";
export type SentimentTag = "Bullish" | "Bearish" | "Covering" | "Mixed";

export interface ParticipantPosition {
  participant: string;
  role: string;
  index_fut_net: number;
  index_fut_delta: number;
  stock_fut_net: number;
  stock_fut_delta: number;
  opt_net_bias: OptNetBias;
  index_call_net: number;
  index_put_net: number;
  cash_net_cr: number | null;
  sentiment_tag: SentimentTag;
}

export interface FOMarketBreadth {
  advancers: number;
  decliners: number;
  unchanged: number;
  total: number;
}

export interface ParticipantsResponse {
  market_date: string;
  participants: ParticipantPosition[];
  breadth?: FOMarketBreadth | null;
}

export type DeliverySignal =
  | "Accumulation"
  | "Breakout"
  | "Distribution"
  | "Breakdown"
  | "Neutral";

export interface DeliverySpikeItem {
  symbol: string;
  sector: string;
  ltp: number;
  chg_pct: number;
  delivery_pct: number;
  vol_ratio: number;
  smart_money_score: number;
  selling_score?: number;
  is_spike?: boolean;
  is_override?: boolean;
  signal: DeliverySignal;
}

export interface DeliverySpikesResponse {
  market_date: string;
  items: DeliverySpikeItem[];
}

export type RRGQuadrant = "Leading" | "Weakening" | "Lagging" | "Improving";

export interface RRGPoint {
  date: string;
  rs_ratio: number;
  rs_momentum: number;
}

export interface SectorRRGItem {
  sector: string;
  quadrant: RRGQuadrant;
  rs_ratio: number;
  rs_momentum: number;
  nifty_weight_pct: number;
  tail: RRGPoint[];
}

export interface SectorRRGResponse {
  market_date: string;
  benchmark: string;
  nifty_coverage_pct?: number;
  weights_basis?: "live" | "indicative";
  sectors: SectorRRGItem[];
}

export interface SectorStockItem {
  symbol: string;
  ltp: number;
  chg_pct: number;
  delivery_pct: number;
  vol_ratio: number;
  sector_weight_pct: number;
  nifty_weight_pct: number | null;
}

export interface SectorStocksResponse {
  market_date: string;
  sector: string;
  stocks: SectorStockItem[];
}

export interface FIIHistoryPoint {
  date: string;
  fii_idx_fut_net: number;
  fii_idx_fut_chg: number;
  client_idx_fut_net: number;
  client_idx_fut_chg: number;
  nifty_close: number;
  nifty_chg_pct: number;
}

export interface FIIHistoryResponse {
  market_date: string;
  days: number;
  points: FIIHistoryPoint[];
}

export type HeatmapBuildup =
  | "Long Buildup"
  | "Short Covering"
  | "Short Buildup"
  | "Long Unwinding"
  | "Neutral";

export interface HeatmapStockItem {
  symbol: string;
  sector: string;
  ltp: number;
  chg_pct: number;
  turnover_cr: number;
  futures_oi_chg_pct: number;
  futures_buildup: HeatmapBuildup;
  delivery_pct: number;
  regime_label: RegimeLabel;
  atm_iv?: number | null;
  atm_iv_chg?: number | null;
  iv_percentile?: number | null;
}

export interface HeatmapThresholds {
  min_price_chg_pct: number;
  min_oi_chg_pct: number;
}

export interface FOHeatmapSummary {
  total_stocks: number;
  advancers: number;
  decliners: number;
  unchanged: number;
  long_buildup: number;
  short_covering: number;
  short_buildup: number;
  long_unwinding: number;
  neutral: number;
}

export interface FOHeatmapResponse {
  market_date: string;
  sectors: string[];
  thresholds?: HeatmapThresholds;
  summary: FOHeatmapSummary;
  items: HeatmapStockItem[];
}

export type ExchangeCode = "NSE" | "BSE";
export type ExpiryCycle = string;
export type ExpiryType = "Weekly" | "Monthly" | "Quarterly" | "Yearly";
export type RegimeLabel = "TRENDING" | "CHOPPY" | "PINNING";
export type OIBuildupLabel =
  | "Long Buildup"
  | "Short Buildup"
  | "Short Covering"
  | "Long Unwinding";
export type OptionActivityLabel =
  | "Put Writing"
  | "Call Writing"
  | "Call Unwinding"
  | "Put Unwinding"
  | "Balanced";

export interface ExpiryOption {
  date: string;
  label: string;
  type: ExpiryType;
}

export interface IndexSymbolItem {
  symbol: string;
  exchange: ExchangeCode;
}

export interface StockRegimeItem {
  symbol: string;
  regime_label: RegimeLabel;
  regime_score: number;
  spot_chg_pct: number;
}

export interface FOSymbolsResponse {
  indices: IndexSymbolItem[];
  stocks: string[];
  stock_regimes: StockRegimeItem[];
}

export interface StrikeWallLevel {
  strike: number;
  oi: number;
  oi_chg: number;
  dist_pct: number;
}

export interface KeyLevels {
  call_wall: StrikeWallLevel;
  put_wall: StrikeWallLevel;
  max_pain: number;
  max_pain_dist_pct: number;
  upside_pts?: number;
  downside_pts?: number;
  long_rr?: number | null;
  short_rr?: number | null;
  pcr_oi: number;
  pcr_chg_oi: number;
  pcr_meaning: string;
  pcr_chg_meaning: string;
  total_call_oi: number;
  total_put_oi: number;
  total_call_oi_chg: number;
  total_put_oi_chg: number;
}

export interface RegimeFactor {
  label: string;
  value: string;
  bias: "bullish" | "bearish" | "neutral";
}

export interface RegimeInfo {
  score: number;
  label: RegimeLabel;
  oi_buildup: OIBuildupLabel;
  factors: RegimeFactor[];
}

export interface StrikeOIItem {
  strike: number;
  call_oi: number;
  put_oi: number;
  call_oi_chg: number;
  put_oi_chg: number;
  buildup: OptionActivityLabel;
  is_atm: boolean;
  is_call_wall: boolean;
  is_put_wall: boolean;
  is_max_pain: boolean;
}

export interface TopSetupItem {
  symbol: string;
  exchange: ExchangeCode;
  category: "BULLISH" | "BEARISH" | "CHOPPY";
  spot_price: number;
  spot_chg_pct: number;
  regime_score: number;
  regime_label: RegimeLabel;
  oi_buildup: OIBuildupLabel;
  put_wall: number;
  call_wall: number;
}

export interface TopSetupsResponse {
  market_date: string;
  setups: TopSetupItem[];
}

export interface OIRadarResponse {
  symbol: string;
  exchange: ExchangeCode;
  expiry: ExpiryCycle;
  expiry_date: string;
  available_expiries: ExpiryOption[];
  spot_price: number;
  spot_chg_pct: number;
  atm_strike: number;
  strike_step: number;
  atm_iv?: number | null;
  hv_20?: number | null;
  iv_percentile?: number | null;
  iv_history_days?: number;
  iv_status?: string | null;
  key_levels: KeyLevels;
  regime: RegimeInfo;
  strikes: StrikeOIItem[];
}

export interface IndexPulseItem {
  symbol: string;
  exchange: ExchangeCode;
  category: "BULLISH" | "BEARISH" | "CHOPPY";
  spot_price: number;
  spot_chg_pct: number;
  regime_score: number;
  regime_label: RegimeLabel;
  oi_buildup: OIBuildupLabel;
  put_wall: number;
  call_wall: number;
}

export interface IndicesPulseResponse {
  market_date: string;
  indices: IndexPulseItem[];
}

export interface OHLCVBar {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  ema20: number | null;
  ema50: number | null;
}

export interface DeliveryHistoryPoint {
  date: string;
  delivery_pct: number;
  volume: number;
  close_price: number;
}

export interface StockFundamentals {
  sector: string;
  market_cap: number | null;
  pe_ratio: number | null;
  week_52_high: number | null;
  week_52_low: number | null;
  day_high: number | null;
  day_low: number | null;
  avg_20d_vol: number;
}

export interface StockFOOverlay {
  call_wall: number;
  put_wall: number;
  max_pain: number;
  pcr_oi: number;
  expiry_date: string;
}

export interface StockDetailResponse {
  symbol: string;
  sector: string;
  ltp: number;
  chg_pct: number;
  fundamentals: StockFundamentals;
  ohlcv: OHLCVBar[];
  delivery_history: DeliveryHistoryPoint[];
  fo_overlay: StockFOOverlay | null;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  init?: RequestInit
): Promise<T> {
  const url = `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
  const response = await fetch(url, {
    cache: "no-store",
    ...init,
    headers: {
      Accept: "application/json",
      ...init?.headers,
    },
  });

  if (!response.ok) {
    throw new ApiError(
      `API request failed: ${response.status} ${response.statusText}`,
      response.status
    );
  }

  return (await response.json()) as T;
}

export interface SyncTriggerResponse {
  status: string;
  message: string;
  retry_after_sec?: number;
  synced_date?: string | null;
  previous_date?: string | null;
  sources_succeeded?: string[];
  sources_failed?: string[];
  error_summary?: string | null;
}

export interface SyncStatusResponse {
  syncing: boolean;
  last_sync_ok?: boolean | null;
  market_date: string;
  data_mode: string;
  eod_status?: "UPDATED" | "STALE" | "MOCK";
  sessions_behind?: number;
  synced_date?: string | null;
  previous_date?: string | null;
  sources_succeeded?: string[];
  sources_failed?: string[];
  error_summary?: string | null;
  last_sync_attempt_ist?: string | null;
}

let eodCacheEpoch = 0;
const eodResponseCache = new Map<string, unknown>();
const eodInFlightCache = new Map<string, Promise<unknown>>();

export function clearFrontendEodCache(): void {
  eodCacheEpoch += 1;
  eodResponseCache.clear();
  eodInFlightCache.clear();
}

export function getFrontendEodCacheSize(): number {
  return eodResponseCache.size;
}

function withAbortSignal<T>(
  promise: Promise<T>,
  signal?: AbortSignal
): Promise<T> {
  if (!signal) return promise;
  if (signal.aborted) {
    return Promise.reject(new DOMException("Aborted", "AbortError"));
  }
  return new Promise<T>((resolve, reject) => {
    const onAbort = () => {
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal.addEventListener("abort", onAbort, { once: true });
    promise.then(
      (val) => {
        signal.removeEventListener("abort", onAbort);
        resolve(val);
      },
      (err) => {
        signal.removeEventListener("abort", onAbort);
        reject(err);
      }
    );
  });
}

function eodFetch<T>(path: string, signal?: AbortSignal): Promise<T> {
  const key = path.startsWith("/") ? path : `/${path}`;
  if (eodResponseCache.has(key)) {
    return withAbortSignal(
      Promise.resolve(eodResponseCache.get(key) as T),
      signal
    );
  }

  let pending = eodInFlightCache.get(key) as Promise<T> | undefined;
  if (!pending) {
    const startEpoch = eodCacheEpoch;
    pending = apiFetch<T>(key)
      .then((data) => {
        if (eodCacheEpoch === startEpoch) {
          eodResponseCache.set(key, data);
        }
        return data;
      })
      .finally(() => {
        if (eodInFlightCache.get(key) === pending) {
          eodInFlightCache.delete(key);
        }
      });
    eodInFlightCache.set(key, pending);
  }

  return withAbortSignal(pending, signal);
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthStatus> {
  return apiFetch<HealthStatus>("/api/health", { signal });
}

export function triggerSync(): Promise<SyncTriggerResponse> {
  return apiFetch<SyncTriggerResponse>("/api/sync", { method: "POST" });
}

export function fetchSyncStatus(
  signal?: AbortSignal
): Promise<SyncStatusResponse> {
  return apiFetch<SyncStatusResponse>("/api/sync/status", { signal });
}

export function fetchParticipants(
  signal?: AbortSignal
): Promise<ParticipantsResponse> {
  return eodFetch<ParticipantsResponse>("/api/smart-money/participants", signal);
}

export function fetchDeliverySpikes(
  signal?: AbortSignal
): Promise<DeliverySpikesResponse> {
  return eodFetch<DeliverySpikesResponse>(
    "/api/smart-money/delivery-spikes",
    signal
  );
}

export function fetchSectorRRG(
  signal?: AbortSignal
): Promise<SectorRRGResponse> {
  return eodFetch<SectorRRGResponse>("/api/smart-money/sector-rrg", signal);
}

export function fetchSectorStocks(
  sector: string,
  signal?: AbortSignal
): Promise<SectorStocksResponse> {
  const params = new URLSearchParams({ sector: sector.trim().toUpperCase() });
  return eodFetch<SectorStocksResponse>(
    `/api/smart-money/sector-stocks?${params.toString()}`,
    signal
  );
}

export function fetchFIIHistory(
  days = 20,
  signal?: AbortSignal
): Promise<FIIHistoryResponse> {
  const params = new URLSearchParams({ days: String(days) });
  return eodFetch<FIIHistoryResponse>(
    `/api/smart-money/fii-history?${params.toString()}`,
    signal
  );
}

export function fetchFOHeatmap(
  signal?: AbortSignal
): Promise<FOHeatmapResponse> {
  return eodFetch<FOHeatmapResponse>("/api/smart-money/fo-heatmap", signal);
}

export function fetchFOSymbols(
  signal?: AbortSignal
): Promise<FOSymbolsResponse> {
  return eodFetch<FOSymbolsResponse>("/api/fo/symbols", signal);
}

export function fetchOIRadar(
  symbol: string,
  expiry: ExpiryCycle,
  signal?: AbortSignal
): Promise<OIRadarResponse> {
  const params = new URLSearchParams({
    symbol: symbol.trim().toUpperCase(),
    expiry: expiry.trim().toLowerCase(),
  });
  return eodFetch<OIRadarResponse>(
    `/api/fo/oi-radar?${params.toString()}`,
    signal
  );
}

export function fetchTopSetups(
  signal?: AbortSignal
): Promise<TopSetupsResponse> {
  return eodFetch<TopSetupsResponse>("/api/fo/top-setups", signal);
}

export function fetchIndicesPulse(
  signal?: AbortSignal
): Promise<IndicesPulseResponse> {
  return eodFetch<IndicesPulseResponse>("/api/fo/indices-pulse", signal);
}

export function prefetchRemainingEodTabs(
  activeTab: "smart-money" | "regime-radar" | "market-heatmap",
  foSymbol = "NIFTY"
): void {
  const tasks: Promise<unknown>[] = [];

  if (activeTab !== "smart-money") {
    tasks.push(
      fetchParticipants(),
      fetchFIIHistory(20),
      fetchDeliverySpikes(),
      fetchSectorRRG()
    );
  }

  if (activeTab !== "regime-radar") {
    tasks.push(
      fetchFOSymbols(),
      fetchIndicesPulse(),
      fetchTopSetups(),
      fetchOIRadar(foSymbol, "nearest")
    );
  }

  if (activeTab !== "market-heatmap") {
    tasks.push(fetchFOHeatmap());
  }

  for (const task of tasks) {
    void task.catch(() => {
      // Background prefetch failures are intentionally suppressed until user opens tab
    });
  }
}

export function fetchStockDetail(
  symbol: string,
  signal?: AbortSignal
): Promise<StockDetailResponse> {
  return apiFetch<StockDetailResponse>(
    `/api/stocks/${encodeURIComponent(symbol)}/detail`,
    { signal }
  );
}

export interface IntradayBreadth {
  advancers: number;
  decliners: number;
  unchanged: number;
  total: number;
}

export interface NiftyVixRegime {
  nifty_chg_pct: number;
  vix_chg_pct: number;
  vix_value: number;
  label: string;
  tone: "bullish" | "bearish" | "divergence" | "neutral";
  summary: string;
}

export interface IntradayIndexCard {
  symbol: string;
  ltp: number;
  prev_close: number;
  chg_pts: number;
  chg_pct: number;
  orb_high: number | null;
  orb_low: number | null;
  orb_status:
    | "ORB High"
    | "ORB Low"
    | "Inside ORB"
    | "ORB High Breakout"
    | "ORB Low Breakdown";
  atm_iv: number | null;
  daily_sigma_pct: number;
  upper_1sigma: number;
  lower_1sigma: number;
  sigma_multiple: number;
  call_wall: number | null;
  put_wall: number | null;
  max_pain: number | null;
  call_wall_dist_pct: number | null;
  put_wall_dist_pct: number | null;
  wall_status: string;
}

export interface NiftyContributorItem {
  symbol: string;
  sector: string;
  ltp: number;
  chg_pct: number;
  weight_pct: number;
  points: number;
}

export interface IntradaySectorItem {
  name: string;
  ltp: number;
  chg_pct: number;
}

export interface IntradayScannerStock {
  symbol: string;
  sector: string;
  ltp: number;
  prev_close: number;
  chg_pct: number;
  day_high: number;
  day_low: number;
  cum_volume: number;
  vwap: number;
  vwap_dist_pct: number;
  turnover_cr: number;
  rvol: number | null;
  orb_high: number | null;
  orb_low: number | null;
  orb_status:
    | "ORB High Breakout"
    | "ORB Low Breakdown"
    | "Above ORB"
    | "Below ORB"
    | "Inside ORB";
  call_wall: number | null;
  put_wall: number | null;
  wall_status: string;
  atm_iv: number | null;
  sigma_multiple: number | null;
  past_1sigma: boolean;
}

export interface IntradayPulseResponse {
  market_status: "OPEN" | "CLOSED";
  session_state?: "LIVE" | "SETTLING" | "LAST_SESSION";
  session_date: string;
  last_updated_ist: string;
  data_timestamp_ist?: string;
  fetched_at_ist?: string;
  price_basis?: "intraday_5m" | "settled_close" | "eod_fallback";
  session_elapsed_pct: number;
  cache_ttl_sec: number;
  data_source: "yfinance" | "eod_fallback";
  india_vix_value: number;
  india_vix_chg_pct: number;
  breadth: IntradayBreadth;
  nifty_vix_regime: NiftyVixRegime;
  indices: IntradayIndexCard[];
  top_drivers: NiftyContributorItem[];
  top_drags: NiftyContributorItem[];
  sectors: IntradaySectorItem[];
  stocks: IntradayScannerStock[];
}

export function fetchIntradayPulse(
  forceRefresh = false,
  signal?: AbortSignal
): Promise<IntradayPulseResponse> {
  const qs = forceRefresh ? "?force_refresh=true" : "";
  return apiFetch<IntradayPulseResponse>(`/api/intraday/pulse${qs}`, {
    signal,
  });
}
