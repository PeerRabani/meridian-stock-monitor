"""Abstract broker connector base class for pluggable execution & live quotes."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

from ..config import MarketCode
from ..models import BrokerLinks, BrokerStatusItem, StockAnalysis


class BrokerConnector(ABC):
    broker_id: str
    name: str
    supported_markets: List[MarketCode]

    @abstractmethod
    def to_broker_symbol(self, yf_symbol: str, market: MarketCode) -> str:
        """Convert Yahoo Finance symbol to native broker ticker."""

    @abstractmethod
    def build_links(self, yf_symbol: str, market: MarketCode) -> BrokerLinks:
        """Return direct web/chart/research deep links for the broker."""

    @abstractmethod
    def export_watchlist_csv(self, stocks: List[StockAnalysis]) -> str:
        """Export filtered stocks to a broker-compatible CSV watchlist."""

    @abstractmethod
    def check_status(self) -> BrokerStatusItem:
        """Check live gateway/API availability without leaking credentials."""
