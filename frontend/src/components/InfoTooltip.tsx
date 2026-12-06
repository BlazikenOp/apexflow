import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { Info } from "lucide-react";

interface InfoTooltipProps {
  title?: string;
  ariaLabel?: string;
  content: ReactNode;
  align?: "left" | "center" | "right";
  wide?: boolean;
  iconClassName?: string;
}

export function InfoTooltip({
  title,
  ariaLabel,
  content,
  align = "center",
  wide = false,
  iconClassName,
}: InfoTooltipProps) {
  const [hovered, setHovered] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [coords, setCoords] = useState<{
    top: number;
    left: number;
    ready: boolean;
  }>({ top: 0, left: 0, ready: false });

  const containerRef = useRef<HTMLSpanElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const closeTimerRef = useRef<number | null>(null);
  const tooltipId = useId();

  const isOpen = hovered || pinned;

  const cancelCloseTimer = () => {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  };

  const scheduleHoverClose = () => {
    cancelCloseTimer();
    closeTimerRef.current = window.setTimeout(() => {
      setHovered(false);
    }, 110);
  };

  const handleHoverEnter = () => {
    cancelCloseTimer();
    setHovered(true);
  };

  useEffect(() => {
    return () => cancelCloseTimer();
  }, []);

  useLayoutEffect(() => {
    if (!isOpen) {
      setCoords((prev) => (prev.ready ? { ...prev, ready: false } : prev));
      return;
    }

    const updatePosition = () => {
      const anchor = containerRef.current;
      const pop = popoverRef.current;
      if (!anchor || !pop) return;

      const aRect = anchor.getBoundingClientRect();
      const pRect = pop.getBoundingClientRect();
      const margin = 12;
      const gap = 8;

      let left: number;
      if (align === "left") {
        left = aRect.left;
      } else if (align === "right") {
        left = aRect.right - pRect.width;
      } else {
        left = aRect.left + aRect.width / 2 - pRect.width / 2;
      }

      if (left < margin) {
        left = margin;
      } else if (left + pRect.width > window.innerWidth - margin) {
        left = Math.max(margin, window.innerWidth - margin - pRect.width);
      }

      let top = aRect.bottom + gap;
      const overflowsBottom = top + pRect.height > window.innerHeight - margin;
      const hasSpaceAbove = aRect.top - gap - pRect.height >= margin;
      if (overflowsBottom && hasSpaceAbove) {
        top = aRect.top - gap - pRect.height;
      }

      setCoords({ top, left, ready: true });
    };

    updatePosition();
    window.addEventListener("scroll", updatePosition, true);
    window.addEventListener("resize", updatePosition);
    return () => {
      window.removeEventListener("scroll", updatePosition, true);
      window.removeEventListener("resize", updatePosition);
    };
  }, [isOpen, align, wide]);

  useEffect(() => {
    if (!pinned) return;

    const handlePointerDown = (event: MouseEvent) => {
      const target = event.target as Node;
      const inAnchor = containerRef.current?.contains(target) ?? false;
      const inPopover = popoverRef.current?.contains(target) ?? false;
      if (!inAnchor && !inPopover) {
        setPinned(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setPinned(false);
        setHovered(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [pinned]);

  return (
    <span
      ref={containerRef}
      className="relative inline-flex items-center align-middle"
      onMouseEnter={handleHoverEnter}
      onMouseLeave={scheduleHoverClose}
    >
      <button
        type="button"
        aria-label={ariaLabel ?? (title ? `${title} info` : "Metric info")}
        aria-expanded={isOpen}
        aria-describedby={isOpen ? tooltipId : undefined}
        onClick={(e) => {
          e.stopPropagation();
          setPinned((prev) => !prev);
        }}
        className={`pressable inline-flex cursor-pointer items-center justify-center rounded-full p-0.5 transition-colors duration-150 ${
          isOpen
            ? "text-[#F5F5F5]"
            : iconClassName ?? "text-[#8A8A8A] hover:text-[#F5F5F5]"
        }`}
      >
        <Info className="h-3.5 w-3.5" />
      </button>

      {isOpen &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            ref={popoverRef}
            id={tooltipId}
            role="tooltip"
            onMouseEnter={handleHoverEnter}
            onMouseLeave={scheduleHoverClose}
            className={`fixed z-[110] ${
              wide ? "w-80" : "w-64"
            } max-w-[calc(100vw-24px)] rounded-md border border-[#2A3242] bg-[#0E1117] p-3 text-left font-sans shadow-[0_12px_30px_-6px_rgba(0,0,0,0.92)]`}
            style={{
              top: coords.top,
              left: coords.left,
              visibility: coords.ready ? "visible" : "hidden",
              animation: coords.ready
                ? "panelEnter 150ms cubic-bezier(0.23, 1, 0.32, 1) both"
                : undefined,
            }}
          >
            {title && (
              <p className="mb-1 text-[11px] font-semibold tracking-tight text-[#F5F5F5]">
                {title}
              </p>
            )}
            <div className="text-[11px] leading-relaxed font-normal normal-case tracking-normal text-[#8A93A5]">
              {content}
            </div>
          </div>,
          document.body
        )}
    </span>
  );
}
