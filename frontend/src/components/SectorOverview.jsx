import { useEffect, useMemo, useState } from 'react';
import { TrendingUp, TrendingDown, Activity, ArrowRight, BarChart3 } from 'lucide-react';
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
  loading,
  selectedMarket,
  onMarketChange,
  theme,
  onJumpToStock,
}) {
  const [selectedSectorId, setSelectedSectorId] = useState(null);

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
    }
  }, [visibleSectors, selectedSectorId]);

  const activeSector = useMemo(
    () => visibleSectors.find((s) => s.sector_id === selectedSectorId) || visibleSectors[0] || null,
    [visibleSectors, selectedSectorId]
  );

  const handleSelectSector = (sectorId) => {
    setSelectedSectorId(sectorId);
    if (window.innerWidth < 1240) {
      requestAnimationFrame(() => {
        document.getElementById('sector-detail-panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  };

  if (loading && !sectorData) {
    return (
      <section className="table-card">
        <div className="empty-state">Calculating daily historical investment inflows &amp; outflows across Japan, US, and India sectors...</div>
      </section>
    );
  }

  const rollups = sectorData?.markets || [];

  return (
    <div className="sector-page">
      {/* Market-Level Money Flow Rollups */}
      <section className="market-rollup-grid" aria-label="Market-level investment flow overview">
        {rollups.map((m) => {
          const isSelected = selectedMarket === m.market;
          const n5Cls = m.net_flow_5d >= 0 ? 'pos' : 'neg';
          const tdCls = m.today_net_flow >= 0 ? 'pos' : 'neg';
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
                  <div className="detail-subtitle">Click to filter sectors</div>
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
                <span className="pos">▲ Inflow: {m.top_inflow_sector}</span>
                <span className="neg">▼ Outflow: {m.top_outflow_sector}</span>
              </div>
            </button>
          );
        })}
      </section>

      {/* Market filter pills */}
      <div className="toolbar-card" style={{ marginBottom: 14 }}>
        <div className="toolbar-row">
          <div className="filter-group">
            {[
              { id: 'ALL', label: 'All Markets (18 Sectors)' },
              { id: 'JP', label: 'Japan Sectors (JPY)' },
              { id: 'US', label: 'US Sectors (USD)' },
              { id: 'IN', label: 'India Sectors (INR)' },
            ].map((opt) => (
              <button
                key={opt.id}
                id={`sector-filter-${opt.id}`}
                type="button"
                className={`chip ${selectedMarket === opt.id ? 'active' : ''}`}
                onClick={() => onMarketChange(opt.id)}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <span className="table-sub">
            Click any sector card to inspect its daily historical inflow/outflow chart pattern &amp; summary
          </span>
        </div>
      </div>

      {/* Main Split: Sector Cards Grid (left) + Deep-Dive Flow Chart & Summary (right) */}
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
                    Breadth {Math.round(sec.breadth_above_ema20_pct)}% · {sec.stock_count} stocks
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
                    {activeSector.large_count} Large · {activeSector.mid_count} Mid · {activeSector.small_count} Small ·{' '}
                    {activeSector.breakout_count} active breakout/coil setups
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

            {/* Sector Constituents (click to open stock chart in Scanner) */}
            <div className="detail-section">
              <h3 className="section-heading">
                <span>Tracked Stocks in {activeSector.sector}</span>
                <span className="muted">Tap stock for candlestick chart</span>
              </h3>
              <div className="constituent-list">
                {activeSector.constituents.map((c) => (
                  <button
                    key={c.symbol}
                    type="button"
                    className="constituent-row"
                    onClick={() => onJumpToStock(c.symbol, c.cap_tier)}
                  >
                    <div className="stock-sym-row">
                      <span className="stock-symbol">{c.symbol}</span>
                      <span
                        className={`tag ${
                          c.cap_tier === 'LARGE'
                            ? 'tag-large'
                            : c.cap_tier === 'MID'
                              ? 'tag-mid'
                              : 'tag-small'
                        }`}
                      >
                        {c.cap_tier === 'LARGE' ? 'LG' : c.cap_tier === 'MID' ? 'MD' : 'SM'}
                      </span>
                      <span className="muted" style={{ fontSize: 11.5 }}>{c.name}</span>
                    </div>
                    <div className="constituent-right mono">
                      <span>{formatPrice(c.price, activeSector.currency_symbol, activeSector.market)}</span>
                      <span className={c.change_1d_pct >= 0 ? 'pos' : 'neg'}>
                        {formatSignedPct(c.change_1d_pct, 1)}
                      </span>
                      <span className="tag tag-market">Score {c.score}</span>
                      <ArrowRight size={12} className="muted" />
                    </div>
                  </button>
                ))}
              </div>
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
