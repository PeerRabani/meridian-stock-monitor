const API_BASE = '/api';

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) detail = data.detail;
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  getScreener: (params = {}) => {
    const qs = new URLSearchParams();
    if (params.market && params.market !== 'ALL') qs.set('market', params.market);
    if (params.cap_tier && !['ALL', 'LARGE_MID'].includes(params.cap_tier)) {
      qs.set('cap_tier', params.cap_tier);
    }
    if (params.include_small_caps !== undefined) {
      qs.set('include_small_caps', String(params.include_small_caps));
    }
    if (params.watchlist_only) qs.set('watchlist_only', 'true');
    const query = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/screener${query}`);
  },

  getSectors: (market = null) => {
    const query = market && market !== 'ALL' ? `?market=${encodeURIComponent(market)}` : '';
    return request(`/sectors${query}`);
  },

  refreshScan: (market = null, forceFundamentals = false) => {
    const qs = new URLSearchParams();
    if (market && market !== 'ALL') qs.set('market', market);
    if (forceFundamentals) qs.set('force_fundamentals', 'true');
    const query = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/scan/refresh${query}`, { method: 'POST' });
  },

  getStockDetail: (symbol) => request(`/stock/${encodeURIComponent(symbol)}`),

  addTicker: (symbol, market = null, allowSmallCap = true) =>
    request('/tickers', {
      method: 'POST',
      body: JSON.stringify({
        symbol,
        market: market && market !== 'ALL' ? market : null,
        allow_small_cap: allowSmallCap,
      }),
    }),

  deleteCustomTicker: (symbol) =>
    request(`/tickers/${encodeURIComponent(symbol)}`, { method: 'DELETE' }),

  updateWatchlist: (payload) =>
    request('/watchlist', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getBrokersStatus: () => request('/brokers/status'),
  getBrokerConfig: () => request('/brokers/config'),
  saveBrokerConfig: (payload) =>
    request('/brokers/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  getExportCsvUrl: (brokerId, { watchlistOnly = false, minScore = 0 } = {}) => {
    const qs = new URLSearchParams();
    if (watchlistOnly) qs.set('watchlist_only', 'true');
    if (minScore > 0) qs.set('min_score', String(minScore));
    const q = qs.toString() ? `?${qs.toString()}` : '';
    return `${API_BASE}/brokers/${brokerId}/export.csv${q}`;
  },
};
