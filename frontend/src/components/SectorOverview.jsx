import { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowRight, BarChart3, RefreshCw, Search, Zap, Database } from 'lucide-react';
import { api } from '../api';
import SectorFlowChart from './SectorFlowChart';
import { formatPrice, formatSignedPct } from '../utils/format';

function formatFlowLocal(market, value, signed = true) {
  const abs = Math.abs(value || 0);
  const sign = signed ? (value > 0 ? '+' : value < 0 ? '-' : '') : '';
  if (market === 'US') {
    if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(2)}B`;
    if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(0)}M`;
    return `${sign}$${Math.round(abs).toLocaleString()}`;
  }
  if (market === 'JP') {
    if (abs >= 1e12) return `${sign}¥${(abs / 1e12).toFixed(2)}T`;
    if (abs >= 1e9) return `${sign}¥${(abs / 1e9).toFixed(1)}B`;
    return `${sign}¥${(abs / 1e6).toFixed(0)}M`;
  }
  const cr = abs / 1e7;
  if (cr >= 1000) return `${sign}₹${Math.round(cr).toLocaleString()} Cr`;
  return `${sign}₹${cr.toFixed(1)} Cr`;
}

function MiniFlowSparkline({ history }) {
  if (!history || history.length < 3) return null;
  const pts = history.slice(-20);
  const base = pts[0].cumulative_flow - pts[0].net_flow;
  const vals = pts.map((p) => p.cumulative_flow - base);
  const min = Math.min(...vals, 0);
  const max = Math.max(...vals, 0);
  const span = Math.max(max - min, 1);
  const w = 112;
  const h = 30;

  const d = vals
    .map((v, i) => {
      const x = (i / (vals.length - 1)) * w;
      const y = h - ((v - min) / span) * (h - 4) - 2;
      return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');

  const isUp = vals[vals.length - 1] >= 0;
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden="true">
      <path
        d={d}
        fill="none"
        stroke={isUp ? 'var(--bull-text)' : 'var(--bear-text)'}
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function SectorOverview({
  sectorData,
  directoryStats,
  loading,
  selectedMarket,
  onMarketChange,
  theme,
  onJumpToStock,
  onScanSingleStock,
  onSectorBatchScanned,
  onSyncPublicUniverse,
}) {
  const [selectedSectorId, setSelectedSectorId] = useState(null);
  const [dirItems, setDirItems] = useState([]);
  const [dirTotal, setDirTotal] = useState(0);
  const [dirLimit, setDirLimit] = useState(50);
  const [dirSearch, setDirSearch] = useState('');
  const [dirCap, setDirCap] = useState('ALL');
  const [dirLoading, setDirLoading] = useState(false);
  const [batchScanning, setBatchScanning] = useState(false);
  const [scanningSymbol, setScanningSymbol] = useState(null);
  const [syncingDir, setSyncingDir] = useState(false);
  const [sectorNotice, setSectorNotice] = useState('');

  const effectiveMarket = selectedMarket === 'NASDAQ' ? 'US' : selectedMarket;

  const visibleSectors = useMemo(() => {
    const all = sectorData?.sectors || [];
    if (effectiveMarket === 'ALL') return all;
    return all.filter((s) => s.market === effectiveMarket);
  }, [sectorData, effectiveMarket]);

  useEffect(() => {
    if (!visibleSectors.length) {
      setSelectedSectorId(null);
      return;
    }
    if (!visibleSectors.some((s) => s.sector_id === selectedSectorId)) {
      setSelectedSectorId(visibleSectors[0].sector_id);
      setDirLimit(50);
      setDirSearch('');
    }
  }, [visibleSectors, selectedSectorId]);

  const activeSector = useMemo(
    () => visibleSectors.find((s) => s.sector_id === selectedSectorId) || visibleSectors[0] || null,
    [visibleSectors, selectedSectorId]
  );

  const loadSectorDirectory = useCallback(async () => {
    if (!activeSector?.sector_id) return;
    setDirLoading(true);
    try {
      const res = await api.getSectorDirectory(activeSector.sector_id, {
        q: dirSearch,
        capTier: dirCap,
        limit: dirLimit,
      });
      setDirItems(res.items || []);
      setDirTotal(res.total_matching || 0);
    } catch {
      setDirItems([]);
      setDirTotal(0);
    } finally {
      setDirLoading(false);
    }
  }, [activeSector?.sector_id, dirSearch, dirCap, dirLimit]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadSectorDirectory();
    }, 120);
    return () => clearTimeout(timer);
  }, [loadSectorDirectory]);

  const handleSelectSector = (sectorId) => {
    setSelectedSectorId(sectorId);
    setDirLimit(50);
    setDirSearch('');
    setSectorNotice('');
    if (window.innerWidth < 1240) {
      requestAnimationFrame(() => {
        document.getElementById('sector-detail-panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  };

  const handleBatchScan = async () => {
    if (!activeSector) return;
    setBatchScanning(true);
    setSectorNotice('');
    try {
      const res = await api.scanSectorBatch(activeSector.sector_id, 25);
      await onSectorBatchScanned();
      await loadSectorDirectory();
      setSectorNotice(
        res.newly_scanned > 0
          ? `Scanned ${res.newly_scanned} more stocks in ${activeSector.sector} (${res.total_scanned_in_sector} / ${res.total_directory_in_sector} live) and updated daily inflow/outflow chart.`
          : `All available stocks in ${activeSector.sector} are already scanned.`
      );
    } catch (err) {
      setSectorNotice(`Batch scan error: ${err.message}`);
    } finally {
      setBatchScanning(false);
    }
  };

  const handleScanOne = async (item) => {
    setScanningSymbol(item.symbol);
    try {
      await onScanSingleStock(item.symbol, item.market, item.cap_tier || item.default_cap_tier);
    } finally {
      setScanningSymbol(null);
    }
  };

  const handleSyncExchangeLists = async () => {
    setSyncingDir(true);
    setSectorNotice('');
    try {
      const stats = await onSyncPublicUniverse();
      setSectorNotice(
        `Synced ${stats.total.toLocaleString()} public stocks (JP: ${stats.by_market?.JP?.toLocaleString() || 0}, US: ${stats.by_market?.US?.toLocaleString() || 0}, IN: ${stats.by_market?.IN?.toLocaleString() || 0}).`
      );
      await loadSectorDirectory();
    } catch (err) {
      setSectorNotice(`Sync failed: ${err.message}`);
    } finally {
      setSyncingDir(false);
    }
  };

  if (loading && !sectorData) {
    return (
      <section className="table-card">
        <div className="empty-state">
          Calculating daily historical investment inflows &amp; outflows across all Japan, US, and India sectors...
        </div>
      </section>
    );
  }

  const rollups = sectorData?.markets || [];
  const remainingUnscanned = activeSector
    ? Math.max(0, (activeSector.total_directory_count || activeSector.stock_count) - activeSector.stock_count)
    : 0;

  return (
    <div className="sector-page">
      {/* Market-Level Money Flow Rollups */}
      <section className="market-rollup-grid" aria-label="Market-level investment flow overview">
        {rollups.map((m) => {
          const isSelected = effectiveMarket === m.market;
          const n5Cls = m.net_flow_5d >= 0 ? 'pos' : 'neg';
          const tdCls = m.today_net_flow >= 0 ? 'pos' : 'neg';
          const dirCnt = directoryStats?.by_market?.[m.market];
          return (
            <button
              key={m.market}
              id={`sector-mkt-card-${m.market}`}
              type="button"
              className={`rollup-card ${isSelected ? 'active' : ''}`}
              onClick={() => onMarketChange(isSelected ? 'ALL' : m.market)}
            >
              <div className="rollup-top">
                <div>
                  <div className="rollup-title">
                    <span>{m.market_name}</span>
                    <span className="tag tag-market">{m.broker_name}</span>
                  </div>
                  <div className="detail-subtitle mono">
                    {dirCnt ? `${dirCnt.toLocaleString()} public stocks indexed` : 'Click to filter sectors'}
                  </div>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <div className={`mono ${n5Cls}`} style={{ fontSize: 15, fontWeight: 700 }}>
                    {m.net_flow_5d_fmt}
                  </div>
                  <div className="mono muted" style={{ fontSize: 11 }}>
                    5D Net · 1D <span className={tdCls}>{m.today_net_flow_fmt}</span>
                  </div>
                </div>
              </div>
              <p className="rollup-summary">{m.market_summary}</p>
              <div className="rollup-foot mono">
                <span className="pos">▲ Leader: {m.top_inflow_sector}</span>
                <span className="neg">▼ Laggard: {m.top_outflow_sector}</span>
              </div>
            </button>
          );
        })}
      </section>

      {/* Market filter pills & public directory sync */}
      <div className="toolbar-card" style={{ marginBottom: 4 }}>
        <div className="toolbar-row">
          <div className="filter-group">
            {[
              { id: 'ALL', label: `All Markets (${sectorData?.sectors?.length || 0} Sectors)` },
              { id: 'JP', label: 'Japan JPX Sectors (JPY)' },
              { id: 'US', label: 'US GICS Sectors (USD)' },
              { id: 'IN', label: 'India NSE Sectors (INR)' },
            ].map((opt) => (
              <button
                key={opt.id}
                id={`sector-filter-${opt.id}`}
                type="button"
                className={`chip ${effectiveMarket === opt.id ? 'active' : ''}`}
                onClick={() => onMarketChange(opt.id)}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="search-add-group">
            {directoryStats && (
              <span className="table-sub mono">
                <Database size={12} style={{ marginRight: 4, verticalAlign: '-2px' }} />
                {directoryStats.total.toLocaleString()} public stocks · {directoryStats.scanned_count} live scanned
              </span>
            )}
            <button
              id="btn-sync-public-dir"
              type="button"
              className="btn btn-sm"
              onClick={handleSyncExchangeLists}
              disabled={syncingDir}
            >
              <RefreshCw size={12} className={syncingDir ? 'spin' : ''} />
              {syncingDir ? 'Syncing Exchanges...' : 'Sync Exchange Lists'}
            </button>
          </div>
        </div>
      </div>

      {/* Main Split: Sector Cards Grid (left) + Deep-Dive Flow Chart & Full Sector Directory (right) */}
      <div className="sector-workbench">
        <section className="sector-grid" aria-label="Sector money flow cards">
          {visibleSectors.map((sec) => {
            const isSel = activeSector?.sector_id === sec.sector_id;
            const regimeCls =
              sec.flow_regime === 'STRONG_INFLOW' || sec.flow_regime === 'ACCUMULATION'
                ? 'stage-BREAKOUT_CONFIRMED'
                : sec.flow_regime === 'HEAVY_OUTFLOW' || sec.flow_regime === 'DISTRIBUTION'
                  ? 'stage-EXTENDED'
                  : 'stage-NEUTRAL';

            return (
              <button
                key={sec.sector_id}
                id={`sector-card-${sec.sector_id}`}
                type="button"
                className={`sector-card ${isSel ? 'selected' : ''}`}
                onClick={() => handleSelectSector(sec.sector_id)}
              >
                <div className="sector-card-head">
                  <div>
                    <div className="stock-sym-row">
                      <span className="tag tag-market">{sec.market}</span>
                      <span className={`stage-badge ${regimeCls}`}>{sec.flow_regime_label}</span>
                    </div>
                    <h3 className="sector-card-title">{sec.sector}</h3>
                  </div>
                  <MiniFlowSparkline history={sec.history} />
                </div>

                <div className="sector-metrics-row mono">
                  <div>
                    <div className="kv-k">Today Net</div>
                    <div className={`kv-v ${sec.today_net_flow >= 0 ? 'pos' : 'neg'}`}>
                      {sec.today_net_flow_fmt}
                    </div>
                  </div>
                  <div>
                    <div className="kv-k">5D Net Flow</div>
                    <div className={`kv-v ${sec.net_flow_5d >= 0 ? 'pos' : 'neg'}`}>
                      {sec.net_flow_5d_fmt}
                    </div>
                  </div>
                  <div>
                    <div className="kv-k">CMF (20D)</div>
                    <div className={`kv-v ${sec.cmf_20 >= 0 ? 'pos' : 'neg'}`}>
                      {sec.cmf_20 >= 0 ? '+' : ''}
                      {sec.cmf_20.toFixed(2)}
                    </div>
                  </div>
                </div>

                <div className="sector-card-foot">
                  <span className="mono">
                    1D <strong className={sec.return_1d_pct >= 0 ? 'pos' : 'neg'}>{formatSignedPct(sec.return_1d_pct, 1)}</strong>
                    {' · '}1M <strong className={sec.return_20d_pct >= 0 ? 'pos' : 'neg'}>{formatSignedPct(sec.return_20d_pct, 1)}</strong>
                  </span>
                  <span className="mono muted">
                    {sec.stock_count} / {(sec.total_directory_count || sec.stock_count).toLocaleString()} stocks
                  </span>
                </div>
              </button>
            );
          })}
        </section>

        {/* Sector Deep-Dive Panel */}
        {activeSector && (
          <aside id="sector-detail-panel" className="detail-panel" aria-label={`Sector flow details for ${activeSector.sector}`}>
            <div className="detail-header">
              <button
                type="button"
                className="btn btn-sm mobile-back-btn"
                onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
              >
                ↑ Back to Sectors
              </button>
              <div className="detail-top-row">
                <div>
                  <h2 className="detail-title">
                    <span>{activeSector.sector}</span>
                    <span className="tag tag-market">{activeSector.market_name}</span>
                  </h2>
                  <div className="detail-subtitle">
                    {activeSector.stock_count} live scanned of{' '}
                    <strong>{(activeSector.total_directory_count || activeSector.stock_count).toLocaleString()}</strong>{' '}
                    public stocks · {activeSector.breakout_count} active setups
                  </div>
                </div>
                <div className="detail-price-box">
                  <div className={`detail-price mono ${activeSector.today_net_flow >= 0 ? 'pos' : 'neg'}`}>
                    {activeSector.today_net_flow_fmt}
                  </div>
                  <div className="mono muted" style={{ fontSize: 11.5 }}>
                    Today Net Flow
                  </div>
                </div>
              </div>
            </div>

            {/* Quant Summary & Chart Pattern */}
            <div className="detail-section">
              <h3 className="section-heading">
                <span>Flow Pattern &amp; Desk Summary</span>
                <span className="stage-badge stage-PRE_BREAKOUT">
                  <BarChart3 size={11} />
                  {activeSector.summary.pattern_name}
                </span>
              </h3>
              <div className="summary-callout">
                <div className="summary-headline">{activeSector.summary.headline}</div>
                <p className="summary-body">{activeSector.summary.flow_narrative}</p>
                <p className="summary-takeaway">
                  <strong>Short-Term Swing Bias:</strong> {activeSector.summary.trading_takeaway}
                </p>
              </div>
            </div>

            {/* Interactive Historical Inflow/Outflow Chart */}
            <div className="detail-section">
              <h3 className="section-heading">
                <span>Daily Investment Inflow &amp; Outflow Chart</span>
                <span className="mono muted">
                  In: <span className="pos">{activeSector.today_inflow_fmt}</span> · Out:{' '}
                  <span className="neg">{activeSector.today_outflow_fmt}</span>
                </span>
              </h3>
              <SectorFlowChart
                history={activeSector.history}
                market={activeSector.market}
                theme={theme}
              />
            </div>

            {/* Flow KPI Strip */}
            <div className="detail-section">
              <div className="kv-grid">
                <div className="kv-item">
                  <div className="kv-k">Today Inflow</div>
                  <div className="kv-v mono pos">{activeSector.today_inflow_fmt}</div>
                </div>
                <div className="kv-item">
                  <div className="kv-k">Today Outflow</div>
                  <div className="kv-v mono neg">{activeSector.today_outflow_fmt}</div>
                </div>
                <div className="kv-item">
                  <div className="kv-k">Streak</div>
                  <div className={`kv-v mono ${activeSector.inflow_streak >= 0 ? 'pos' : 'neg'}`}>
                    {activeSector.inflow_streak > 0
                      ? `+${activeSector.inflow_streak}d Inflow`
                      : activeSector.inflow_streak < 0
                        ? `${activeSector.inflow_streak}d Outflow`
                        : 'Flat'}
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-k">5D Net Flow</div>
                  <div className={`kv-v mono ${activeSector.net_flow_5d >= 0 ? 'pos' : 'neg'}`}>
                    {activeSector.net_flow_5d_fmt}
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-k">20D Net Flow</div>
                  <div className={`kv-v mono ${activeSector.net_flow_20d >= 0 ? 'pos' : 'neg'}`}>
                    {activeSector.net_flow_20d_fmt}
                  </div>
                </div>
                <div className="kv-item">
                  <div className="kv-k">EMA20 Breadth</div>
                  <div className="kv-v mono">{Math.round(activeSector.breadth_above_ema20_pct)}%</div>
                </div>
              </div>
            </div>

            {/* Full Sector Public Stock Directory + On-Demand Batch Scan */}
            <div className="detail-section">
              <div className="section-heading" style={{ flexWrap: 'wrap', gap: 8 }}>
                <span>
                  All Public Stocks in {activeSector.sector} ({dirTotal.toLocaleString()})
                </span>
                {remainingUnscanned > 0 && (
                  <button
                    id="btn-scan-sector-batch"
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={handleBatchScan}
                    disabled={batchScanning}
                  >
                    <Zap size={12} />
                    {batchScanning
                      ? 'Scanning Next 25...'
                      : `Scan +${Math.min(25, remainingUnscanned)} More (${remainingUnscanned} left)`}
                  </button>
                )}
              </div>

              {sectorNotice && (
                <div className="feedback-banner success" style={{ marginBottom: 8 }}>
                  <span>{sectorNotice}</span>
                </div>
              )}

              <div className="sector-dir-controls">
                <div className="input-box" style={{ flex: 1 }}>
                  <Search size={13} className="muted" />
                  <input
                    id="input-sector-dir-search"
                    type="text"
                    placeholder={`Search all ${dirTotal} stocks in ${activeSector.sector}...`}
                    value={dirSearch}
                    onChange={(e) => setDirSearch(e.target.value)}
                    style={{ width: '100%' }}
                  />
                </div>
                <div className="filter-group" style={{ width: 'auto' }}>
                  {['ALL', 'LARGE', 'MID', 'SMALL'].map((c) => (
                    <button
                      key={c}
                      type="button"
                      className={`chart-toggle ${dirCap === c ? 'active' : ''}`}
                      onClick={() => setDirCap(c)}
                    >
                      {c === 'ALL' ? 'All' : c === 'LARGE' ? 'LG' : c === 'MID' ? 'MD' : 'SM'}
                    </button>
                  ))}
                </div>
              </div>

              <div className="constituent-list" style={{ maxHeight: 320, overflowY: 'auto' }}>
                {dirLoading && dirItems.length === 0 ? (
                  <div className="empty-state" style={{ padding: 20 }}>Loading sector directory...</div>
                ) : (
                  dirItems.map((item) => {
                    const tier = item.cap_tier || item.default_cap_tier;
                    const tierCls =
                      tier === 'LARGE' ? 'tag-large' : tier === 'MID' ? 'tag-mid' : 'tag-small';
                    const tierShort = tier === 'LARGE' ? 'LG' : tier === 'MID' ? 'MD' : 'SM';
                    const isBusy = scanningSymbol === item.symbol;

                    return (
                      <button
                        key={item.symbol}
                        type="button"
                        className="constituent-row"
                        disabled={isBusy}
                        onClick={() =>
                          item.is_scanned
                            ? onJumpToStock(item.symbol, tier)
                            : handleScanOne(item)
                        }
                      >
                        <div style={{ minWidth: 0 }}>
                          <div className="stock-sym-row">
                            <span className="stock-symbol">{item.symbol}</span>
                            <span className={`tag ${tierCls}`}>{tierShort}</span>
                            <span className="muted" style={{ fontSize: 11, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                              {item.name}
                            </span>
                          </div>
                          {item.sub_sector && (
                            <div className="muted" style={{ fontSize: 10.5, marginTop: 1 }}>
                              {item.exchange} · {item.sub_sector}
                            </div>
                          )}
                        </div>
                        <div className="constituent-right mono">
                          {item.is_scanned ? (
                            <>
                              <span>{formatPrice(item.price, activeSector.currency_symbol, activeSector.market)}</span>
                              <span className={(item.change_1d_pct ?? 0) >= 0 ? 'pos' : 'neg'}>
                                {formatSignedPct(item.change_1d_pct, 1)}
                              </span>
                              <span className="tag tag-market">Score {item.score}</span>
                              <ArrowRight size={12} className="muted" />
                            </>
                          ) : (
                            <span className="tag tag-large">
                              {isBusy ? 'Scanning...' : '+ Scan Live'}
                            </span>
                          )}
                        </div>
                      </button>
                    );
                  })
                )}
              </div>

              {dirItems.length < dirTotal && (
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ width: '100%', marginTop: 8 }}
                  onClick={() => setDirLimit((n) => Math.min(n + 50, 300))}
                >
                  Load More ({dirItems.length} of {dirTotal.toLocaleString()} shown)
                </button>
              )}
            </div>

            {/* Historical Daily Inflow / Outflow Ledger */}
            <div className="detail-section">
              <h3 className="section-heading">
                <span>Daily Historical Inflow / Outflow Log (Last 15 Sessions)</span>
              </h3>
              <div className="table-scroll" style={{ maxHeight: 240, overflowY: 'auto' }}>
                <table className="policy-table mono">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th style={{ textAlign: 'right' }}>Inflow</th>
                      <th style={{ textAlign: 'right' }}>Outflow</th>
                      <th style={{ textAlign: 'right' }}>Net Flow</th>
                      <th style={{ textAlign: 'right' }}>1D%</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...activeSector.history]
                      .slice(-15)
                      .reverse()
                      .map((day) => (
                        <tr key={day.time}>
                          <td>{day.time}</td>
                          <td style={{ textAlign: 'right' }} className="pos">
                            {formatFlowLocal(activeSector.market, day.inflow, false)}
                          </td>
                          <td style={{ textAlign: 'right' }} className="neg">
                            {formatFlowLocal(activeSector.market, day.outflow, false)}
                          </td>
                          <td
                            style={{ textAlign: 'right', fontWeight: 700 }}
                            className={day.net_flow >= 0 ? 'pos' : 'neg'}
                          >
                            {formatFlowLocal(activeSector.market, day.net_flow, true)}
                          </td>
                          <td
                            style={{ textAlign: 'right' }}
                            className={day.return_1d_pct >= 0 ? 'pos' : 'neg'}
                          >
                            {formatSignedPct(day.return_1d_pct, 1)}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  );
}
