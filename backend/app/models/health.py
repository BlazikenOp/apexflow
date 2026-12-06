from typing import Literal
from pydantic import BaseModel


class IndiaVIXInfo(BaseModel):
    """India VIX latest level, 1-day percentage change, regime, and 1-year percentile."""

    value: float
    chg_pct: float
    regime: Literal["Low Vol", "Normal", "Elevated"]
    percentile: float | None = None


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str
    db_ready: bool = False
    syncing: bool = False
    market_date: str
    data_mode: str
    market_status: Literal["OPEN", "CLOSED"] = "CLOSED"
    india_vix: IndiaVIXInfo | None = None
