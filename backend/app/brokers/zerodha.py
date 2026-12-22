"""Modular Zerodha Kite Connect adapter for Indian NSE equities."""

from __future__ import annotations

import csv
import io
import os
from typing import List

from ..config import MarketCode
from ..models import BrokerConfigPayload, BrokerLinks, BrokerStatusItem, StockAnalysis
from .base import BrokerConnector


class ZerodhaKiteConnector(BrokerConnector):
    broker_id = "zerodha"
    name = "Zerodha Kite (India NSE)"
    supported_markets: List[MarketCode] = ["IN"]

    def __init__(self, config: BrokerConfigPayload):
        self.config = config

    def to_broker_symbol(self, yf_symbol: str, market: MarketCode = "IN") -> str:
        clean = yf_symbol.upper().strip()
        if clean.endswith(".NS"):
            return f"NSE:{clean[:-3]}"
        if clean.endswith(".BO"):
            return f"BSE:{clean[:-3]}"
        return f"NSE:{clean}"

    def build_links(self, yf_symbol: str, market: MarketCode = "IN") -> BrokerLinks:
        broker_sym = self.to_broker_symbol(yf_symbol, market)
        nse_code = yf_symbol.upper().replace(".NS", "").replace(".BO", "")
        return BrokerLinks(
            broker_id=self.broker_id,
            broker_name="Zerodha Kite",
            broker_symbol=broker_sym,
            primary_url=f"https://kite.zerodha.com/",
            chart_url=f"https://www.tradingview.com/chart/?symbol=NSE:{nse_code}",
            research_url=f"https://www.screener.in/company/{nse_code}/consolidated/",
        )

    def export_watchlist_csv(self, stocks: List[StockAnalysis]) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Kite_Instrument",
                "NSE_Symbol",
                "Name",
                "Cap_Tier",
                "Stage",
                "Score",
                "Price_INR",
                "Breakout_Pivot",
                "Stop_Loss",
                "Target_1",
                "Target_2",
                "RVOL",
                "RS_Rating",
            ]
        )
        for s in stocks:
            if s.market != "IN":
                continue
            nse_code = s.symbol.replace(".NS", "").replace(".BO", "")
            writer.writerow(
                [
                    self.to_broker_symbol(s.symbol, "IN"),
                    nse_code,
                    s.name,
                    s.cap_tier,
                    s.stage_label,
                    s.score.total,
                    s.price,
                    s.trade_plan.breakout_pivot,
                    s.trade_plan.stop_loss,
                    s.trade_plan.target_1,
                    s.trade_plan.target_2,
                    s.technicals.rvol,
                    s.relative_strength.rs_rating,
                ]
            )
        return buf.getvalue()

    def check_status(self) -> BrokerStatusItem:
        setup_steps = [
            "Create a Kite Connect app at developers.kite.trade to obtain KITE_API_KEY and KITE_API_SECRET.",
            "Install `pip install kiteconnect` in the backend virtualenv.",
            "Set KITE_API_KEY and daily KITE_ACCESS_TOKEN as environment variables before starting the backend.",
            "Until Kite Connect is enabled, Meridian runs in Deep-Link + Screener.in + CSV Export mode with Yahoo Finance NSE data.",
        ]
        if not self.config.zerodha_enabled:
            return BrokerStatusItem(
                broker_id=self.broker_id,
                name=self.name,
                markets=self.supported_markets,
                mode="DEEP_LINK_AND_CSV",
                connected=True,
                details="Active in Kite / TradingView / Screener.in Deep-Link & CSV mode (NSE). Kite Connect API is optional.",
                setup_steps=setup_steps,
                sdk_package="kiteconnect",
            )

        has_key = bool(os.getenv("KITE_API_KEY")) and bool(os.getenv("KITE_ACCESS_TOKEN"))
        if has_key:
            return BrokerStatusItem(
                broker_id=self.broker_id,
                name=self.name,
                markets=self.supported_markets,
                mode="LIVE_API_CONNECTED",
                connected=True,
                details="Kite Connect environment credentials detected and ready for live NSE quotes/orders.",
                setup_steps=setup_steps,
                sdk_package="kiteconnect",
            )
        return BrokerStatusItem(
            broker_id=self.broker_id,
            name=self.name,
            markets=self.supported_markets,
            mode="API_DISCONNECTED",
            connected=False,
            details="KITE_API_KEY / KITE_ACCESS_TOKEN env vars not set. Falling back to Yahoo Finance NSE + Deep-Links.",
            setup_steps=setup_steps,
            sdk_package="kiteconnect",
        )
