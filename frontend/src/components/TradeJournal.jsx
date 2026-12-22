import { useEffect, useMemo, useState } from 'react';
import {
  Plus,
  Download,
  Trash2,
  ArrowUpRight,
  ArrowDownRight,
  Lock,
  ShieldCheck,
  RefreshCw,
} from 'lucide-react';
import { api } from '../api';
import { formatPrice, formatSignedPct } from '../utils/format';

const SETUP_TAGS = ['Breakout Confirmed', 'VCP / Squeeze', 'Pullback to EMA20', 'Swing Momentum', 'Earnings Play', 'Other'];

function formatCurrencySigned(val, sym, currency) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  const num = Number(val);
  const sign = num > 0 ? '+' : num < 0 ? '-' : '';
  const abs = Math.abs(num);
  const decimals = currency === 'JPY' ? 0 : 2;
  return `${sign}${sym}${abs.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}`;
}

export default function TradeJournal({
  user,
  tradeData,
  loading,
  prefill,
  onClearPrefill,
  onRefreshTrades,
  onOpenAuth,
  onJumpToStock,
}) {
  const [side, setSide] = useState('BUY');
  const [symbol, setSymbol] = useState('');
  const [name, setName] = useState('');
  const [market, setMarket] = useState('US');
  const [broker, setBroker] = useState('moomoo');
  const [quantity, setQuantity] = useState('10');
  const [price, setPrice] = useState('');
  const [stopLoss, setStopLoss] = useState('');
  const [targetPrice, setTargetPrice] = useState('');
  const [fees, setFees] = useState('0');
  const [executedAt, setExecutedAt] = useState(() => new Date().toISOString().slice(0, 16));
  const [linkedBuyId, setLinkedBuyId] = useState('');
  const [setupTag, setSetupTag] = useState('Breakout Confirmed');
  const [notes, setNotes] = useState('');

  const [filterSide, setFilterSide] = useState('ALL');
  const [filterStatus, setFilterStatus] = useState('ALL');
  const [filterMarket, setFilterMarket] = useState('ALL');

  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const trades = tradeData?.trades || [];
  const openBuys = useMemo(
    () => trades.filter((t) => t.side === 'BUY' && t.remaining_quantity > 0),
    [trades]
  );

  useEffect(() => {
    if (!prefill) return;
    setSide(prefill.side || 'BUY');
    setSymbol(prefill.symbol || '');
    setName(prefill.name || '');
    const mkt = prefill.market || 'US';
    setMarket(mkt);
    setBroker(prefill.broker || (mkt === 'IN' ? 'Zerodha Kite' : 'moomoo'));
    setQuantity(String(prefill.quantity || (mkt === 'JP' ? 100 : 10)));
    setPrice(prefill.price ? String(prefill.price) : '');
    setStopLoss(prefill.stop_loss ? String(prefill.stop_loss) : '');
    setTargetPrice(prefill.target_price ? String(prefill.target_price) : '');
    setLinkedBuyId(prefill.linked_buy_id || '');
    setSetupTag(prefill.setup_tag || 'Breakout Confirmed');
    setNotes(prefill.notes || '');
    setExecutedAt(new Date().toISOString().slice(0, 16));
    if (onClearPrefill) onClearPrefill();
  }, [prefill, onClearPrefill]);

  const handleMarketChange = (nextMkt) => {
    setMarket(nextMkt);
    setBroker(nextMkt === 'IN' ? 'Zerodha Kite' : 'moomoo');
    if (nextMkt === 'JP' && Number(quantity) < 100) {
      setQuantity('100');
    }
  };

  const handleLinkBuyChange = (buyId) => {
    setLinkedBuyId(buyId);
    const parent = openBuys.find((b) => b.trade_id === buyId);
    if (parent) {
      setSymbol(parent.symbol);
      setName(parent.name || '');
      setMarket(parent.market);
      setBroker(parent.broker);
      setQuantity(String(parent.remaining_quantity));
      if (parent.current_price) setPrice(String(parent.current_price));
    }
  };

  const handleQuickSellFromRow = (buyRow) => {
    setSide('SELL');
    setLinkedBuyId(buyRow.trade_id);
    setSymbol(buyRow.symbol);
    setName(buyRow.name || '');
    setMarket(buyRow.market);
    setBroker(buyRow.broker);
    setQuantity(String(buyRow.remaining_quantity || buyRow.quantity));
    setPrice(String(buyRow.current_price || buyRow.price));
    setStopLoss('');
    setTargetPrice('');
    setExecutedAt(new Date().toISOString().slice(0, 16));
    setNotes(`Exit for ${buyRow.trade_id}`);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFeedback(null);
    if (!symbol.trim() || !price || !quantity) {
      setFeedback({ type: 'error', message: 'Symbol, quantity, and execution price are required.' });
      return;
    }
    setSaving(true);
    try {
      const isoTime = executedAt ? new Date(executedAt).toISOString() : undefined;
      await api.createTrade({
        side,
        symbol: symbol.trim().toUpperCase(),
        name: name.trim(),
        market,
        broker,
        quantity: Number(quantity),
        price: Number(price),
        stop_loss: side === 'BUY' && stopLoss ? Number(stopLoss) : null,
        target_price: side === 'BUY' && targetPrice ? Number(targetPrice) : null,
        fees: Number(fees) || 0,
        executed_at: isoTime,
        linked_buy_id: side === 'SELL' && linkedBuyId ? linkedBuyId : null,
        setup_tag: setupTag,
        notes: notes.trim(),
      });
      await onRefreshTrades();
      setFeedback({
        type: 'success',
        message: `Logged ${side} ${quantity} ${symbol.trim().toUpperCase()} @ ${price} — encrypted & saved.`,
      });
      setNotes('');
      setLinkedBuyId('');
    } catch (err) {
      setFeedback({ type: 'error', message: err.message || 'Failed to save trade.' });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (tradeId) => {
    try {
      await api.deleteTrade(tradeId);
      await onRefreshTrades();
      setFeedback({ type: 'success', message: `Removed trade ${tradeId}.` });
    } catch (err) {
      setFeedback({ type: 'error', message: err.message || 'Failed to delete trade.' });
    }
  };

  const filteredTrades = useMemo(() => {
    return trades.filter((t) => {
      if (filterSide !== 'ALL' && t.side !== filterSide) return false;
      if (filterStatus !== 'ALL' && t.status !== filterStatus) return false;
      if (filterMarket !== 'ALL' && t.market !== filterMarket) return false;
      return true;
    });
  }, [trades, filterSide, filterStatus, filterMarket]);

  if (!user) {
    return (
      <section className="journal-guest-card">
        <div className="guest-icon">
          <Lock size={22} />
        </div>
        <h2>Private Buy &amp; Sell Trade Ledger</h2>
        <p>
          Create a free Meridian account to record your individual <strong>BUY</strong> and{' '}
          <strong>SELL</strong> equity executions across Japan (moomoo), US (moomoo), and India
          (Zerodha Kite), track live unrealized &amp; realized P&amp;L per currency, and sync your
          personal customizations in an AES-256-GCM encrypted Google Drive vault.
        </p>
        <div className="guest-actions">
          <button type="button" className="btn btn-primary" onClick={() => onOpenAuth('register')}>
            Create Free Account
          </button>
          <button type="button" className="btn" onClick={() => onOpenAuth('login')}>
            Sign In
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="journal-layout">
      {/* Top P&L Rollup by Currency */}
      <div className="journal-summary-grid">
        <div className="journal-kpi-card">
          <div className="kpi-label">Trader Vault</div>
          <div className="kpi-value">{user.username}</div>
          <div className="kpi-sub">
            <ShieldCheck size={12} style={{ verticalAlign: -2, marginRight: 4 }} />
            {user.drive_connected ? 'Google Drive AES-256-GCM' : 'Local Encrypted Vault'}
          </div>
        </div>
        <div className="journal-kpi-card">
          <div className="kpi-label">Logged Trades</div>
          <div className="kpi-value mono">{tradeData?.total_trades ?? 0}</div>
          <div className="kpi-sub">
            {tradeData?.open_positions ?? 0} open · {tradeData?.closed_trades ?? 0} exits
          </div>
        </div>
        <div className="journal-kpi-card">
          <div className="kpi-label">Closed Win Rate</div>
          <div className="kpi-value mono">
            {tradeData?.overall_win_rate_pct !== null && tradeData?.overall_win_rate_pct !== undefined
              ? `${tradeData.overall_win_rate_pct}%`
              : '—'}
          </div>
          <div className="kpi-sub">Based on realized SELL exits</div>
        </div>

        {(tradeData?.summaries || []).map((s) => (
          <div key={s.currency} className="journal-kpi-card">
            <div className="kpi-label">{s.currency} Total P&amp;L</div>
            <div className={`kpi-value mono ${s.total_pnl >= 0 ? 'pos' : 'neg'}`}>
              {formatCurrencySigned(s.total_pnl, s.currency_symbol, s.currency)}
            </div>
            <div className="kpi-sub mono">
              Real {formatCurrencySigned(s.realized_pnl, s.currency_symbol, s.currency)} · Unreal{' '}
              {formatCurrencySigned(s.unrealized_pnl, s.currency_symbol, s.currency)}
            </div>
          </div>
        ))}
      </div>

      {feedback && (
        <div className={`feedback-banner ${feedback.type}`} style={{ marginBottom: 12 }}>
          {feedback.message}
        </div>
      )}

      <div className="journal-workbench">
        {/* Left: Log Individual Buy / Sell Form */}
        <form onSubmit={handleSubmit} className="table-card journal-form-card">
          <div className="table-header-bar">
            <div className="table-title">Log Individual Equity Trade</div>
            <div className="side-toggle">
              <button
                type="button"
                className={`side-btn buy ${side === 'BUY' ? 'active' : ''}`}
                onClick={() => {
                  setSide('BUY');
                  setLinkedBuyId('');
                }}
              >
                <ArrowUpRight size={13} /> BUY
              </button>
              <button
                type="button"
                className={`side-btn sell ${side === 'SELL' ? 'active' : ''}`}
                onClick={() => setSide('SELL')}
              >
                <ArrowDownRight size={13} /> SELL
              </button>
            </div>
          </div>

          <div className="journal-form-body">
            {side === 'SELL' && openBuys.length > 0 && (
              <label className="field-label">
                <span>Link to Open BUY Position (auto-computes Realized P&amp;L)</span>
                <select value={linkedBuyId} onChange={(e) => handleLinkBuyChange(e.target.value)}>
                  <option value="">Standalone SELL (no linked BUY)</option>
                  {openBuys.map((b) => (
                    <option key={b.trade_id} value={b.trade_id}>
                      {b.symbol} · {b.remaining_quantity} sh left @ {b.currency_symbol}
                      {b.price} ({b.trade_id})
                    </option>
                  ))}
                </select>
              </label>
            )}

            <div className="form-grid-2">
              <label className="field-label">
                <span>Ticker Symbol</span>
                <input
                  type="text"
                  required
                  placeholder="NVDA, 6857.T, TRENT.NS"
                  value={symbol}
                  onChange={(e) => setSymbol(e.target.value)}
                />
              </label>
              <label className="field-label">
                <span>Market</span>
                <select value={market} onChange={(e) => handleMarketChange(e.target.value)}>
                  <option value="US">US (NYSE / NASDAQ · USD)</option>
                  <option value="JP">Japan (TSE · JPY)</option>
                  <option value="IN">India (NSE · INR)</option>
                </select>
              </label>
            </div>

            <div className="form-grid-3">
              <label className="field-label">
                <span>Quantity {market === 'JP' ? '(100-lot)' : ''}</span>
                <input
                  type="number"
                  required
                  min="1"
                  step={market === 'JP' ? '100' : '1'}
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                />
              </label>
              <label className="field-label">
                <span>Execution Price</span>
                <input
                  type="number"
                  required
                  step="any"
                  min="0.0001"
                  placeholder="0.00"
                  value={price}
                  onChange={(e) => setPrice(e.target.value)}
                />
              </label>
              <label className="field-label">
                <span>Fees / Brokerage</span>
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={fees}
                  onChange={(e) => setFees(e.target.value)}
                />
              </label>
            </div>

            {side === 'BUY' && (
              <div className="form-grid-2">
                <label className="field-label">
                  <span>Stop Loss (optional)</span>
                  <input
                    type="number"
                    step="any"
                    min="0.0001"
                    placeholder="ATR stop"
                    value={stopLoss}
                    onChange={(e) => setStopLoss(e.target.value)}
                  />
                </label>
                <label className="field-label">
                  <span>Target Price (optional)</span>
                  <input
                    type="number"
                    step="any"
                    min="0.0001"
                    placeholder="Target 1 / 2"
                    value={targetPrice}
                    onChange={(e) => setTargetPrice(e.target.value)}
                  />
                </label>
              </div>
            )}

            <div className="form-grid-2">
              <label className="field-label">
                <span>Broker</span>
                <select value={broker} onChange={(e) => setBroker(e.target.value)}>
                  <option value="moomoo">moomoo</option>
                  <option value="Zerodha Kite">Zerodha Kite</option>
                  <option value="Other">Other</option>
                </select>
              </label>
              <label className="field-label">
                <span>Setup Tag</span>
                <select value={setupTag} onChange={(e) => setSetupTag(e.target.value)}>
                  {SETUP_TAGS.map((tag) => (
                    <option key={tag} value={tag}>{tag}</option>
                  ))}
                </select>
              </label>
            </div>

            <label className="field-label">
              <span>Execution Date &amp; Time</span>
              <input
                type="datetime-local"
                value={executedAt}
                onChange={(e) => setExecutedAt(e.target.value)}
              />
            </label>

            <label className="field-label">
              <span>Trade Notes</span>
              <textarea
                rows={2}
                placeholder="Entry reason, RVOL, breakout level, exit discipline..."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </label>

            <button
              type="submit"
              className={`btn btn-sm ${side === 'BUY' ? 'btn-bull' : 'btn-bear'}`}
              disabled={saving}
              style={{ width: '100%' }}
            >
              <Plus size={14} />
              {saving ? 'Encrypting & Saving...' : `Record ${side} Execution`}
            </button>
          </div>
        </form>

        {/* Right: Individual Buy & Sell Ledger */}
        <div className="table-card">
          <div className="table-header-bar">
            <div>
              <div className="table-title">Individual Buy &amp; Sell Records</div>
              <div className="table-sub">Showing {filteredTrades.length} of {trades.length} encrypted records</div>
            </div>
            <div className="filter-group">
              <select className="compact-select" value={filterMarket} onChange={(e) => setFilterMarket(e.target.value)}>
                <option value="ALL">All Markets</option>
                <option value="JP">JP</option>
                <option value="US">US</option>
                <option value="IN">IN</option>
              </select>
              <select className="compact-select" value={filterSide} onChange={(e) => setFilterSide(e.target.value)}>
                <option value="ALL">Buy &amp; Sell</option>
                <option value="BUY">BUY Only</option>
                <option value="SELL">SELL Only</option>
              </select>
              <select className="compact-select" value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}>
                <option value="ALL">All Status</option>
                <option value="OPEN">OPEN</option>
                <option value="PARTIAL">PARTIAL</option>
                <option value="CLOSED">CLOSED</option>
              </select>
              <button type="button" className="btn btn-sm" onClick={onRefreshTrades} disabled={loading}>
                <RefreshCw size={12} className={loading ? 'spin' : ''} />
              </button>
              <a href={api.getTradesCsvUrl()} className="btn btn-sm" download>
                <Download size={12} /> CSV
              </a>
            </div>
          </div>

          <div className="table-scroll">
            <table className="screener-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Side</th>
                  <th>Symbol</th>
                  <th className="num">Qty</th>
                  <th className="num">Exec Price</th>
                  <th className="num">Live / Plan</th>
                  <th className="num">P&amp;L</th>
                  <th>Status</th>
                  <th className="num">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredTrades.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="empty-cell">
                      No trades logged yet. Record your first BUY or SELL execution on the left, or click
                      &ldquo;Log Buy&rdquo; from any stock in the Scanner.
                    </td>
                  </tr>
                ) : (
                  filteredTrades.map((t) => {
                    const pnlVal = t.side === 'SELL' ? t.realized_pnl : t.unrealized_pnl;
                    const pnlClass = pnlVal === null || pnlVal === undefined ? 'muted' : pnlVal >= 0 ? 'pos' : 'neg';
                    return (
                      <tr key={t.trade_id}>
                        <td className="mono" style={{ fontSize: 11 }}>
                          {t.executed_at ? t.executed_at.slice(0, 10) : '—'}
                        </td>
                        <td>
                          <span className={`side-pill ${t.side.toLowerCase()}`}>{t.side}</span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="link-btn mono"
                            onClick={() => onJumpToStock(t.symbol)}
                            style={{ fontWeight: 700 }}
                          >
                            {t.symbol}
                          </button>
                          <div className="cell-sub">{t.broker} · {t.setup_tag || t.market}</div>
                        </td>
                        <td className="num mono">
                          {t.quantity}
                          {t.side === 'BUY' && t.remaining_quantity !== t.quantity && (
                            <div className="cell-sub">{t.remaining_quantity} left</div>
                          )}
                        </td>
                        <td className="num mono">
                          {formatPrice(t.price, t.currency_symbol, t.market)}
                        </td>
                        <td className="num mono" style={{ fontSize: 11 }}>
                          {t.current_price ? formatPrice(t.current_price, t.currency_symbol, t.market) : '—'}
                          {t.stop_loss && (
                            <div className="cell-sub">SL {t.currency_symbol}{t.stop_loss}</div>
                          )}
                        </td>
                        <td className={`num mono ${pnlClass}`} style={{ fontWeight: 600 }}>
                          {formatCurrencySigned(pnlVal, t.currency_symbol, t.currency)}
                          {t.unrealized_pnl_pct !== null && t.unrealized_pnl_pct !== undefined && (
                            <div className="cell-sub">{formatSignedPct(t.unrealized_pnl_pct, 1)}</div>
                          )}
                        </td>
                        <td>
                          <span className={`status-pill status-${t.status.toLowerCase()}`}>{t.status}</span>
                        </td>
                        <td className="num">
                          <div className="row-actions">
                            {t.side === 'BUY' && t.remaining_quantity > 0 && (
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => handleQuickSellFromRow(t)}
                                title="Log Sell / Exit against this Buy"
                              >
                                Sell
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              onClick={() => handleDelete(t.trade_id)}
                              title="Delete trade record"
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}
