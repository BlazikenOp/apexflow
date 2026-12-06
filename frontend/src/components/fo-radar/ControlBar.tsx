import { useEffect, useMemo, useRef, useState } from "react";
import { Calendar, ChevronDown, Search, X } from "lucide-react";
import type {
  ExpiryCycle,
  ExpiryOption,
  ExpiryType,
  RegimeLabel,
  StockRegimeItem,
} from "../../lib/api";
import { InfoTooltip } from "../InfoTooltip";

export type RegimeFilter = "ALL" | RegimeLabel;

interface ControlBarProps {
  stocks: string[];
  stockRegimes: StockRegimeItem[];
  selectedSymbol: string;
  onSelectSymbol: (symbol: string) => void;
  expiry: ExpiryCycle;
  availableExpiries: ExpiryOption[];
  onSelectExpiry: (expiry: ExpiryCycle) => void;
  loadingSymbols: boolean;
}

function getExpiryTagClass(type: ExpiryType, active: boolean): string {
  if (active) {
    return "bg-black text-[#F5F5F5]";
  }
  switch (type) {
    case "Weekly":
      return "bg-[#16A34A] text-white";
    case "Monthly":
      return "bg-[#3B82F6] text-white";
    case "Quarterly":
      return "bg-[#D97706] text-black";
    case "Yearly":
      return "bg-[#1C212B] text-[#E5E7EB]";
  }
}

function getRegimeTagColor(label: RegimeLabel): string {
  switch (label) {
    case "TRENDING":
      return "text-[#10B981]";
    case "CHOPPY":
    case "PINNING":
      return "text-[#F59E0B]";
  }
}

