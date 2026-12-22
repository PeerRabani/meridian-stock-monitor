import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from './api';
import TopBar from './components/TopBar';
import FilterToolbar from './components/FilterToolbar';
import ScreenerTable from './components/ScreenerTable';
import StockDetailPanel from './components/StockDetailPanel';
import BrokerHub from './components/BrokerHub';

export default function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem('meridian_theme') || 'light');
  const [activeTab, setActiveTab] = useState('scanner');
  const [market, setMarket] = useState('ALL');
  const [capTier, setCapTier] = useState('ALL');
  const [setupFilter, setSetupFilter] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');

  const [stocks, setStocks] = useState([]);
  const [benchmarks, setBenchmarks] = useState([]);
  const [lastRefreshed, setLastRefreshed] = useState(null);
  const [brokerConfig, setBrokerConfig] = useState(null);

  const [selectedSymbol, setSelectedSymbol] = useState(null);
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [addingTicker, setAddingTicker] = useState(false);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('meridian_theme', theme);
  }, [theme]);

  const loadStockDetail = useCallback(async (symbol) => {
    if (!symbol) return;
    setSelectedSymbol(symbol);
    setDetailLoading(true);
    try {
      const detail = await api.getStockDetail(symbol);
      setSelectedDetail(detail);
    } catch {
      setSelectedDetail(null);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const loadScreener = useCallback(async () => {
    setLoading(true);
    try {
      const [screenerData, cfg] = await Promise.all([api.getScreener(), api.getBrokerConfig()]);
      setStocks(screenerData.stocks || []);
      setBenchmarks(screenerData.benchmarks || []);
      setLastRefreshed(screenerData.last_refreshed || null);
      setBrokerConfig(cfg);
      if (screenerData.stocks?.length > 0) {
        setSelectedSymbol((prev) => {
          const nextSym = prev && screenerData.stocks.some((s) => s.symbol === prev)
            ? prev
            : screenerData.stocks[0].symbol;
          loadStockDetail(nextSym);
          return nextSym;
        });
      }
    } catch (err) {
      setFeedback({ type: 'error', message: `Failed to load screener data: ${err.message}` });
    } finally {
      setLoading(false);
    }
  }, [loadStockDetail]);

  useEffect(() => {
    loadScreener();
  }, [loadScreener]);

  const handleRefresh = async () => {
    setRefreshing(true);
    setFeedback(null);
    try {
      const data = await api.refreshScan(market === 'ALL' ? null : market, false);
      setStocks(data.stocks || []);
      setBenchmarks(data.benchmarks || []);
      setLastRefreshed(data.last_refreshed || null);
      if (selectedSymbol) {
        await loadStockDetail(selectedSymbol);
      }
      setFeedback({
        type: 'success',
        message: `Live scan updated across ${market === 'ALL' ? 'Japan, US, and India' : market} (${data.stocks.length} Large & Mid-Cap equities).`,
      });
    } catch (err) {
      setFeedback({ type: 'error', message: `Refresh failed: ${err.message}` });
    } finally {
      setRefreshing(false);
    }
  };

  const handleAddTicker = async (symbol, marketHint) => {
    setAddingTicker(true);
    setFeedback(null);
    try {
      const added = await api.addTicker(symbol, marketHint);
      const refreshed = await api.getScreener();
      setStocks(refreshed.stocks || []);
      setBenchmarks(refreshed.benchmarks || []);
      setSelectedSymbol(added.symbol);
      setSelectedDetail(added);
      setFeedback({
        type: 'success',
        message: `Added ${added.symbol} (${added.cap_tier} Cap · ${added.fundamentals.market_cap_formatted}) — Score ${added.score.total}/100.`,
      });
      return true;
    } catch (err) {
      setFeedback({ type: 'error', message: err.message });
      return false;
    } finally {
      setAddingTicker(false);
    }
  };

  const handleDeleteCustom = async (symbol) => {
    try {
      await api.deleteCustomTicker(symbol);
      const refreshed = await api.getScreener();
      setStocks(refreshed.stocks || []);
      setBenchmarks(refreshed.benchmarks || []);
      if (selectedSymbol === symbol) {
        const nextSym = refreshed.stocks?.[0]?.symbol || null;
        setSelectedSymbol(nextSym);
        if (nextSym) loadStockDetail(nextSym);
        else setSelectedDetail(null);
      }
      setFeedback({ type: 'success', message: `Removed custom ticker ${symbol}.` });
    } catch (err) {
      setFeedback({ type: 'error', message: err.message });
    }
  };

  const handleToggleWatchlist = async (stock) => {
    const nextVal = !stock.in_watchlist;
    try {
      await api.updateWatchlist({ symbol: stock.symbol, in_watchlist: nextVal });
      setStocks((prev) =>
        prev.map((s) => (s.symbol === stock.symbol ? { ...s, in_watchlist: nextVal } : s))
      );
      setSelectedDetail((prev) =>
        prev && prev.symbol === stock.symbol ? { ...prev, in_watchlist: nextVal } : prev
      );
    } catch (err) {
      setFeedback({ type: 'error', message: err.message });
    }
  };

  const handleSaveNotes = async (symbol, notes) => {
    await api.updateWatchlist({ symbol, in_watchlist: true, notes });
    setStocks((prev) =>
      prev.map((s) => (s.symbol === symbol ? { ...s, in_watchlist: true } : s))
    );
    setSelectedDetail((prev) =>
      prev && prev.symbol === symbol ? { ...prev, in_watchlist: true, notes } : prev
    );
    setFeedback({ type: 'success', message: `Saved trade notes for ${symbol} and pinned to Watchlist.` });
  };

  const watchlistCount = useMemo(() => stocks.filter((s) => s.in_watchlist).length, [stocks]);

  const filteredStocks = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return stocks.filter((s) => {
      if (activeTab === 'watchlist' && !s.in_watchlist) return false;
      if (market !== 'ALL' && s.market !== market) return false;
      if (capTier !== 'ALL' && s.cap_tier !== capTier) return false;

      if (setupFilter === 'BREAKOUT' && s.stage !== 'BREAKOUT_CONFIRMED') return false;
      if (
        setupFilter === 'SQUEEZE' &&
        !(s.technicals.squeeze_on || s.technicals.squeeze_fired || s.technicals.vcp_tightness >= 68)
      ) {
        return false;
      }
      if (setupFilter === 'PRE' && s.stage !== 'PRE_BREAKOUT' && s.stage !== 'SQUEEZE_COIL') {
        return false;
      }
      if (setupFilter === 'RVOL' && s.technicals.rvol < 1.5) return false;
      if (
        setupFilter === 'EARNINGS_SAFE' &&
        (s.fundamentals.earnings_risk === 'IMMINENT' || s.fundamentals.earnings_risk === 'CAUTION')
      ) {
        return false;
      }

      if (q) {
        const hay = `${s.symbol} ${s.name} ${s.sector} ${s.broker.broker_symbol}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [stocks, activeTab, market, capTier, setupFilter, searchQuery]);

  const handleSelectStock = useCallback(
    async (symbol) => {
      await loadStockDetail(symbol);
      if (window.innerWidth < 1240) {
        requestAnimationFrame(() => {
          document.getElementById('stock-detail-panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
      }
    },
    [loadStockDetail]
  );

  return (
    <div className="app-shell">
      <TopBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        watchlistCount={watchlistCount}
        benchmarks={benchmarks}
        selectedMarket={market}
        onSelectMarket={setMarket}
        lastRefreshed={lastRefreshed}
        refreshing={refreshing}
        onRefresh={handleRefresh}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
      />

      <main className="main-content">
        {activeTab === 'brokers' ? (
          <BrokerHub
            benchmarks={benchmarks}
            brokerConfig={brokerConfig}
            onConfigSaved={setBrokerConfig}
          />
        ) : (
          <>
            <FilterToolbar
              market={market}
              onMarketChange={setMarket}
              capTier={capTier}
              onCapTierChange={setCapTier}
              setupFilter={setupFilter}
              onSetupFilterChange={setSetupFilter}
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
              onAddTicker={handleAddTicker}
              addingTicker={addingTicker}
              feedback={feedback}
              onClearFeedback={() => setFeedback(null)}
              watchlistOnly={activeTab === 'watchlist'}
            />

            <div className="workbench">
              <ScreenerTable
                stocks={filteredStocks}
                selectedSymbol={selectedSymbol}
                onSelectStock={handleSelectStock}
                onToggleWatchlist={handleToggleWatchlist}
                loading={loading}
              />

              <StockDetailPanel
                detail={selectedDetail}
                loading={detailLoading}
                brokerConfig={brokerConfig}
                theme={theme}
                onToggleWatchlist={handleToggleWatchlist}
                onSaveNotes={handleSaveNotes}
                onDeleteCustom={handleDeleteCustom}
              />
            </div>
          </>
        )}
      </main>
    </div>
  );
}
