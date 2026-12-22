import { useEffect, useRef, useState } from 'react';
import { Search, Plus, X, Download, SlidersHorizontal, Database } from 'lucide-react';
import { api } from '../api';

const MARKET_OPTIONS = [
  { id: 'ALL', label: 'All Markets' },
  { id: 'JP', label: 'Japan · moomoo' },
  { id: 'US', label: 'US · moomoo' },
  { id: 'NASDAQ', label: 'NASDAQ · moomoo' },
  { id: 'IN', label: 'India · Zerodha' },
];

const CAP_OPTIONS = [
  { id: 'LARGE_MID', label: 'Large + Mid' },
  { id: 'ALL', label: 'All Caps (+Small)' },
  { id: 'LARGE', label: 'Large Only' },
  { id: 'MID', label: 'Mid Only' },
  { id: 'SMALL', label: 'Small Only' },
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
  directoryStats,
}) {
  const [newSymbol, setNewSymbol] = useState('');
  const [newMarket, setNewMarket] = useState('AUTO');
  const [suggestions, setSuggestions] = useState([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const wrapRef = useRef(null);

  const smallCapsIncluded = capTier === 'ALL' || capTier === 'SMALL';

  useEffect(() => {
    const q = newSymbol.trim();
    if (q.length < 2) {
      setSuggestions([]);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const res = await api.searchDirectory({
          q,
          market: newMarket === 'AUTO' ? null : newMarket,
          limit: 10,
        });
        setSuggestions(res.items || []);
        setShowDropdown(true);
      } catch {
        setSuggestions([]);
      }
    }, 180);
    return () => clearTimeout(timer);
  }, [newSymbol, newMarket]);

  useEffect(() => {
    const onDocClick = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setShowDropdown(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const cleaned = newSymbol.trim();
    if (!cleaned) return;
    setShowDropdown(false);
    const ok = await onAddTicker(cleaned, newMarket === 'AUTO' ? null : newMarket, true);
    if (ok) setNewSymbol('');
  };

  const handlePickSuggestion = async (item) => {
    setShowDropdown(false);
    setNewSymbol('');
    await onAddTicker(item.symbol, item.market, true);
  };

  return (
    <section className="toolbar-card" aria-label="Screener filters and global public directory search">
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
          <button
            id="toggle-small-caps"
            type="button"
            className={`cap-toggle-badge ${smallCapsIncluded ? 'enabled' : ''}`}
            onClick={() => onCapTierChange(smallCapsIncluded ? 'LARGE_MID' : 'ALL')}
            title="Toggle Small Cap inclusion across Japan (< ¥200B), US (< $2B), and India (< ₹15,000 Cr)"
          >
            <SlidersHorizontal size={12} />
            {smallCapsIncluded ? 'Small Caps: ON' : 'Small Caps: OFF'}
          </button>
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
              placeholder="Filter table..."
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              style={{ width: 130 }}
            />
          </div>

          <div ref={wrapRef} className="autocomplete-wrap">
            <form onSubmit={handleSubmit} className="search-add-group">
              <div className="input-box">
                <select
                  id="select-add-market"
                  value={newMarket}
                  onChange={(e) => setNewMarket(e.target.value)}
                  aria-label="Market for directory search"
                >
                  <option value="AUTO">All</option>
                  <option value="JP">JP</option>
                  <option value="US">US</option>
                  <option value="IN">IN</option>
                </select>
                <input
                  id="input-add-ticker"
                  type="text"
                  autoComplete="off"
                  placeholder={
                    directoryStats
                      ? `Search ${directoryStats.total.toLocaleString()} stocks (e.g. Nintendo, SBIN)...`
                      : 'Search & scan any stock...'
                  }
                  value={newSymbol}
                  onFocus={() => suggestions.length > 0 && setShowDropdown(true)}
                  onChange={(e) => setNewSymbol(e.target.value)}
                  style={{ width: 230 }}
                />
              </div>
              <button
                id="btn-add-ticker"
                type="submit"
                className="btn btn-sm"
                disabled={addingTicker || !newSymbol.trim()}
              >
                <Plus size={14} />
                {addingTicker ? 'Scanning...' : 'Scan'}
              </button>
            </form>

            {showDropdown && suggestions.length > 0 && (
              <div className="autocomplete-menu" role="listbox">
                <div className="autocomplete-head">
                  <span>
                    <Database size={11} style={{ marginRight: 4, verticalAlign: '-1px' }} />
                    Public Exchange Directory ({directoryStats?.total?.toLocaleString() || '11,000+'} stocks)
                  </span>
                  <span>Click to live scan</span>
                </div>
                {suggestions.map((item) => (
                  <button
                    key={item.symbol}
                    type="button"
                    className="autocomplete-item"
                    onClick={() => handlePickSuggestion(item)}
                  >
                    <div>
                      <div className="stock-sym-row">
                        <span className="stock-symbol">{item.symbol}</span>
                        <span className="tag tag-market">{item.exchange}</span>
                        <span
                          className={`tag ${
                            (item.cap_tier || item.default_cap_tier) === 'LARGE'
                              ? 'tag-large'
                              : (item.cap_tier || item.default_cap_tier) === 'MID'
                                ? 'tag-mid'
                                : 'tag-small'
                          }`}
                        >
                          {(item.cap_tier || item.default_cap_tier) === 'LARGE'
                            ? 'LG'
                            : (item.cap_tier || item.default_cap_tier) === 'MID'
                              ? 'MD'
                              : 'SM'}
                        </span>
                      </div>
                      <div className="muted" style={{ fontSize: 11 }}>
                        {item.name} · {item.sector}
                      </div>
                    </div>
                    <span className={`mono ${item.is_scanned ? 'pos' : 'muted'}`} style={{ fontSize: 11, fontWeight: 600 }}>
                      {item.is_scanned ? `Score ${item.score}` : '+ Scan'}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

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