export function ControlBar({
  stocks,
  stockRegimes,
  selectedSymbol,
  onSelectSymbol,
  expiry,
  availableExpiries,
  onSelectExpiry,
  loadingSymbols,
}: ControlBarProps) {
  const [regimeFilter, setRegimeFilter] = useState<RegimeFilter>("ALL");
  const [comboboxOpen, setComboboxOpen] = useState(false);
  const [stockQuery, setStockQuery] = useState("");
  const [highlightedIndex, setHighlightedIndex] = useState(0);
  const comboboxRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [expiryOpen, setExpiryOpen] = useState(false);
  const expiryRef = useRef<HTMLDivElement | null>(null);

  const regimeBySymbol = useMemo(() => {
    const map = new Map<string, StockRegimeItem>();
    for (const r of stockRegimes) {
      map.set(r.symbol, r);
    }
    return map;
  }, [stockRegimes]);

  const counts = useMemo(() => {
    let trending = 0;
    let choppy = 0;
    let pinning = 0;
    for (const r of stockRegimes) {
      if (r.regime_label === "TRENDING") trending++;
      else if (r.regime_label === "CHOPPY") choppy++;
      else if (r.regime_label === "PINNING") pinning++;
    }
    const allCount = stockRegimes.length > 0 ? stockRegimes.length : stocks.length;
    return { all: allCount, trending, choppy, pinning };
  }, [stockRegimes, stocks.length]);

  const regimeFilteredStocks = useMemo(() => {
    if (regimeFilter === "ALL") {
      return stockRegimes.length > 0
        ? stockRegimes
        : stocks.map((s) => ({
            symbol: s,
            regime_label: "CHOPPY" as RegimeLabel,
            regime_score: 50,
            spot_chg_pct: 0,
          }));
    }
    return [...stockRegimes]
      .filter((r) => r.regime_label === regimeFilter)
      .sort((a, b) => b.regime_score - a.regime_score);
  }, [regimeFilter, stockRegimes, stocks]);

  const filteredDropdownStocks = useMemo(() => {
    const q = stockQuery.trim().toLowerCase();
    if (!q) return regimeFilteredStocks;
    return regimeFilteredStocks.filter((s) =>
      s.symbol.toLowerCase().includes(q)
    );
  }, [regimeFilteredStocks, stockQuery]);

  const isStockSelected = stocks.includes(selectedSymbol);

  useEffect(() => {
    setHighlightedIndex(0);
  }, [stockQuery, comboboxOpen, regimeFilter]);

  useEffect(() => {
    if (!comboboxOpen && !expiryOpen) return;

    const handlePointerDown = (event: MouseEvent) => {
      const target = event.target as Node;
      if (
        comboboxOpen &&
        comboboxRef.current &&
        !comboboxRef.current.contains(target)
      ) {
        setComboboxOpen(false);
      }
      if (
        expiryOpen &&
        expiryRef.current &&
        !expiryRef.current.contains(target)
      ) {
        setExpiryOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setComboboxOpen(false);
        setExpiryOpen(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [comboboxOpen, expiryOpen]);

  const handleSelectStock = (stock: string) => {
    onSelectSymbol(stock);
    setStockQuery("");
    setComboboxOpen(false);
  };

  // Always default strictly to the Nearest Expiry (no Combined)
  const activeExpiryMeta: ExpiryOption = useMemo(() => {
    if (expiry === "nearest" && availableExpiries.length > 0) {
      return availableExpiries[0];
    }
    if (expiry === "next" && availableExpiries.length > 1) {
      return availableExpiries[1];
    }
    const found = availableExpiries.find((e) => e.date === expiry);
    if (found) return found;
    return (
      availableExpiries[0] ?? {
        date: "nearest",
        label: "Nearest Expiry",
        type: "Weekly",
      }
    );
  }, [expiry, availableExpiries]);

  return (
    <section
      aria-label="Derivatives instrument controls"
      className="space-y-2.5 rounded-lg border border-[#1E2430] bg-[#0E1117] px-4 py-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Searchable F&O Stocks Combobox */}
          <div ref={comboboxRef} className="relative flex items-center gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[#8A93A5]">
              Stock
            </span>
            <div
              className={`flex h-[32px] items-center rounded border px-2.5 transition-colors duration-150 ${
                isStockSelected
                  ? "border-[#F5F5F5]/60 bg-[#171B24]"
                  : "border-[#1E2430] bg-black focus-within:border-[#2A3242]"
              }`}
            >
              <Search className="mr-1.5 h-3.5 w-3.5 shrink-0 text-[#8A93A5]" />
              <input
                ref={inputRef}
                type="text"
                role="combobox"
                aria-expanded={comboboxOpen}
                aria-autocomplete="list"
                aria-label="Search F&O Stocks"
                value={
                  comboboxOpen
                    ? stockQuery
                    : isStockSelected
                      ? selectedSymbol
                      : stockQuery
                }
                placeholder="Search F&O Stocks..."
                onFocus={() => setComboboxOpen(true)}
                onChange={(e) => {
                  setStockQuery(e.target.value);
                  if (!comboboxOpen) setComboboxOpen(true);
                }}
                onKeyDown={(e) => {
                  if (e.key === "ArrowDown") {
                    e.preventDefault();
                    setComboboxOpen(true);
                    setHighlightedIndex((prev) =>
                      Math.min(
                        prev + 1,
                        Math.max(filteredDropdownStocks.length - 1, 0)
                      )
                    );
                  } else if (e.key === "ArrowUp") {
                    e.preventDefault();
                    setHighlightedIndex((prev) => Math.max(prev - 1, 0));
                  } else if (e.key === "Enter" && comboboxOpen) {
                    e.preventDefault();
                    const pick = filteredDropdownStocks[highlightedIndex];
                    if (pick) {
                      handleSelectStock(pick.symbol);
                    } else if (stockQuery.trim().length >= 2) {
                      handleSelectStock(stockQuery.trim().toUpperCase());
                    }
                  }
                }}
                className={`w-40 bg-transparent text-[11px] focus:outline-none ${
                  isStockSelected && !comboboxOpen
                    ? "font-bold text-[#F5F5F5]"
                    : "font-medium text-[#F5F5F5] placeholder:text-[#8A93A5]"
                }`}
              />
              {stockQuery ? (
                <button
                  type="button"
                  aria-label="Clear stock query"
                  onClick={() => {
                    setStockQuery("");
                    inputRef.current?.focus();
                  }}
                  className="ml-1 cursor-pointer text-[#8A93A5] hover:text-[#F5F5F5]"
                >
                  <X className="h-3 w-3" />
                </button>
              ) : (
                <button
                  type="button"
                  aria-label="Toggle F&O stocks list"
                  onClick={() => {
                    setComboboxOpen((prev) => !prev);
                    if (!comboboxOpen) inputRef.current?.focus();
                  }}
                  className="ml-1 cursor-pointer text-[#8A93A5] hover:text-[#F5F5F5]"
                >
                  <ChevronDown
                    className={`h-3.5 w-3.5 transition-transform duration-150 ${
                      comboboxOpen ? "rotate-180" : ""
                    }`}
                  />
                </button>
              )}
            </div>

            {comboboxOpen && (
              <div
                role="listbox"
                aria-label="F&O Stocks"
                className="absolute left-11 top-full z-50 mt-1.5 w-64 origin-top-left rounded-md border border-[#2A3242] bg-[#0E1117] shadow-[0_14px_32px_-8px_rgba(0,0,0,0.92)]"
                style={{
                  animation:
                    "panelEnter 150ms cubic-bezier(0.23, 1, 0.32, 1) both",
                }}
              >
                <div className="flex items-center justify-between border-b border-[#1E2430] px-3 py-1.5 text-[10px] font-medium text-[#8A93A5]">
                  <span>
                    {regimeFilter === "ALL"
                      ? "All F&O Stocks"
                      : `${regimeFilter} Stocks`}
                  </span>
                  <span className="tabular-nums">
                    {filteredDropdownStocks.length}
                  </span>
                </div>

                <div className="max-h-64 overflow-y-auto p-1">
                  {filteredDropdownStocks.length === 0 ? (
                    <p className="px-3 py-4 text-center text-[11px] text-[#8A93A5]">
                      No matching F&amp;O stock
                    </p>
                  ) : (
                    filteredDropdownStocks.map((item, idx) => {
                      const active = selectedSymbol === item.symbol;
                      const highlighted = idx === highlightedIndex;
                      const meta = regimeBySymbol.get(item.symbol) ?? item;
                      return (
                        <button
                          key={item.symbol}
                          type="button"
                          role="option"
                          aria-selected={active}
                          onMouseEnter={() => setHighlightedIndex(idx)}
                          onClick={() => handleSelectStock(item.symbol)}
                          className={`flex w-full cursor-pointer items-center justify-between rounded px-2.5 py-1.5 text-left text-[11px] transition-colors duration-100 ${
                            active
                              ? "bg-[#F5F5F5] font-bold text-black"
                              : highlighted
                                ? "bg-[#171B24] font-medium text-[#F5F5F5]"
                                : "font-medium text-[#F5F5F5] hover:bg-[#171B24]"
                          }`}
                        >
                          <span>{item.symbol}</span>
                          <div className="flex items-center gap-2 tabular-nums">
                            <span
                              className={`text-[10px] font-semibold ${
                                active
                                  ? "text-black"
                                  : getRegimeTagColor(meta.regime_label)
                              }`}
                            >
                              {meta.regime_label} {meta.regime_score}
                            </span>
                          </div>
                        </button>
                      );
                    })
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Regime Filter Pills with Live Counts & Info Tooltip */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="ml-1 text-[11px] font-semibold uppercase tracking-wider text-[#8A93A5]">
              Regime
            </span>
            {loadingSymbols ? (
              <div className="h-8 w-64 animate-pulse rounded border border-[#1E2430] bg-[#171B24]" />
            ) : (
              <div
                role="group"
                aria-label="Filter F&O stocks by regime"
                className="flex flex-wrap items-center rounded border border-[#1E2430] bg-black p-0.5"
              >
                {(
                  [
                    { id: "ALL", label: `All (${counts.all})` },
                    { id: "TRENDING", label: `Trending (${counts.trending})` },
                    { id: "CHOPPY", label: `Choppy (${counts.choppy})` },
                    { id: "PINNING", label: `Pinning (${counts.pinning})` },
                  ] as const
                ).map((pill) => {
                  const active = regimeFilter === pill.id;
                  return (
                    <button
                      key={pill.id}
                      type="button"
                      onClick={() => setRegimeFilter(pill.id)}
                      className={`pressable cursor-pointer rounded-[3px] px-2.5 py-1 text-[11px] tabular-nums transition-colors duration-150 ${
                        active
                          ? "bg-[#F5F5F5] font-bold text-black"
                          : "font-medium text-[#8A93A5] hover:text-[#F5F5F5]"
                      }`}
                    >
                      {pill.label}
                    </button>
                  );
                })}
              </div>
            )}
            <InfoTooltip
              title="Regime Filter Guide"
              align="center"
              wide
              content={
                <ul className="space-y-1.5">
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
              }
            />
          </div>
        </div>

        {/* Expiry Dropdown (Strict Nearest Default, No Combined) */}
        <div ref={expiryRef} className="relative flex items-center gap-2.5">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#8A93A5]">
            Expiry
          </span>

          <button
            type="button"
            aria-haspopup="listbox"
            aria-expanded={expiryOpen}
            onClick={() => setExpiryOpen((prev) => !prev)}
            className="pressable inline-flex h-[32px] cursor-pointer items-center gap-2 rounded border border-[#1E2430] bg-black px-3 text-[11px] font-semibold text-[#F5F5F5] hover:border-[#2A3242] hover:bg-[#171B24]"
          >
            <Calendar className="h-3.5 w-3.5 text-[#8A93A5]" />
            <span className="tabular-nums">{activeExpiryMeta.label}</span>
            <span
              className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase ${getExpiryTagClass(
                activeExpiryMeta.type,
                false
              )}`}
            >
              {activeExpiryMeta.type}
            </span>
            <ChevronDown
              className={`h-3.5 w-3.5 text-[#8A93A5] transition-transform duration-150 ${
                expiryOpen ? "rotate-180" : ""
              }`}
            />
          </button>

          {expiryOpen && (
            <div
              role="listbox"
              aria-label="Available Option Expiries"
              className="absolute right-0 top-full z-50 mt-1.5 w-64 origin-top-right rounded-md border border-[#2A3242] bg-[#0E1117] shadow-[0_14px_32px_-8px_rgba(0,0,0,0.92)]"
              style={{
                animation:
                  "panelEnter 150ms cubic-bezier(0.23, 1, 0.32, 1) both",
              }}
            >
              <div className="flex items-center justify-between border-b border-[#1E2430] px-3 py-1.5 text-[10px] font-medium text-[#8A93A5]">
                <span>Active Exchange Expiries</span>
                <span className="tabular-nums">{availableExpiries.length}</span>
              </div>

              <div className="max-h-72 overflow-y-auto p-1">
                {availableExpiries.map((opt, idx) => {
                  const isSelected =
                    expiry === opt.date ||
                    (expiry === "nearest" && idx === 0) ||
                    (expiry === "next" && idx === 1);
                  return (
                    <button
                      key={opt.date}
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      onClick={() => {
                        onSelectExpiry(opt.date);
                        setExpiryOpen(false);
                      }}
                      className={`flex w-full cursor-pointer items-center justify-between rounded px-2.5 py-1.5 text-left text-[11px] transition-colors duration-100 ${
                        isSelected
                          ? "bg-[#F5F5F5] font-bold text-black"
                          : "font-medium text-[#F5F5F5] hover:bg-[#171B24]"
                      }`}
                    >
                      <span className="tabular-nums">{opt.label}</span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase ${getExpiryTagClass(
                          opt.type,
                          isSelected
                        )}`}
                      >
                        {opt.type}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Compact Scrollable Quick-Pick Strip When a Specific Regime Filter is Active */}
      {regimeFilter !== "ALL" && (
        <div className="flex items-center gap-2 border-t border-[#1E2430] pt-2.5">
          <span className="shrink-0 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A5]">
            {regimeFilter} ({regimeFilteredStocks.length}):
          </span>
          <div className="flex flex-1 items-center gap-1.5 overflow-x-auto pb-1">
            {regimeFilteredStocks.map((st) => {
              const active = selectedSymbol === st.symbol;
              const up = st.spot_chg_pct >= 0;
              return (
                <button
                  key={st.symbol}
                  type="button"
                  onClick={() => onSelectSymbol(st.symbol)}
                  className={`pressable inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded border px-2 py-1 text-[11px] tabular-nums transition-colors duration-100 ${
                    active
                      ? "border-[#F5F5F5] bg-[#F5F5F5] font-bold text-black"
                      : "border-[#1E2430] bg-black font-medium text-[#F5F5F5] hover:border-[#2A3242] hover:bg-[#171B24]"
                  }`}
                >
                  <span>{st.symbol}</span>
                  <span
                    className={`text-[10px] font-semibold ${
                      active
                        ? up
                          ? "text-[#16A34A]"
                          : "text-[#DC2626]"
                        : up
                          ? "text-[#10B981]"
                          : "text-[#EF4444]"
                    }`}
                  >
                    {up ? "+" : ""}
                    {st.spot_chg_pct.toFixed(2)}%
                  </span>
                  <span
                    className={`rounded px-1 text-[9px] font-bold ${
                      active
                        ? "bg-black text-[#F5F5F5]"
                        : "bg-[#1C212B] text-[#E5E7EB]"
                    }`}
                  >
                    {st.regime_score}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
