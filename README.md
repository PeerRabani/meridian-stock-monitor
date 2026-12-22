# Meridian — Tri-Market Stock Breakout & Swing Monitor (JP · US · IN)

Large & Mid-Cap stock breakout monitor, technical momentum/squeeze engine, and short-term fundamental quality workstation built for **Japan & US (moomoo)** and **India (Zerodha Kite)**. Small caps are strictly excluded across all three markets.

## Market-Cap Eligibility Gates
- **Japan (TSE Prime · moomoo):** Large `≥ ¥1T`, Mid `¥200B – ¥1T` (Excludes `< ¥200B`, 100-share board lots)
- **US (NYSE / NASDAQ · moomoo):** Large `≥ $10B`, Mid `$2B – $10B` (Excludes `< $2B`)
- **India (NSE · Zerodha Kite):** Large `≥ ₹50,000 Cr`, Mid `₹15,000 Cr – ₹50,000 Cr` (Excludes `< ₹15,000 Cr`)

## Deploy for Free on Render.com (Mobile + Desktop HTTPS)

1. Push this repository to GitHub (public or private).
2. Sign in to [Render.com](https://dashboard.render.com) (free account, no credit card required).
3. Click **New + → Blueprint**, select this GitHub repository, and click **Apply** (`render.yaml` automatically configures the free Docker web service).
4. Once live (~2–3 minutes), open your `https://meridian-stock-monitor.onrender.com` URL on both desktop and mobile!

> **Note on Render Free Tier:** Free instances spin down after 15 minutes of inactivity and take ~30–45 seconds to wake on the first request. Watchlist/notes live in `/tmp/meridian.db` on ephemeral disk; use **Broker Hub → Export CSV** anytime to save watchlists to moomoo or Zerodha.

## Run Locally

```bash
# 1. Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 2. Frontend (separate terminal)
cd frontend
npm install
npm run dev
```
