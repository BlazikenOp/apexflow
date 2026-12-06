# ApexFlow

Institutional-style Indian equities and NSE/BSE derivatives analytics terminal split across a FastAPI/SQLite backend and a React/TypeScript frontend.

## Workspaces & Analytical Modules

### 1. EOD Analysis Workspace
1. **Smart Money & Rotation**
   - **Participant OI & Contrarian Meter**: Tracks EOD net contracts (`Long - Short`) for `FII / FPI`, `DII`, `PRO`, and `CLIENT`, comparing Smart Money (`FII + PRO`) index futures against Retail (`CLIENT`).
   - **20-Day FII History**: Chronological plot of FII net index futures, daily change, and Nifty 50 closes.
   - **F&O Market Breadth**: Live count of green vs. red closes across active NSE F&O equities (`cash_delivery` joined with active `STF`/`STO` symbols).
   - **Sector Relative Rotation Graph (RRG)**: 8 NSE sectoral indices plotted vs. NIFTY 50 with 10-period `RS-Ratio` and `RS-Momentum` tails plus drifted Nifty 50 constituent coverage.
   - **Symmetric Delivery Spike Scanner**: Evaluates all active F&O stocks on a 2x2 framework:
     - `Accumulation`: `chg_pct >= +0.5%`, `vol_ratio >= 1.2x`, `delivery_pct >= 55%`
     - `Breakout`: `chg_pct >= +0.5%`, `vol_ratio >= 1.5x`, `25% <= delivery_pct < 55%`
     - `Distribution`: `chg_pct <= -0.5%`, `vol_ratio >= 1.2x`, `delivery_pct >= 55%`
     - `Breakdown`: `chg_pct <= -0.5%`, `vol_ratio >= 1.5x`, `25% <= delivery_pct < 55%`
     - `Extreme Move Override`: When `abs(chg_pct) >= 3.0%`, `vol_ratio >= 1.2x`, and `vol_ratio * delivery_pct >= 45%` (for `delivery_pct < 55%` outside standard momentum), promotes to `Breakout` or `Breakdown` flagged as override.
     - Remaining stocks are classified as `Neutral` with score `< 40`.

2. **F&O OI & Regime Radar**
   - **Black-76 Implied Volatility & IV Percentile**: Computes ATM IV (`r = 6.5%`, `T = max(DTE, 0.5) / 365`) using active near futures on monthly contracts and Put-Call Parity synthetic forwards (`F = K + exp(r * T) * (C - P)`) on weekly expiries, ranked against 252 trading sessions of `iv_history` and compared against 20-day log-return Historical Volatility (`HV20`).
   - **OI Walls, Max Pain, PCR & Futures Buildup**: Derives Call/Put OI Walls within +/-15 strikes of Spot, minimum option-writer payoff Max Pain strike, Put-Call Ratio (`tot_put_oi / max(tot_call_oi, 1)`), near-month Futures Buildup (`Long Buildup`, `Short Buildup`, `Short Covering`, `Long Unwinding`), and inside-wall Risk:Reward ratios.
   - **Regime Classification**: Composite `[0, 100]` regime score (`>= 70 TRENDING`, `35..69 CHOPPY`, `< 35 PINNING`).

3. **Market Heatmap**
   - Sector-grouped F&O treemap sized by turnover and tagged by futures buildup (`|chg| >= 0.5%` and `|fut_oi_chg| >= 2.0%` noise filter, otherwise `Neutral`), paired with Black-76 ATM IV and IV Percentile (`<= 20%` Cheap, `>= 80%` Expensive).

### 2. Intraday Analysis Workspace
1. **Index & Market Pulse**
   - Fuses 5m `yfinance` index feeds (`NIFTY`, `BANKNIFTY`, `FINNIFTY`, `SENSEX`, `^INDIAVIX`) with settled EOD Call/Put Walls, Max Pain, and Monthly Benchmark ATM IV (`daily_sigma_pct = ATM_IV / sqrt(252)` mapped onto a `[-1.5sigma, +1.5sigma]` track).
   - Preserves settled EOD India VIX parity with the Navbar during closed market hours while tracking live VIX moves when NSE is open (`09:15..15:30 IST`).
   - Displays Nifty vs. VIX correlation regime, Top Drivers/Drags index contributors, and 8 sectoral movers.

2. **Nifty 50 Liquidity & Breakout Scanner**
   - Computes typical-price VWAP (`sum((H+L+C)/3 * V) / sum(V)`) and 15m Opening Range High/Low (`09:15..09:29 IST`), separating VWAP-confirmed breakouts (`ORB High Breakout`, `ORB Low Breakdown`) from unconfirmed (`Above ORB`, `Below ORB`) and `Inside ORB`.
   - Computes Time-Adjusted Relative Volume (`RVOL = effective_vol / (avg_20d_vol * session_elapsed_pct)` with elapsed ratio clamped to `[0.05, 1.0]` during open hours and `1.0` when closed, reconciling `effective_vol = max(cum_5m_vol, latest_1d_vol)` when daily bars match the session date).

## Tech Stack & Architecture
- **Backend**: Python 3.11+, FastAPI, Pydantic v2, APScheduler (`Asia/Kolkata` timezone), `httpx`, `yfinance`, `pandas`, `numpy`, SQLite (WAL mode).
- **Frontend**: React 19, TypeScript, Vite 6, Tailwind CSS v4, Apache ECharts, Lightweight Charts, Lucide icons.
- **Data Pipeline**: NSE/BSE daily UDiff F&O Bhavcopy, Cash Security Delivery, Participant OI, and FII/DII Cash archives stored in `backend/data/apexflow.db`, plus 1-year pre-seeded benchmark IV history (`backend/data/iv_history_seed.csv.gz`).

## Local Development Setup

### Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Frontend
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

### Environment Variables
- **Backend (`backend/.env.example`)**:
  - `ENVIRONMENT`: `development` or `production`
  - `ALLOWED_ORIGINS`: Comma-separated allowed CORS origins (default `http://localhost:5173,http://127.0.0.1:5173`)
  - `FRONTEND_URL`: Optional explicit frontend production URL appended to CORS origins
  - `ALLOWED_ORIGIN_REGEX`: Regex for preview domains (default `https://.*\.vercel\.app`)
  - `SYNC_COOLDOWN_SECONDS`: Cooldown in seconds guarding `POST /api/sync` (default `300`)
- **Frontend (`frontend/.env.example`)**:
  - `VITE_API_BASE_URL`: Backend API origin (default `http://127.0.0.1:8000`)
  - `VITE_UMAMI_WEBSITE_ID`: Optional Umami website ID (active only in production builds)
  - `VITE_UMAMI_SCRIPT_URL`: Optional Umami script URL (default `https://cloud.umami.is/script.js`)

## Deployment (Render + Vercel)
- **Backend (Render)**: Configured via root `render.yaml` (`rootDir: backend`, Python 3.11, health check `/api/health`). On an empty disk, FastAPI starts immediately, exposes `db_ready: false, syncing: true` on `/api/health`, and populates SQLite in a background daemon thread without blocking startup. Scheduled daily sync runs at `19:00 IST` (`Mon-Fri`).
- **Frontend (Vercel)**: Configured via `frontend/vercel.json` with SPA fallback rewrites (`/(.*) -> /index.html`). Set `VITE_API_BASE_URL` (and optional `VITE_UMAMI_WEBSITE_ID`) in Vercel project settings.
