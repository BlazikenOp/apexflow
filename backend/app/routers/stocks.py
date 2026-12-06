from fastapi import APIRouter, HTTPException

from app.models.stock_detail import StockDetailResponse
from app.services.stock_detail import get_stock_detail

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


@router.get("/{symbol}/detail", response_model=StockDetailResponse)
async def fetch_stock_detail(symbol: str) -> StockDetailResponse:
    """Return 6M OHLCV, EMAs, fundamentals, 20D delivery trend, and F&O walls."""
    clean = symbol.strip().upper()
    if not clean or len(clean) > 20:
        raise HTTPException(status_code=400, detail="Invalid stock symbol")
    detail = get_stock_detail(clean)
    if not detail.ohlcv and not detail.delivery_history:
        raise HTTPException(
            status_code=404, detail=f"No market data found for {clean}"
        )
    return detail
