import {
  RefreshCw,
  Sun,
  Moon,
  Layers,
  Star,
  Link2,
  BarChart3,
  Briefcase,
  Shield,
  User,
} from 'lucide-react';
import { formatSignedPct, formatTimeAgo } from '../utils/format';

export default function TopBar({
  activeTab,
  onTabChange,
  watchlistCount,
  openTradesCount = 0,
  benchmarks,
  selectedMarket,
  onSelectMarket,
  lastRefreshed,
  refreshing,
  onRefresh,
  theme,
  onToggleTheme,
  user,
  onOpenAuth,
}) {
  return (
    <header className="topbar">
      <div className="topbar-main">
        <div className="brand-group">
          <div className="brand">
            <div className="brand-mark" aria-hidden="true">M</div>
            <div>
              <div className="brand-title-row">
                <h1 className="brand-title">Meridian</h1>
                <span className="brand-signature">by Peer Rabani</span>
              </div>
              <div className="brand-sub">JP · US · IN Breakout Desk</div>
            </div>
          </div>

          <nav className="nav-tabs" aria-label="Primary navigation">
            <button
              id="nav-scanner"
              type="button"
              className={`nav-tab ${activeTab === 'scanner' ? 'active' : ''}`}
              onClick={() => onTabChange('scanner')}
            >
              <Layers size={14} />
              Scanner
            </button>
            <button
              id="nav-sectors"
              type="button"
              className={`nav-tab ${activeTab === 'sectors' ? 'active' : ''}`}
              onClick={() => onTabChange('sectors')}
            >
              <BarChart3 size={14} />
              Sectors &amp; Flow
            </button>
            <button
              id="nav-trades"
              type="button"
              className={`nav-tab ${activeTab === 'trades' ? 'active' : ''}`}
              onClick={() => onTabChange('trades')}
            >
              <Briefcase size={14} />
              My Trades
              {user && <span className="nav-count">{openTradesCount}</span>}
            </button>
            <button
              id="nav-watchlist"
              type="button"
              className={`nav-tab ${activeTab === 'watchlist' ? 'active' : ''}`}
              onClick={() => onTabChange('watchlist')}
            >
              <Star size={14} />
              Watchlist
              <span className="nav-count">{watchlistCount}</span>
            </button>
            <button
              id="nav-brokers"
              type="button"
              className={`nav-tab ${activeTab === 'brokers' ? 'active' : ''}`}
              onClick={() => onTabChange('brokers')}
            >
              <Link2 size={14} />
              Broker Hub
            </button>
            {user?.is_admin && (
              <button
                id="nav-dev-analytics"
                type="button"
                className={`nav-tab nav-tab-dev ${activeTab === 'dev' ? 'active' : ''}`}
                onClick={() => onTabChange('dev')}
              >
                <Shield size={14} />
                Dev Analytics
              </button>
            )}
          </nav>
        </div>

        <div className="topbar-actions">
          <span className="last-sync mono" title={lastRefreshed || ''}>
            Synced {formatTimeAgo(lastRefreshed)}
          </span>
          <button
            id="btn-refresh-scan"
            type="button"
            className="btn btn-primary btn-sm"
            onClick={onRefresh}
            disabled={refreshing}
          >
            <RefreshCw size={14} className={refreshing ? 'spin' : ''} />
            {refreshing ? 'Scanning...' : 'Live Refresh'}
          </button>
          <button
            id="btn-toggle-theme"
            type="button"
            className="btn btn-sm"
            onClick={onToggleTheme}
            aria-label="Toggle dark or light theme"
            title={theme === 'dark' ? 'Switch to Light Desk' : 'Switch to Dark Ink'}
          >
            {theme === 'dark' ? <Sun size={14} /> : <Moon size={14} />}
            <span>{theme === 'dark' ? 'Light' : 'Dark'}</span>
          </button>
          <button
            id="btn-user-account"
            type="button"
            className={`btn btn-sm ${user ? 'btn-user-signed' : ''}`}
            onClick={() => onOpenAuth(user ? 'account' : 'login')}
            title={user ? `Signed in as ${user.username} (${user.email})` : 'Sign in or create encrypted account'}
          >
            <User size={14} />
            <span>{user ? user.username : 'Sign In'}</span>
          </button>
        </div>
      </div>

      <div className="market-strip">
        <div className="market-strip-inner">
          {benchmarks.map((bm) => {
            const bmKey = bm.benchmark_id || bm.market;
            const isSelected = activeTab !== 'brokers' && selectedMarket === bmKey;
            const chg = bm.benchmark_change_1d_pct;
            const chgClass = chg === null || chg === undefined ? 'muted' : chg >= 0 ? 'pos' : 'neg';
            return (
              <button
                key={bmKey}
                id={`bm-pill-${bmKey}`}
                type="button"
                className={`benchmark-pill ${isSelected ? 'active' : ''}`}
                onClick={() => {
                  if (activeTab === 'brokers') onTabChange('scanner');
                  onSelectMarket(selectedMarket === bmKey ? 'ALL' : bmKey);
                }}
              >
                <div className="bm-left">
                  <div className="bm-title-row">
                    <span className={`session-dot ${bm.is_open ? 'open' : 'closed'}`} />
                    <span>{bm.benchmark_name}</span>
                    <span className="tag tag-market">{bm.broker_name}</span>
                  </div>
                  <div className="bm-meta">
                    {bm.exchange} · {bm.local_time} · {bm.breakout_count} setups
                  </div>
                </div>
                <div className="bm-right">
                  <div className="bm-price mono">
                    {bm.benchmark_price ? bm.benchmark_price.toLocaleString(undefined, { maximumFractionDigits: 1 }) : '—'}
                  </div>
                  <div className={`bm-chg mono ${chgClass}`}>
                    {chg !== null && chg !== undefined ? formatSignedPct(chg, 2) : '—'}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </header>
  );
}
