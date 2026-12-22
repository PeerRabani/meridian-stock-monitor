import { useState } from 'react';
import { ShieldCheck, Search, Plus, X, Download } from 'lucide-react';
import { api } from '../api';

const MARKET_OPTIONS = [
  { id: 'ALL', label: 'All Markets' },
  { id: 'JP', label: 'Japan · moomoo' },
  { id: 'US', label: 'US · moomoo' },
  { id: 'IN', label: 'India · Zerodha' },
];

const CAP_OPTIONS = [
  { id: 'ALL', label: 'Large + Mid Cap' },
  { id: 'LARGE', label: 'Large Cap Only' },
  { id: 'MID', label: 'Mid Cap Only' },
];

const SETUP_OPTIONS = [
  { id: 'ALL', label: 'All Setups' },
  { id: 'BREAKOUT', label: 'Breakout Confirmed' },
  { id: 'SQUEEZE', label: 'Squeeze / VCP' },
  { id: 'PRE', label: 'Pre-Breakout' },
  { id: 'RVOL', label: 'RVOL ≥ 1.5x' },
  { id: 'EARNINGS_SAFE', label: 'Earnings Safe (>14d)' },
];

export default function FilterToolbar({
  market,
  onMarketChange,
  capTier,
  onCapTierChange,
  setupFilter,
  onSetupFilterChange,
  searchQuery,
  onSearchChange,
  onAddTicker,
  addingTicker,
  feedback,
  onClearFeedback,
  watchlistOnly,
}) {
  const [newSymbol, setNewSymbol] = useState('');
  const [newMarket, setNewMarket] = useState('AUTO');

  const handleSubmit = async (e) => {
    e.preventDefault();
    const cleaned = newSymbol.trim();
    if (!cleaned) return;
    const ok = await onAddTicker(cleaned, newMarket === 'AUTO' ? null : newMarket);
    if (ok) setNewSymbol('');
  };

  return (
    <section className="toolbar-card" aria-label="Screener filters and ticker validation">
      <div className="toolbar-row">
        <div className="filter-group" role="group" aria-label="Market filter">
          {MARKET_OPTIONS.map((m) => (
            <button
              key={m.id}
              id={`filter-mkt-${m.id}`}
              type="button"
              className={`chip ${market === m.id ? 'active' : ''}`}
              onClick={() => onMarketChange(m.id)}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="filter-group" role="group" aria-label="Market cap tier filter">
          {CAP_OPTIONS.map((c) => (
            <button
              key={c.id}
              id={`filter-cap-${c.id}`}
              type="button"
              className={`chip ${capTier === c.id ? 'active' : ''}`}
              onClick={() => onCapTierChange(c.id)}
            >
              {c.label}
            </button>
          ))}
          <span
            className="cap-guard-badge"
            title="Hard gate excludes Small Caps (< $2B US, < ¥200B JP, < ₹15,000 Cr IN)"
          >
            <ShieldCheck size={13} />
            Small Caps Excluded
          </span>
        </div>
      </div>

      <div className="toolbar-row">
        <div className="filter-group" role="group" aria-label="Breakout setup filter">
          {SETUP_OPTIONS.map((s) => (
            <button
              key={s.id}
              id={`filter-setup-${s.id}`}
              type="button"
              className={`chip ${setupFilter === s.id ? 'active' : ''}`}
              onClick={() => onSetupFilterChange(s.id)}
            >
              {s.label}
            </button>
          ))}
        </div>

        <div className="search-add-group">
          <div className="input-box">
            <Search size={14} className="muted" />
            <input
              id="input-search-stocks"
              type="text"
              placeholder="Filter ticker, name, sector..."
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              style={{ width: 170 }}
            />
          </div>

          <form onSubmit={handleSubmit} className="search-add-group">
            <div className="input-box">
              <select
                id="select-add-market"
                value={newMarket}
                onChange={(e) => setNewMarket(e.target.value)}
                aria-label="Market for new ticker"
              >
                <option value="AUTO">Auto</option>
                <option value="US">US</option>
                <option value="JP">JP</option>
                <option value="IN">IN</option>
              </select>
              <input
                id="input-add-ticker"
                type="text"
                placeholder="Add ticker (e.g. 9984.T, SBIN)"
                value={newSymbol}
                onChange={(e) => setNewSymbol(e.target.value)}
                style={{ width: 180 }}
              />
            </div>
            <button
              id="btn-add-ticker"
              type="submit"
              className="btn btn-sm"
              disabled={addingTicker || !newSymbol.trim()}
            >
              <Plus size={14} />
              {addingTicker ? 'Checking Cap...' : 'Add'}
            </button>
          </form>

          <a
            id="btn-quick-export"
            className="btn btn-sm"
            href={api.getExportCsvUrl(market === 'IN' ? 'zerodha' : 'moomoo', {
              watchlistOnly,
            })}
            download
            title="Download CSV watchlist for active broker"
          >
            <Download size={13} />
            {market === 'IN' ? 'Zerodha CSV' : 'moomoo CSV'}
          </a>
        </div>
      </div>

      {feedback && (
        <div className={`feedback-banner ${feedback.type}`} role="status">
          <span>{feedback.message}</span>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={onClearFeedback}
            aria-label="Dismiss notification"
          >
            <X size={14} />
          </button>
        </div>
      )}
    </section>
  );
}
