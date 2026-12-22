"""Modular moomoo (Futu OpenD) connector for US and Japan equities."""

from __future__ import annotations

import csv
import io
import socket
from typing import List

from ..config import MarketCode
from ..models import BrokerConfigPayload, BrokerLinks, BrokerStatusItem, StockAnalysis
from .base import BrokerConnector


class MoomooConnector(BrokerConnector):
    broker_id = "moomoo"
    name = "moomoo (US & Japan)"
    supported_markets: List[MarketCode] = ["US", "JP"]

    def __init__(self, config: BrokerConfigPayload):
        self.config = config

    def to_broker_symbol(self, yf_symbol: str, market: MarketCode) -> str:
        clean = yf_symbol.upper().strip()
        if market == "JP":
            code = clean.replace(".T", "")
            # moomoo OpenD uses 5-digit zero-padded JP codes (e.g. JP.07203)
            if code.isdigit() and len(code) == 4:
                return f"JP.0{code}"
            return f"JP.{code}"
        return f"US.{clean}"

    def build_links(self, yf_symbol: str, market: MarketCode) -> BrokerLinks:
        broker_sym = self.to_broker_symbol(yf_symbol, market)
        if market == "JP":
            code = yf_symbol.upper().replace(".T", "")
            # moomoo stock quote URL pattern
            primary = f"https://www.moomoo.com/stock/{code}-JP"
            chart = f"https://www.tradingview.com/chart/?symbol=TSE:{code}"
            research = f"https://kabutan.jp/stock/?code={code}"
        else:
            code = yf_symbol.upper()
            primary = f"https://www.moomoo.com/stock/{code}-US"
            chart = f"https://www.tradingview.com/chart/?symbol={code}"
            research = f"https://finance.yahoo.com/quote/{code}"

        return BrokerLinks(
            broker_id=self.broker_id,
            broker_name="moomoo",
            broker_symbol=broker_sym,
            primary_url=primary,
            chart_url=chart,
            research_url=research,
        )

    def export_watchlist_csv(self, stocks: List[StockAnalysis]) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Moomoo_Symbol",
                "Market",
                "Name",
                "Cap_Tier",
                "Stage",
                "Score",
                "Price",
                "Breakout_Pivot",
                "Stop_Loss",
                "Target_1",
                "Target_2",
                "RVOL",
                "RS_Rating",
            ]
        )
        for s in stocks:
            if s.market not in self.supported_markets:
                continue
            writer.writerow(
                [
                    self.to_broker_symbol(s.symbol, s.market),
                    s.market,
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
            "Download and sign in to moomoo OpenD gateway on your workstation.",
            "Configure OpenD TCP listener (default 127.0.0.1:11111) and enable US + JP quote permissions.",
            "Install `pip install moomoo-api` in the backend virtualenv and enable OpenD in Broker Hub.",
            "Until OpenD is enabled, Meridian runs in Deep-Link + CSV Export mode with Yahoo Finance data.",
        ]
        if not self.config.moomoo_enabled:
            return BrokerStatusItem(
                broker_id=self.broker_id,
                name=self.name,
                markets=self.supported_markets,
                mode="DEEP_LINK_AND_CSV",
                connected=True,
                details="Active in Deep-Link & Watchlist CSV mode (US + JP). OpenD live gateway is optional.",
                setup_steps=setup_steps,
                sdk_package="moomoo-api",
            )

        # Probe OpenD TCP socket safely with short timeout
        try:
            with socket.create_connection(
                (self.config.moomoo_host, int(self.config.moomoo_port)), timeout=1.5
            ):
                return BrokerStatusItem(
                    broker_id=self.broker_id,
                    name=self.name,
                    markets=self.supported_markets,
                    mode="LIVE_API_CONNECTED",
                    connected=True,
                    details=f"moomoo OpenD reachable at {self.config.moomoo_host}:{self.config.moomoo_port}.",
                    setup_steps=setup_steps,
                    sdk_package="moomoo-api",
                )
        except OSError:
            return BrokerStatusItem(
                broker_id=self.broker_id,
                name=self.name,
                markets=self.supported_markets,
                mode="API_DISCONNECTED",
                connected=False,
                details=f"OpenD not reachable at {self.config.moomoo_host}:{self.config.moomoo_port}. Falling back to Yahoo Finance + Deep-Links.",
                setup_steps=setup_steps,
                sdk_package="moomoo-api",
            )
