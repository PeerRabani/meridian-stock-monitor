import { Fragment, useEffect, useState } from 'react';
import { Download, RefreshCw, Shield, ChevronDown, ChevronRight, Users } from 'lucide-react';
import { api } from '../api';
import { formatPrice, formatSignedPct } from '../utils/format';

function formatCurrencySigned(val, sym, currency) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  const num = Number(val);
  const sign = num > 0 ? '+' : num < 0 ? '-' : '';
  const abs = Math.abs(num);
  const decimals = currency === 'JPY' ? 0 : 2;
  return `${sign}${sym}${abs.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}`;
}

export default function DevAnalyticsPanel() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expandedUserId, setExpandedUserId] = useState(null);
  const [marketFilter, setMarketFilter] = useState('ALL');

  const loadAnalytics = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.getAdminAnalytics();
      setData(res);
    } catch (err) {
      setError(err.message || 'Failed to load developer analytics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAnalytics();
  }, []);

  if (loading && !data) {
    return <div className="empty-state">Decrypting master developer trade analytics...</div>;
  }

  if (error) {
    return <div className="feedback-banner error">{error}</div>;
  }

  if (!data) return null;

  return (
    <section className="journal-layout">
      <div className="dev-banner">
        <div className="dev-banner-left">
          <Shield size={16} />
          <div>
            <strong>Master Developer Analytics Vault</strong>
            <div className="cell-sub">
              Authorized only for master developer login · Storage:{' '}
              {data.drive_connected ? 'Encrypted Google Drive Vault' : 'Local Encrypted Fallback'} · Updated{' '}
              {data.generated_at}
            </div>
          </div>
        </div>
        <div className="filter-group">
          <button type="button" className="btn btn-sm" onClick={loadAnalytics} disabled={loading}>
            <RefreshCw size={13} className={loading ? 'spin' : ''} />
            Refresh
          </button>
          <a href={api.getAdminAnalyticsCsvUrl()} className="btn btn-primary btn-sm" download>
            <Download size={13} />
            Export All Users CSV
          </a>
        </div>
      </div>

      {/* Platform KPI Summary */}
      <div className="journal-summary-grid">
        <div className="journal-kpi-card">
          <div className="kpi-label">Registered Users</div>
          <div className="kpi-value mono">{data.total_users}</div>
          <div className="kpi-sub">{data.active_traders} active traders</div>
        </div>
        <div className="journal-kpi-card">
          <div className="kpi-label">Platform Trades</div>
          <div className="kpi-value mono">{data.total_trades}</div>
          <div className="kpi-sub">
            {data.open_positions} open · {data.closed_trades} closed exits
          </div>
        </div>
        <div className="journal-kpi-card">
          <div className="kpi-label">Platform Win Rate</div>
          <div className="kpi-value mono">
            {data.overall_win_rate_pct !== null && data.overall_win_rate_pct !== undefined
              ? `${data.overall_win_rate_pct}%`
              : '—'}
          </div>
          <div className="kpi-sub">Across all closed SELL exits</div>
        </div>
        {data.currency_totals.map((c) => (
          <div key={c.currency} className="journal-kpi-card">
            <div className="kpi-label">All Users · {c.currency} P&amp;L</div>
            <div className={`kpi-value mono ${c.total_pnl >= 0 ? 'pos' : 'neg'}`}>
              {formatCurrencySigned(c.total_pnl, c.currency_symbol, c.currency)}
            </div>
            <div className="kpi-sub mono">
              Real {formatCurrencySigned(c.realized_pnl, c.currency_symbol, c.currency)} · Unreal{' '}
              {formatCurrencySigned(c.unrealized_pnl, c.currency_symbol, c.currency)}
            </div>
          </div>
        ))}
      </div>

      {/* Per-User P&L & Trade Detail Table */}
      <div className="table-card">
        <div className="table-header-bar">
          <div className="table-title">
            <Users size={15} />
            Per-User Trade Performance &amp; P&amp;L Breakdown
          </div>
          <div className="filter-group">
            <select className="compact-select" value={marketFilter} onChange={(e) => setMarketFilter(e.target.value)}>
              <option value="ALL">All Markets (Trade Drilldown)</option>
              <option value="JP">Japan (TSE)</option>
              <option value="US">US (NYSE / NASDAQ)</option>
              <option value="IN">India (NSE)</option>
            </select>
          </div>
        </div>

        <div className="table-scroll">
          <table className="screener-table">
            <thead>
              <tr>
                <th></th>
                <th>User</th>
                <th>Joined</th>
                <th className="num">Trades (B/S)</th>
                <th className="num">Open / Closed</th>
                <th className="num">Win Rate</th>
                <th>Top Symbols</th>
                <th>Realized + Unrealized P&amp;L by Currency</th>
              </tr>
            </thead>
            <tbody>
              {data.users.length === 0 ? (
                <tr>
                  <td colSpan={8} className="empty-cell">No registered users yet.</td>
                </tr>
              ) : (
                data.users.map((u) => {
                  const isOpen = expandedUserId === u.user_id;
                  const filteredUserTrades = u.trades.filter(
                    (t) => marketFilter === 'ALL' || t.market === marketFilter
                  );
                  return (
                    <Fragment key={u.user_id}>
                      <tr onClick={() => setExpandedUserId(isOpen ? null : u.user_id)}>
                        <td style={{ width: 28 }}>
                          {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        </td>
                        <td>
                          <div style={{ fontWeight: 700 }}>
                            {u.username}{' '}
                            {u.is_admin && <span className="tag tag-market">MASTER DEV</span>}
                          </div>
                          <div className="cell-sub">{u.email}</div>
                        </td>
                        <td className="mono" style={{ fontSize: 11 }}>
                          {u.created_at ? u.created_at.slice(0, 10) : '—'}
                        </td>
                        <td className="num mono">
                          {u.total_trades} <span className="muted">({u.buy_count}B / {u.sell_count}S)</span>
                        </td>
                        <td className="num mono">
                          {u.open_positions} / {u.closed_trades}
                        </td>
                        <td className="num mono">
                          {u.win_rate_pct !== null && u.win_rate_pct !== undefined ? `${u.win_rate_pct}%` : '—'}
                        </td>
                        <td className="mono" style={{ fontSize: 11 }}>
                          {u.top_symbols.length ? u.top_symbols.join(', ') : '—'}
                        </td>
                        <td>
                          {u.summaries.length === 0 ? (
                            <span className="muted">No trades</span>
                          ) : (
                            <div className="dev-currency-pills">
                              {u.summaries.map((s) => (
                                <span
                                  key={s.currency}
                                  className={`mono dev-pnl-chip ${s.total_pnl >= 0 ? 'pos' : 'neg'}`}
                                >
                                  {s.currency}: {formatCurrencySigned(s.total_pnl, s.currency_symbol, s.currency)}
                                  <small className="muted">
                                    {' '}
                                    (R {formatCurrencySigned(s.realized_pnl, s.currency_symbol, s.currency)} / U{' '}
                                    {formatCurrencySigned(s.unrealized_pnl, s.currency_symbol, s.currency)})
                                  </small>
                                </span>
                              ))}
                            </div>
                          )}
                        </td>
                      </tr>

                      {isOpen && (
                        <tr className="dev-expand-row">
                          <td colSpan={8}>
                            <div className="dev-expand-inner">
                              <div className="dev-expand-title">
                                Trade Details for <strong>{u.username}</strong> ({filteredUserTrades.length} trades)
                              </div>
                              {filteredUserTrades.length === 0 ? (
                                <div className="muted" style={{ padding: '8px 0' }}>
                                  No trades matching filter.
                                </div>
                              ) : (
                                <table className="screener-table dev-subtable">
                                  <thead>
                                    <tr>
                                      <th>Date</th>
                                      <th>Side</th>
                                      <th>Symbol</th>
                                      <th>Broker</th>
                                      <th className="num">Qty</th>
                                      <th className="num">Exec Price</th>
                                      <th className="num">Live Price</th>
                                      <th className="num">Realized P&amp;L</th>
                                      <th className="num">Unrealized P&amp;L</th>
                                      <th>Status</th>
                                      <th>Setup / Notes</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {filteredUserTrades.map((t) => (
                                      <tr key={t.trade_id}>
                                        <td className="mono" style={{ fontSize: 11 }}>
                                          {t.executed_at ? t.executed_at.slice(0, 10) : '—'}
                                        </td>
                                        <td>
                                          <span className={`side-pill ${t.side.toLowerCase()}`}>{t.side}</span>
                                        </td>
                                        <td className="mono" style={{ fontWeight: 700 }}>{t.symbol}</td>
                                        <td>{t.broker}</td>
                                        <td className="num mono">{t.quantity}</td>
                                        <td className="num mono">
                                          {formatPrice(t.price, t.currency_symbol, t.market)}
                                        </td>
                                        <td className="num mono">
                                          {t.current_price ? formatPrice(t.current_price, t.currency_symbol, t.market) : '—'}
                                        </td>
                                        <td className={`num mono ${t.realized_pnl >= 0 ? 'pos' : 'neg'}`}>
                                          {formatCurrencySigned(t.realized_pnl, t.currency_symbol, t.currency)}
                                        </td>
                                        <td className={`num mono ${t.unrealized_pnl >= 0 ? 'pos' : 'neg'}`}>
                                          {formatCurrencySigned(t.unrealized_pnl, t.currency_symbol, t.currency)}
                                          {t.unrealized_pnl_pct !== null && t.unrealized_pnl_pct !== undefined
                                            ? ` (${formatSignedPct(t.unrealized_pnl_pct, 1)})`
                                            : ''}
                                        </td>
                                        <td>
                                          <span className={`status-pill status-${t.status.toLowerCase()}`}>{t.status}</span>
                                        </td>
                                        <td style={{ fontSize: 11 }}>
                                          {t.setup_tag}
                                          {t.notes ? ` · ${t.notes}` : ''}
                                        </td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              )}
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
