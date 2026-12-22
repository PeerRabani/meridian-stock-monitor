import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from './api';
import TopBar from './components/TopBar';
import FilterToolbar from './components/FilterToolbar';
import ScreenerTable from './components/ScreenerTable';
import StockDetailPanel from './components/StockDetailPanel';
import SectorOverview from './components/SectorOverview';
import BrokerHub from './components/BrokerHub';
import AuthModal from './components/AuthModal';
import TradeJournal from './components/TradeJournal';
import DevAnalyticsPanel from './components/DevAnalyticsPanel';

export default function App() {
  // Default to Dark Ink theme; users can switch anytime via the TopBar Dark/Light button
  const [theme, setTheme] = useState(() => localStorage.getItem('meridian_theme') || 'dark');
  const [activeTab, setActiveTab] = useState('scanner');
  const [market, setMarket] = useState('ALL');
  const [capTier, setCapTier] = useState('LARGE_MID'); // LARGE_MID | ALL | LARGE | MID | SMALL
  const [setupFilter, setSetupFilter] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');

  // User account, encrypted Google Drive vault & individual trades
  const [user, setUser] = useState(null);
  const [vaultInfo, setVaultInfo] = useState({ storage_mode: 'local_ephemeral_encrypted', drive_connected: false });
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authModalMode, setAuthModalMode] = useState('login');
  const [tradeData, setTradeData] = useState(null);
  const [tradesLoading, setTradesLoading] = useState(false);
  const [tradePrefill, setTradePrefill] = useState(null);

  const [stocks, setStocks] = useState([]);
  const [benchmarks, setBenchmarks] = useState([]);
  const [sectorData, setSectorData] = useState(null);
  const [directoryStats, setDirectoryStats] = useState(null);
  const [lastRefreshed, setLastRefreshed] = useState(null);
  const [brokerConfig, setBrokerConfig] = useState(null);

  const [selectedSymbol, setSelectedSymbol] = useState(null);
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sectorsLoading, setSectorsLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [addingTicker, setAddingTicker] = useState(false);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('meridian_theme', theme);
  }, [theme]);

  const applyUserCustomizations = useCallback((profile) => {
    const c = profile?.customizations;
    if (!c) return;
    if (c.theme === 'dark' || c.theme === 'light') setTheme(c.theme);
    if (c.default_market) setMarket(c.default_market);
    if (c.default_cap_tier) setCapTier(c.default_cap_tier);
    if (c.default_setup_filter) setSetupFilter(c.default_setup_filter);
  }, []);

  const loadTrades = useCallback(async () => {
    setTradesLoading(true);
    try {
      const data = await api.getTrades();
      setTradeData(data);
    } catch {
      setTradeData(null);
    } finally {
      setTradesLoading(false);
    }
  }, []);

  const loadSession = useCallback(async () => {
    try {
      const session = await api.getMe();
      setVaultInfo({
        storage_mode: session.storage_mode,
        drive_connected: Boolean(session.drive_connected),
      });
      if (session.authenticated && session.user) {
        setUser(session.user);
        applyUserCustomizations(session.user);
        loadTrades();
      } else {
        setUser(null);
        setTradeData(null);
      }
    } catch {
      // keep guest mode cleanly
    }
  }, [applyUserCustomizations, loadTrades]);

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

  const loadSectors = useCallback(async () => {
    setSectorsLoading(true);
    try {
      const [data, stats] = await Promise.all([
        api.getSectors(),
        api.getDirectoryStats().catch(() => null),
      ]);
      setSectorData(data);
      if (stats) setDirectoryStats(stats);
    } catch {
      // ignore; retried on tab open
    } finally {
      setSectorsLoading(false);
    }
  }, []);

  const loadScreener = useCallback(async () => {
    setLoading(true);
    try {
      const [screenerData, cfg, sectors, stats] = await Promise.all([
        api.getScreener({ include_small_caps: true }),
        api.getBrokerConfig(),
        api.getSectors().catch(() => null),
        api.getDirectoryStats().catch(() => null),
      ]);
      setStocks(screenerData.stocks || []);
      setBenchmarks(screenerData.benchmarks || []);
      setLastRefreshed(screenerData.last_refreshed || null);
      setBrokerConfig(cfg);
      if (sectors) setSectorData(sectors);
      if (stats) setDirectoryStats(stats);

      const defaultVisible = (screenerData.stocks || []).filter((s) => s.cap_tier !== 'SMALL');
      const firstPick = defaultVisible[0] || screenerData.stocks?.[0];
      if (firstPick) {
        setSelectedSymbol((prev) => {
          const nextSym =
            prev && screenerData.stocks.some((s) => s.symbol === prev) ? prev : firstPick.symbol;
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
    loadSession();
    loadScreener();
  }, [loadSession, loadScreener]);

  useEffect(() => {
    if (activeTab === 'sectors' && !sectorData && !sectorsLoading) {
      loadSectors();
    }
    if (activeTab === 'trades' && user && !tradeData && !tradesLoading) {
      loadTrades();
    }
  }, [activeTab, sectorData, sectorsLoading, loadSectors, user, tradeData, tradesLoading, loadTrades]);

  const handleOpenAuth = (mode = 'login') => {
    setAuthModalMode(mode === 'account' ? 'login' : mode);
    setAuthModalOpen(true);
  };

  const handleAuthSuccess = (profile) => {
    setUser(profile);
    setVaultInfo({
      storage_mode: profile.storage_mode,
      drive_connected: Boolean(profile.drive_connected),
    });
    applyUserCustomizations(profile);
    loadTrades();
    setFeedback({
      type: 'success',
      message: `Signed in as ${profile.username}. Encrypted vault ${profile.drive_connected ? '(Google Drive)' : '(Local)'} synced.`,
    });
    if (tradePrefill) {
      setActiveTab('trades');
    }
  };

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    setUser(null);
    setTradeData(null);
    if (activeTab === 'dev') setActiveTab('scanner');
    setFeedback({ type: 'success', message: 'Signed out cleanly. Guest browsing mode active.' });
  };

  const handleSaveCustomizations = async (patch) => {
    const updated = await api.saveCustomizations(patch);
    setUser(updated);
    applyUserCustomizations(updated);
    return updated;
  };

  const handleToggleTheme = () => {
    const nextTheme = theme === 'dark' ? 'light' : 'dark';
    setTheme(nextTheme);
    if (user) {
      api.saveCustomizations({ theme: nextTheme }).then(setUser).catch(() => {});
    }
  };

  const handleRefresh = async () => {
    setRefreshing(true);
    setFeedback(null);
    const apiMarket = market === 'ALL' ? null : market === 'NASDAQ' ? 'US' : market;
    try {
      const data = await api.refreshScan(apiMarket, false);
      setStocks(data.stocks || []);
      setBenchmarks(data.benchmarks || []);
      setLastRefreshed(data.last_refreshed || null);
      await loadSectors();
      if (user) await loadTrades();
      if (selectedSymbol) {
        await loadStockDetail(selectedSymbol);
      }
      setFeedback({
        type: 'success',
        message: `Live scan & sector flows updated across ${market === 'ALL' ? 'Japan, US (NYSE/NASDAQ), and India' : market} (${data.stocks.length} equities).`,
      });
    } catch (err) {
      setFeedback({ type: 'error', message: `Refresh failed: ${err.message}` });
    } finally {
      setRefreshing(false);
    }
  };

  const handleAddTicker = async (symbol, marketHint, allowSmallCap = true) => {
    setAddingTicker(true);
    setFeedback(null);
    try {
      const added = await api.addTicker(symbol, marketHint, allowSmallCap);
      const [refreshed, sectors, stats] = await Promise.all([
        api.getScreener({ include_small_caps: true }),
        api.getSectors().catch(() => null),
        api.getDirectoryStats().catch(() => null),
      ]);
      setStocks(refreshed.stocks || []);
      setBenchmarks(refreshed.benchmarks || []);
      if (sectors) setSectorData(sectors);
      if (stats) setDirectoryStats(stats);
      if (added.cap_tier === 'SMALL' && capTier === 'LARGE_MID') {
        setCapTier('ALL');
      }
      setSelectedSymbol(added.symbol);
      setSelectedDetail(added);
      setFeedback({
        type: 'success',
        message: `Scanned ${added.symbol} (${added.cap_tier} Cap · ${added.sector} · ${added.fundamentals.market_cap_formatted}) — Score ${added.score.total}/100.`,
      });
      return true;
    } catch (err) {
      setFeedback({ type: 'error', message: err.message });
      return false;
    } finally {
      setAddingTicker(false);
    }
  };

  const handleSectorBatchScanned = useCallback(async () => {
    const [refreshed, sectors, stats] = await Promise.all([
      api.getScreener({ include_small_caps: true }),
      api.getSectors(),
      api.getDirectoryStats(),
    ]);
    setStocks(refreshed.stocks || []);
    setBenchmarks(refreshed.benchmarks || []);
    setSectorData(sectors);
    setDirectoryStats(stats);
  }, []);

  const handleScanSingleFromSector = useCallback(
    async (symbol, mkt, stockCapTier) => {
      const ok = await handleAddTicker(symbol, mkt, true);
      if (ok) {
        if (stockCapTier === 'SMALL' && capTier === 'LARGE_MID') setCapTier('ALL');
        setActiveTab('scanner');
        requestAnimationFrame(() => {
          if (window.innerWidth < 1240) {
            document.getElementById('stock-detail-panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
          } else {
            window.scrollTo({ top: 0, behavior: 'smooth' });
          }
        });
      }
    },
    [capTier]
  );

  const handleSyncPublicUniverse = useCallback(async () => {
    const stats = await api.syncPublicUniverse();
    setDirectoryStats(stats);
    return stats;
  }, []);

  const handleDeleteCustom = async (symbol) => {
    try {
      await api.deleteCustomTicker(symbol);
      const refreshed = await api.getScreener({ include_small_caps: true });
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

  // Overlay per-user watchlist & notes when signed in
  const userWatchlistSet = useMemo(
    () => (user ? new Set(user.customizations?.watchlist || []) : null),
    [user]
  );

  const effectiveStocks = useMemo(() => {
    if (!userWatchlistSet) return stocks;
    return stocks.map((s) => ({
      ...s,
      in_watchlist: userWatchlistSet.has(s.symbol),
    }));
  }, [stocks, userWatchlistSet]);

  const effectiveDetail = useMemo(() => {
    if (!selectedDetail) return null;
    if (!user) return selectedDetail;
    const userNote = user.customizations?.stock_notes?.[selectedDetail.symbol] ?? '';
    return {
      ...selectedDetail,
      in_watchlist: userWatchlistSet?.has(selectedDetail.symbol) ?? false,
      notes: userNote,
    };
  }, [selectedDetail, user, userWatchlistSet]);

  const handleToggleWatchlist = async (stock) => {
    const nextVal = !stock.in_watchlist;
    try {
      if (user) {
        const updated = await api.saveUserWatchlist({ symbol: stock.symbol, in_watchlist: nextVal });
        setUser(updated);
      } else {
        await api.updateWatchlist({ symbol: stock.symbol, in_watchlist: nextVal });
        setStocks((prev) =>
          prev.map((s) => (s.symbol === stock.symbol ? { ...s, in_watchlist: nextVal } : s))
        );
        setSelectedDetail((prev) =>
          prev && prev.symbol === stock.symbol ? { ...prev, in_watchlist: nextVal } : prev
        );
      }
    } catch (err) {
      setFeedback({ type: 'error', message: err.message });
    }
  };

  const handleSaveNotes = async (symbol, notes) => {
    if (user) {
      const updated = await api.saveUserWatchlist({ symbol, in_watchlist: true, notes });
      setUser(updated);
      setFeedback({ type: 'success', message: `Encrypted & saved trade notes for ${symbol} to your personal vault.` });
    } else {
      await api.updateWatchlist({ symbol, in_watchlist: true, notes });
      setStocks((prev) =>
        prev.map((s) => (s.symbol === symbol ? { ...s, in_watchlist: true } : s))
      );
      setSelectedDetail((prev) =>
        prev && prev.symbol === symbol ? { ...prev, in_watchlist: true, notes } : prev
      );
      setFeedback({ type: 'success', message: `Saved trade notes for ${symbol} and pinned to Watchlist.` });
    }
  };

  const handleQuickTrade = (prefillData) => {
    setTradePrefill(prefillData);
    if (!user) {
      setAuthModalMode('login');
      setAuthModalOpen(true);
      return;
    }
    setActiveTab('trades');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const watchlistCount = useMemo(
    () => effectiveStocks.filter((s) => s.in_watchlist).length,
    [effectiveStocks]
  );

  const filteredStocks = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return effectiveStocks.filter((s) => {
      if (activeTab === 'watchlist' && !s.in_watchlist) return false;
      if (market === 'NASDAQ') {
        if (s.market !== 'US' || s.exchange !== 'NASDAQ') return false;
      } else if (market !== 'ALL' && s.market !== market) {
        return false;
      }

      if (capTier === 'LARGE_MID' && s.cap_tier === 'SMALL') return false;
      if (capTier === 'LARGE' && s.cap_tier !== 'LARGE') return false;
      if (capTier === 'MID' && s.cap_tier !== 'MID') return false;
      if (capTier === 'SMALL' && s.cap_tier !== 'SMALL') return false;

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
  }, [effectiveStocks, activeTab, market, capTier, setupFilter, searchQuery]);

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

  const handleJumpToStockFromSector = useCallback(
    async (symbol, stockCapTier) => {
      if (stockCapTier === 'SMALL' && capTier === 'LARGE_MID') {
        setCapTier('ALL');
      }
      setActiveTab('scanner');
      await loadStockDetail(symbol);
      requestAnimationFrame(() => {
        if (window.innerWidth < 1240) {
          document.getElementById('stock-detail-panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        } else {
          window.scrollTo({ top: 0, behavior: 'smooth' });
        }
      });
    },
    [capTier, loadStockDetail]
  );

  return (
    <div className="app-shell">
      <TopBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        watchlistCount={watchlistCount}
        openTradesCount={tradeData?.open_positions ?? 0}
        benchmarks={benchmarks}
        selectedMarket={market}
        onSelectMarket={setMarket}
        lastRefreshed={lastRefreshed}
        refreshing={refreshing}
        onRefresh={handleRefresh}
        theme={theme}
        onToggleTheme={handleToggleTheme}
        user={user}
        onOpenAuth={handleOpenAuth}
      />

      <main className="main-content">
        {activeTab === 'dev' && user?.is_admin ? (
          <DevAnalyticsPanel />
        ) : activeTab === 'trades' ? (
          <TradeJournal
            user={user}
            tradeData={tradeData}
            loading={tradesLoading}
            prefill={tradePrefill}
            onClearPrefill={() => setTradePrefill(null)}
            onRefreshTrades={loadTrades}
            onOpenAuth={handleOpenAuth}
            onJumpToStock={(sym) => handleJumpToStockFromSector(sym, 'ALL')}
          />
        ) : activeTab === 'brokers' ? (
          <BrokerHub
            benchmarks={benchmarks}
            brokerConfig={brokerConfig}
            onConfigSaved={setBrokerConfig}
          />
        ) : activeTab === 'sectors' ? (
          <SectorOverview
            sectorData={sectorData}
            directoryStats={directoryStats}
            loading={sectorsLoading}
            selectedMarket={market}
            onMarketChange={setMarket}
            theme={theme}
            onJumpToStock={handleJumpToStockFromSector}
            onScanSingleStock={handleScanSingleFromSector}
            onSectorBatchScanned={handleSectorBatchScanned}
            onSyncPublicUniverse={handleSyncPublicUniverse}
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
              directoryStats={directoryStats}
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
                detail={effectiveDetail}
                loading={detailLoading}
                brokerConfig={brokerConfig}
                userCustomizations={user?.customizations || null}
                theme={theme}
                onToggleWatchlist={handleToggleWatchlist}
                onSaveNotes={handleSaveNotes}
                onDeleteCustom={handleDeleteCustom}
                onQuickTrade={handleQuickTrade}
              />
            </div>
          </>
        )}
      </main>

      <AuthModal
        open={authModalOpen}
        initialMode={authModalMode}
        user={user}
        vaultInfo={vaultInfo}
        onClose={() => setAuthModalOpen(false)}
        onAuthSuccess={handleAuthSuccess}
        onLogout={handleLogout}
        onSaveCustomizations={handleSaveCustomizations}
      />
    </div>
  );
}
