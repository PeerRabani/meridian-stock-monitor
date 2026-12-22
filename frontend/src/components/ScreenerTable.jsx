import { useState } from 'react';
import { Star, ArrowUpDown, Flame, Activity } from 'lucide-react';
import { formatPrice, formatSignedPct, formatNumber, scoreTierClass } from '../utils/format';

function getSortValue(stock, key) {
  switch (key) {
    case 'symbol':
      return stock.symbol;
    case 'price':
      return stock.price;
    case 'change_1d':
      return stock.change_1d_pct;
    case 'pivot':
      return stock.technicals.pct_from_20d_high;
    case 'rvol':
      return stock.technicals.rvol;
    case 'rsi':
      return stock.technicals.rsi14;
    case 'rs':
      return stock.relative_strength.rs_rating;
    case 'eps':
      return stock.fundamentals.earnings_growth_pct ?? -999;
    case 'score':
    default:
      return stock.score.total;
  }
}

export default function ScreenerTable({
  stocks,
  selectedSymbol,
  onSelectStock,
  onToggleWatchlist,
  loading,
}) {
  const [sortKey, setSortKey] = useState('score');
  const [sortDir, setSortDir] = useState('desc');

  const handleSort = (key) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortKey(key);
      setSortDir('desc');
    }
  };

  const sorted = [...stocks].sort((a, b) => {
    const va = getSortValue(a, sortKey);
    const vb = getSortValue(b, sortKey);
    if (typeof va === 'string' && typeof vb === 'string') {
      return sortDir === 'asc' ? va.localeCompare(vb) : vb.localeCompare(va);
    }
    return sortDir === 'asc' ? va - vb : vb - va;
  });

  const breakoutCount = stocks.filter(
    (s) => s.stage === 'BREAKOUT_CONFIRMED' || s.stage === 'SQUEEZE_COIL' || s.stage === 'PRE_BREAKOUT'
  ).length;

  return (
    <section className="table-card" aria-label="Breakout screener results">
      <div className="table-header-bar">
        <div className="table-title">
          <span>Breakout Screener</span>
          <span className="table-sub mono">
            {stocks.length} stocks · {breakoutCount} active breakout/squeeze setups
          </span>
        </div>
        <span className="table-sub">Click any row for chart, 4-pillar breakdown &amp; position sizer</span>
      </div>

      {loading && stocks.length === 0 ? (
        <div className="empty-state">
          <p>Scanning Tokyo (TSE), US (NYSE/NASDAQ), and India (NSE) equities...</p>
        </div>
      ) : sorted.length === 0 ? (
        <div className="empty-state">
          <p>No stocks match your current filters. Try clearing a setup filter or toggling Small Caps.</p>
        </div>
      ) : (
        <div className="table-scroll">
          <table className="screener-table">
            <thead>
              <tr>
                <th style={{ width: 28 }} aria-label="Watchlist" />
                <th className="sortable" onClick={() => handleSort('symbol')}>
                  Stock <ArrowUpDown size={10} />
                </th>
                <th className="num sortable" onClick={() => handleSort('price')}>
                  Price / 1D
                </th>
                <th className="sortable" onClick={() => handleSort('pivot')}>
                  Stage / Pivot
                </th>
                <th className="num sortable" onClick={() => handleSort('rvol')}>
                  RVOL / Coil
                </th>
                <th className="num sortable" onClick={() => handleSort('rs')}>
                  RS / RSI
                </th>
                <th className="num sortable" onClick={() => handleSort('eps')}>
                  Fundamentals
                </th>
                <th className="num sortable" onClick={() => handleSort('score')}>
                  Score
                </th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((s) => {
                const isSelected = s.symbol === selectedSymbol;
                const chgClass = s.change_1d_pct >= 0 ? 'pos' : 'neg';
                const rvolClass =
                  s.technicals.rvol >= 1.5 ? 'pos' : s.technicals.rvol >= 1.1 ? '' : 'muted';
                const earnClass =
                  s.fundamentals.earnings_risk === 'IMMINENT'
                    ? 'neg'
                    : s.fundamentals.earnings_risk === 'CAUTION'
                      ? 'warn'
                      : 'muted';
                const tierCls = scoreTierClass(s.score.total);
                const capCls =
                  s.cap_tier === 'LARGE'
                    ? 'tag-large'
                    : s.cap_tier === 'MID'
                      ? 'tag-mid'
                      : 'tag-small';
                const capShort = s.cap_tier === 'LARGE' ? 'LG' : s.cap_tier === 'MID' ? 'MD' : 'SM';

                return (
                  <tr
                    key={s.symbol}
                    id={`row-${s.symbol.replace(/[^a-zA-Z0-9]/g, '_')}`}
                    className={isSelected ? 'selected' : ''}
                    onClick={() => onSelectStock(s.symbol)}
                  >
                    <td
                      onClick={(e) => {
                        e.stopPropagation();
                        onToggleWatchlist(s);
                      }}
                    >
                      <button
                        type="button"
                        className={`star-btn ${s.in_watchlist ? 'starred' : ''}`}
                        aria-label={s.in_watchlist ? `Remove ${s.symbol} from watchlist` : `Add ${s.symbol} to watchlist`}
                      >
                        <Star size={14} fill={s.in_watchlist ? 'currentColor' : 'none'} />
                      </button>
                    </td>

                    <td>
                      <div className="stock-cell">
                        <div className="stock-sym-row">
                          <span className="stock-symbol">{s.symbol}</span>
                          <span className="tag tag-market">{s.market}</span>
                          <span className={`tag ${capCls}`}>{capShort}</span>
                        </div>
                        <span className="stock-name" title={`${s.name} · ${s.sector} · ${s.fundamentals.market_cap_formatted}`}>
                          {s.name} · {s.fundamentals.market_cap_formatted}
                        </span>
                      </div>
                    </td>

                    <td className="num">
                      <div className="mono" style={{ fontWeight: 600 }}>
                        {formatPrice(s.price, s.currency_symbol, s.market)}
                      </div>
                      <div className={`mono ${chgClass}`} style={{ fontSize: 11, fontWeight: 600 }}>
                        {formatSignedPct(s.change_1d_pct, 2)}
                      </div>
                    </td>

                    <td>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                        <span className={`stage-badge stage-${s.stage}`}>
                          {s.stage === 'BREAKOUT_CONFIRMED' && <Flame size={11} />}
                          {s.stage === 'SQUEEZE_COIL' && <Activity size={11} />}
                          {s.stage_label}
                        </span>
                        <span className="mono muted" style={{ fontSize: 10.5 }}>
                          20D {formatSignedPct(s.technicals.pct_from_20d_high, 1)}
                        </span>
                      </div>
                    </td>

                    <td className="num">
                      <div className={`mono ${rvolClass}`} style={{ fontWeight: 700 }}>
                        {s.technicals.rvol.toFixed(2)}x
                      </div>
                      <div className="mono muted" style={{ fontSize: 10.5 }}>
                        {s.technicals.squeeze_fired
                          ? 'SQZ Fired'
                          : s.technicals.squeeze_on
                            ? `SQZ ${s.technicals.squeeze_bars}d`
                            : `VCP ${Math.round(s.technicals.vcp_tightness)}`}
                      </div>
                    </td>

                    <td className="num">
                      <div
                        className={`mono ${s.relative_strength.rs_rating >= 75 ? 'pos' : ''}`}
                        style={{ fontWeight: 700 }}
                      >
                        RS {s.relative_strength.rs_rating}
                      </div>
                      <div className="mono muted" style={{ fontSize: 10.5 }}>
                        RSI {formatNumber(s.technicals.rsi14, 0)} · {s.technicals.ema_stack_aligned ? 'EMA✓' : `ADX ${formatNumber(s.technicals.adx14, 0)}`}
                      </div>
                    </td>

                    <td className="num">
                      <div className="mono" style={{ fontSize: 11.5 }}>
                        EPS{' '}
                        <span
                          className={
                            (s.fundamentals.earnings_growth_pct ?? 0) >= 10
                              ? 'pos'
                              : (s.fundamentals.earnings_growth_pct ?? 0) < 0
                                ? 'neg'
                                : ''
                          }
                        >
                          {s.fundamentals.earnings_growth_pct !== null
                            ? formatSignedPct(s.fundamentals.earnings_growth_pct, 0)
                            : '—'}
                        </span>
                        {' · '}ROE {formatNumber(s.fundamentals.roe_pct, 0, '%')}
                      </div>
                      <div className={`mono ${earnClass}`} style={{ fontSize: 10.5 }}>
                        P/E {formatNumber(s.fundamentals.forward_pe ?? s.fundamentals.trailing_pe, 1)}
                        {s.fundamentals.days_to_earnings !== null
                          ? ` · Ern ${s.fundamentals.days_to_earnings}d`
                          : ''}
                      </div>
                    </td>

                    <td className="num">
                      <div className="score-cell">
                        <span className={`score-num ${tierCls}`}>{s.score.total}</span>
                        <div className="score-track">
                          <div
                            className={`score-fill ${tierCls}`}
                            style={{ width: `${s.score.total}%` }}
                          />
                        </div>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
