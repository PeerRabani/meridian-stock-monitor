import { useEffect, useState } from 'react';
import {
  Star,
  ExternalLink,
  Copy,
  Check,
  AlertTriangle,
  TrendingUp,
  Trash2,
} from 'lucide-react';
import PriceChart from './PriceChart';
import { formatNumber, formatPrice, formatSignedPct, scoreTierClass } from '../utils/format';

export default function StockDetailPanel({
  detail,
  loading,
  brokerConfig,
  userCustomizations,
  theme,
  onToggleWatchlist,
  onSaveNotes,
  onDeleteCustom,
  onQuickTrade,
}) {
  const [copied, setCopied] = useState(false);
  const [capital, setCapital] = useState(25000);
  const [riskPct, setRiskPct] = useState(1.0);
  const [notes, setNotes] = useState('');
  const [savingNote, setSavingNote] = useState(false);

  useEffect(() => {
    if (!detail) return;
    setNotes(detail.notes || '');
    if (userCustomizations) {
      if (detail.market === 'JP') setCapital(userCustomizations.capital_jp || 3000000);
      else if (detail.market === 'IN') setCapital(userCustomizations.capital_in || 1000000);
      else setCapital(userCustomizations.capital_us || 25000);
      setRiskPct(userCustomizations.risk_pct || 1.0);
    } else if (brokerConfig) {
      if (detail.market === 'JP') setCapital(brokerConfig.default_capital_jp || 3000000);
      else if (detail.market === 'IN') setCapital(brokerConfig.default_capital_in || 1000000);
      else setCapital(brokerConfig.default_capital_us || 25000);
      setRiskPct(brokerConfig.default_risk_pct || 1.0);
    }
  }, [detail?.symbol, detail?.market, detail?.notes, brokerConfig, userCustomizations]);

  if (loading && !detail) {
    return (
      <aside className="detail-panel">
        <div className="empty-state">Loading candlestick chart &amp; trade plan...</div>
      </aside>
    );
  }

  if (!detail) {
    return (
      <aside className="detail-panel">
        <div className="empty-state">
          Select a Large or Mid-Cap stock from the screener to inspect its breakout chart, 4-pillar
          score, fundamentals, and ATR trade plan.
        </div>
      </aside>
    );
  }

  const { technicals: t, fundamentals: f, relative_strength: rs, trade_plan: tp, score, broker } = detail;

  // ATR Position Sizing Calculation with Japan 100-share board lot awareness
  const riskBudget = Math.max(0, (Number(capital) || 0) * ((Number(riskPct) || 0) / 100));
  const riskPerShare = Math.max(tp.entry_price - tp.stop_loss, 0.01);
  const rawShares = Math.floor(riskBudget / riskPerShare);
  const lotSize = tp.lot_size || 1;
  const shares = Math.floor(rawShares / lotSize) * lotSize;
  const positionValue = shares * tp.entry_price;
  const allocationPct = capital > 0 ? (positionValue / capital) * 100 : 0;

  const handleCopySymbol = async () => {
    try {
      await navigator.clipboard.writeText(broker.broker_symbol);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // clipboard unavailable
    }
  };

  const handleSaveNotes = async () => {
    setSavingNote(true);
    try {
      await onSaveNotes(detail.symbol, notes);
    } finally {
      setSavingNote(false);
    }
  };

  return (
    <aside id="stock-detail-panel" className="detail-panel" aria-label={`Stock details for ${detail.symbol}`}>
      <div className="detail-header">
        <button
          type="button"
          className="btn btn-sm mobile-back-btn"
          onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
        >
          ↑ Back to Screener
        </button>
        <div className="detail-top-row">
          <div>
            <h2 className="detail-title">
              <span className="mono">{detail.symbol}</span>
              <span
                className={`tag ${
                  detail.cap_tier === 'LARGE'
                    ? 'tag-large'
                    : detail.cap_tier === 'MID'
                      ? 'tag-mid'
                      : 'tag-small'
                }`}
              >
                {detail.cap_tier} CAP
              </span>
              <span className={`stage-badge stage-${detail.stage}`}>{detail.stage_label}</span>
            </h2>
            <div className="detail-subtitle">
              {detail.name} · {detail.exchange} · {detail.sector} · {f.market_cap_formatted}
            </div>
          </div>
          <div className="detail-price-box">
            <div className="detail-price mono">
              {formatPrice(detail.price, detail.currency_symbol, detail.market)}
            </div>
            <div
              className={`mono ${detail.change_1d_pct >= 0 ? 'pos' : 'neg'}`}
              style={{ fontSize: 12, fontWeight: 600 }}
            >
              1D {formatSignedPct(detail.change_1d_pct, 2)} · 5D {formatSignedPct(detail.change_5d_pct, 1)}
            </div>
          </div>
        </div>

        <div className="broker-bar">
          <a
            id="btn-open-broker"
            href={broker.primary_url}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-primary btn-sm"
          >
            <ExternalLink size={13} />
            Open in {broker.broker_name}
          </a>
          <a
            id="btn-open-tv"
            href={broker.chart_url}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-sm"
          >
            <TrendingUp size={13} />
            TradingView
          </a>
          <a
            id="btn-open-research"
            href={broker.research_url}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-sm"
          >
            {detail.market === 'IN' ? 'Screener.in' : detail.market === 'JP' ? 'Kabutan' : 'Yahoo'}
          </a>
          <button
            id="btn-copy-broker-sym"
            type="button"
            className="btn btn-sm mono"
            onClick={handleCopySymbol}
            title="Copy native broker ticker symbol"
          >
            {copied ? <Check size={13} /> : <Copy size={13} />}
            {broker.broker_symbol}
          </button>
          <button
            id="btn-detail-watchlist"
            type="button"
            className="btn btn-sm"
            onClick={() => onToggleWatchlist(detail)}
          >
            <Star size={13} fill={detail.in_watchlist ? '#d98a00' : 'none'} color={detail.in_watchlist ? '#d98a00' : 'currentColor'} />
            {detail.in_watchlist ? 'Watching' : 'Watch'}
          </button>
          {onQuickTrade && (
            <>
              <button
                id="btn-quick-buy"
                type="button"
                className="btn btn-sm btn-bull-outline"
                onClick={() =>
                  onQuickTrade({
                    side: 'BUY',
                    symbol: detail.symbol,
                    name: detail.name,
                    market: detail.market,
                    broker: broker.broker_name,
                    price: detail.price,
                    quantity: shares > 0 ? shares : detail.market === 'JP' ? 100 : 10,
                    stop_loss: tp.stop_loss,
                    target_price: tp.target_1,
                    setup_tag: detail.stage_label || 'Breakout Confirmed',
                  })
                }
              >
                + Log Buy
              </button>
              <button
                id="btn-quick-sell"
                type="button"
                className="btn btn-sm btn-bear-outline"
                onClick={() =>
                  onQuickTrade({
                    side: 'SELL',
                    symbol: detail.symbol,
                    name: detail.name,
                    market: detail.market,
                    broker: broker.broker_name,
                    price: detail.price,
                    quantity: detail.market === 'JP' ? 100 : 10,
                    setup_tag: detail.stage_label || 'Swing Momentum',
                  })
                }
              >
                - Log Sell
              </button>
            </>
          )}
          {detail.is_custom && (
            <button
              id="btn-delete-custom"
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => onDeleteCustom(detail.symbol)}
              title="Remove custom ticker"
            >
              <Trash2 size={13} />
            </button>
          )}
        </div>
      </div>

      {/* Interactive Chart */}
      <div className="detail-section">
        <h3 className="section-heading">
          <span>Daily Price Action &amp; Breakout Levels (6M)</span>
          <span className="mono muted">ATR(14): {t.atr_pct}%</span>
        </h3>
        <PriceChart candles={detail.candles} tradePlan={tp} theme={theme} />
      </div>

      {/* 4-Pillar Score Breakdown */}
      <div className="detail-section">
        <h3 className="section-heading">
          <span>Short-Term Swing Conviction Breakdown</span>
          <span className={`mono ${scoreTierClass(score.total)}`} style={{ fontSize: 13 }}>
            {score.total} / 100
          </span>
        </h3>

        <div className="pillar-grid">
          <div className="pillar-item">
            <div className="pillar-head">
              <span>Breakout &amp; Volume</span>
              <span className="mono">{score.breakout_volume}/35</span>
            </div>
            <div className="pillar-bar">
              <div className="pillar-fill" style={{ width: `${(score.breakout_volume / 35) * 100}%` }} />
            </div>
          </div>

          <div className="pillar-item">
            <div className="pillar-head">
              <span>Momentum &amp; Squeeze</span>
              <span className="mono">{score.momentum_squeeze}/25</span>
            </div>
            <div className="pillar-bar">
              <div className="pillar-fill" style={{ width: `${(score.momentum_squeeze / 25) * 100}%` }} />
            </div>
          </div>

          <div className="pillar-item">
            <div className="pillar-head">
              <span>Fundamental Quality</span>
              <span className="mono">{score.fundamentals}/20</span>
            </div>
            <div className="pillar-bar">
              <div className="pillar-fill" style={{ width: `${(score.fundamentals / 20) * 100}%` }} />
            </div>
          </div>

          <div className="pillar-item">
            <div className="pillar-head">
              <span>RS vs {rs.benchmark_name}</span>
              <span className="mono">{score.relative_strength}/20</span>
            </div>
            <div className="pillar-bar">
              <div className="pillar-fill" style={{ width: `${(score.relative_strength / 20) * 100}%` }} />
            </div>
          </div>
        </div>

        <div className="signal-list">
          {score.signals.map((sig) => (
            <span key={sig} className="signal-pill bull">
              {sig}
            </span>
          ))}
          {score.warnings.map((w) => (
            <span key={w} className="signal-pill warn">
              <AlertTriangle size={11} style={{ marginRight: 4, verticalAlign: '-1px' }} />
              {w}
            </span>
          ))}
        </div>
      </div>

      {/* ATR Trade Plan & Interactive Position Sizer */}
      <div className="detail-section">
        <h3 className="section-heading">
          <span>ATR Swing Trade Plan &amp; Position Sizer</span>
          <span className="mono muted">Lot Size: {lotSize} sh</span>
        </h3>

        <div className="trade-levels">
          <div className="level-box">
            <div className="level-label">Entry / Pivot</div>
            <div className="level-val mono">
              {formatPrice(tp.entry_price, detail.currency_symbol, detail.market)}
            </div>
            <div className="level-sub mono muted">
              20D: {formatPrice(tp.breakout_pivot, detail.currency_symbol, detail.market)}
            </div>
          </div>
          <div className="level-box">
            <div className="level-label">ATR Stop-Loss</div>
            <div className="level-val mono neg">
              {formatPrice(tp.stop_loss, detail.currency_symbol, detail.market)}
            </div>
            <div className="level-sub mono neg">-{tp.stop_loss_pct}%</div>
          </div>
          <div className="level-box">
            <div className="level-label">Target 1 (1.5R)</div>
            <div className="level-val mono pos">
              {formatPrice(tp.target_1, detail.currency_symbol, detail.market)}
            </div>
            <div className="level-sub mono pos">+{tp.target_1_pct}%</div>
          </div>
          <div className="level-box">
            <div className="level-label">Target 2 (2.5R)</div>
            <div className="level-val mono pos">
              {formatPrice(tp.target_2, detail.currency_symbol, detail.market)}
            </div>
            <div className="level-sub mono pos">+{tp.target_2_pct}%</div>
          </div>
        </div>

        <div className="sizer-inputs">
          <label className="field-label" htmlFor="input-sizer-capital">
            Account Capital ({detail.currency})
            <input
              id="input-sizer-capital"
              type="number"
              min="0"
              step={detail.market === 'JP' ? '100000' : '1000'}
              value={capital}
              onChange={(e) => setCapital(Number(e.target.value))}
            />
          </label>
          <label className="field-label" htmlFor="input-sizer-risk">
            Risk / Trade (%)
            <input
              id="input-sizer-risk"
              type="number"
              min="0.25"
              max="5"
              step="0.25"
              value={riskPct}
              onChange={(e) => setRiskPct(Number(e.target.value))}
            />
          </label>
        </div>

        <div className="sizer-summary">
          <div>
            <div className="level-label">Suggested Size</div>
            <div className="level-val mono">
              {shares.toLocaleString()} sh
              {lotSize > 1 && shares > 0 ? ` (${shares / lotSize} lots)` : ''}
            </div>
          </div>
          <div>
            <div className="level-label">Position Cost</div>
            <div className="level-val mono">
              {formatPrice(positionValue, detail.currency_symbol, detail.market)}
            </div>
            <div className="level-sub mono muted">{allocationPct.toFixed(1)}% of acct</div>
          </div>
          <div>
            <div className="level-label">Max Risk</div>
            <div className="level-val mono neg">
              {formatPrice(shares * riskPerShare, detail.currency_symbol, detail.market)}
            </div>
            <div className="level-sub mono muted">
              Budget {formatPrice(riskBudget, detail.currency_symbol, detail.market)}
            </div>
          </div>
        </div>

        {lotSize > 1 && shares === 0 && (
          <p className="horizon-note warn">
            1 TSE board lot (100 shares) costs{' '}
            {formatPrice(tp.entry_price * lotSize, detail.currency_symbol, detail.market)} with{' '}
            {formatPrice(riskPerShare * lotSize, detail.currency_symbol, detail.market)} stop risk —
            exceeds your current {riskPct}% risk budget.
          </p>
        )}
        <p className="horizon-note">{tp.horizon_note}</p>
      </div>

      {/* Technical Metrics Grid */}
      <div className="detail-section">
        <h3 className="section-heading">
          <span>Technical &amp; Relative Strength Matrix</span>
          <span className="mono muted">vs {rs.benchmark_name}</span>
        </h3>
        <div className="kv-grid">
          <div className="kv-item">
            <div className="kv-k">EMA 10 / 20 / 50</div>
            <div className="kv-v mono" style={{ fontSize: 11.5 }}>
              {t.ema10} / {t.ema20} / {t.ema50}
            </div>
          </div>
          <div className="kv-item">
            <div className="kv-k">RSI (14) / ADX (14)</div>
            <div className="kv-v mono">
              {t.rsi14} / {t.adx14}
            </div>
          </div>
          <div className="kv-item">
            <div className="kv-k">MACD Hist</div>
            <div className={`kv-v mono ${t.macd_bullish ? 'pos' : 'neg'}`}>
              {t.macd_hist >= 0 ? '+' : ''}
              {t.macd_hist}
            </div>
          </div>
          <div className="kv-item">
            <div className="kv-k">Relative Vol (20D)</div>
            <div className={`kv-v mono ${t.rvol >= 1.5 ? 'pos' : ''}`}>{t.rvol.toFixed(2)}x</div>
          </div>
          <div className="kv-item">
            <div className="kv-k">Squeeze / VCP</div>
            <div className="kv-v mono">
              {t.squeeze_fired ? 'Fired!' : t.squeeze_on ? `On (${t.squeeze_bars}d)` : `VCP ${t.vcp_tightness}`}
            </div>
          </div>
          <div className="kv-item">
            <div className="kv-k">52W High Dist</div>
            <div className="kv-v mono">{formatSignedPct(t.pct_from_52w_high, 1)}</div>
          </div>
          <div className="kv-item">
            <div className="kv-k">RS Rating</div>
            <div className={`kv-v mono ${rs.rs_rating >= 75 ? 'pos' : ''}`}>{rs.rs_rating} / 99</div>
          </div>
          <div className="kv-item">
            <div className="kv-k">1M Alpha vs Idx</div>
            <div className={`kv-v mono ${rs.alpha_1m >= 0 ? 'pos' : 'neg'}`}>
              {formatSignedPct(rs.alpha_1m, 1)}
            </div>
          </div>
          <div className="kv-item">
            <div className="kv-k">3M Alpha vs Idx</div>
            <div className={`kv-v mono ${rs.alpha_3m >= 0 ? 'pos' : 'neg'}`}>
              {formatSignedPct(rs.alpha_3m, 1)}
            </div>
          </div>
        </div>
      </div>

      {/* Fundamental Quality & Catalyst Guard */}
      <div className="detail-section">
        <h3 className="section-heading">
          <span>Short-Term Fundamental Quality &amp; Earnings Guard</span>
          <span
            className={`mono ${
              f.earnings_risk === 'IMMINENT'
                ? 'neg'
                : f.earnings_risk === 'CAUTION'
                  ? 'warn'
                  : 'pos'
            }`}
          >
            {f.next_earnings_date
              ? `Est. Earnings ${f.next_earnings_date} (${f.days_to_earnings}d)`
              : 'Earnings Date N/A'}
          </span>
        </h3>
        <div className="kv-grid">
          <div className="kv-item">
            <div className="kv-k">YoY EPS Growth</div>
            <div
              className={`kv-v mono ${
                (f.earnings_growth_pct ?? 0) >= 10
                  ? 'pos'
                  : (f.earnings_growth_pct ?? 0) < 0
                    ? 'neg'
                    : ''
              }`}
            >
              {f.earnings_growth_pct !== null ? formatSignedPct(f.earnings_growth_pct, 1) : '—'}
            </div>
          </div>
          <div className="kv-item">
            <div className="kv-k">YoY Rev Growth</div>
            <div className="kv-v mono">
              {f.revenue_growth_pct !== null ? formatSignedPct(f.revenue_growth_pct, 1) : '—'}
            </div>
          </div>
          <div className="kv-item">
            <div className="kv-k">ROE (TTM)</div>
            <div className={`kv-v mono ${(f.roe_pct ?? 0) >= 15 ? 'pos' : ''}`}>
              {formatNumber(f.roe_pct, 1, '%')}
            </div>
          </div>
          <div className="kv-item">
            <div className="kv-k">Operating Margin</div>
            <div className="kv-v mono">{formatNumber(f.operating_margin_pct, 1, '%')}</div>
          </div>
          <div className="kv-item">
            <div className="kv-k">Fwd / Trail P/E</div>
            <div className="kv-v mono">
              {formatNumber(f.forward_pe, 1)} / {formatNumber(f.trailing_pe, 1)}
            </div>
          </div>
          <div className="kv-item">
            <div className="kv-k">Debt / Equity</div>
            <div className={`kv-v mono ${(f.debt_to_equity ?? 0) > 200 ? 'warn' : ''}`}>
              {formatNumber(f.debt_to_equity, 0, '%')}
            </div>
          </div>
        </div>
      </div>

      {/* Persistent Trader Notes */}
      <div className="detail-section">
        <h3 className="section-heading">
          <span>Swing Trade Journal &amp; Notes</span>
        </h3>
        <div className="notes-row">
          <textarea
            id="textarea-stock-notes"
            placeholder="Record entry trigger, catalyst thesis, or moomoo / Zerodha order plan..."
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
          <div className="notes-footer">
            <span className="table-sub">Saved locally to SQLite watchlist</span>
            <button
              id="btn-save-notes"
              type="button"
              className="btn btn-sm"
              onClick={handleSaveNotes}
              disabled={savingNote}
            >
              {savingNote ? 'Saving...' : 'Save Note'}
            </button>
          </div>
        </div>
      </div>
    </aside>
  );
}
