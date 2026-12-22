import { useEffect, useState } from 'react';
import { Download, CheckCircle2, AlertCircle, Save, ShieldCheck } from 'lucide-react';
import { api } from '../api';

export default function BrokerHub({ benchmarks, brokerConfig, onConfigSaved }) {
  const [statuses, setStatuses] = useState([]);
  const [form, setForm] = useState(
    brokerConfig || {
      moomoo_host: '127.0.0.1',
      moomoo_port: 11111,
      moomoo_enabled: false,
      zerodha_api_key_set: false,
      zerodha_enabled: false,
      default_capital_us: 25000,
      default_capital_jp: 3000000,
      default_capital_in: 1000000,
      default_risk_pct: 1.0,
    }
  );
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');
  const [minExportScore, setMinExportScore] = useState(60);

  const loadStatuses = async () => {
    try {
      const data = await api.getBrokersStatus();
      setStatuses(data);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadStatuses();
  }, []);

  useEffect(() => {
    if (brokerConfig) setForm(brokerConfig);
  }, [brokerConfig]);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg('');
    try {
      const updated = await api.saveBrokerConfig(form);
      onConfigSaved(updated);
      await loadStatuses();
      setSavedMsg('Broker connector & position sizing defaults saved.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <div className="hub-grid">
        {statuses.map((b) => (
          <section key={b.broker_id} className="hub-card">
            <div className="hub-header">
              <div>
                <h2 className="hub-title">{b.name}</h2>
                <div className="detail-subtitle">
                  Markets: {b.markets.join(', ')} · SDK: <code className="mono">{b.sdk_package}</code>
                </div>
              </div>
              <span
                className={`stage-badge ${
                  b.connected ? 'stage-BREAKOUT_CONFIRMED' : 'stage-SQUEEZE_COIL'
                }`}
              >
                {b.connected ? <CheckCircle2 size={12} /> : <AlertCircle size={12} />}
                {b.mode === 'LIVE_API_CONNECTED'
                  ? 'Live API Connected'
                  : b.mode === 'DEEP_LINK_AND_CSV'
                    ? 'Deep-Link + CSV Active'
                    : 'Gateway Offline (Fallback Active)'}
              </span>
            </div>

            <p style={{ margin: 0, fontSize: 13, color: 'var(--ink-secondary)' }}>{b.details}</p>

            <div className="broker-bar">
              <a
                id={`btn-export-${b.broker_id}-all`}
                className="btn btn-primary btn-sm"
                href={api.getExportCsvUrl(b.broker_id, { minScore: minExportScore })}
                download
              >
                <Download size={13} />
                Export Score ≥ {minExportScore} CSV
              </a>
              <a
                id={`btn-export-${b.broker_id}-wl`}
                className="btn btn-sm"
                href={api.getExportCsvUrl(b.broker_id, { watchlistOnly: true })}
                download
              >
                <Download size={13} />
                Export Watchlist CSV
              </a>
            </div>

            <div>
              <h3 className="section-heading">Optional Live API Upgrade Path</h3>
              <ol className="hub-steps">
                {b.setup_steps.map((step, idx) => (
                  <li key={idx}>{step}</li>
                ))}
              </ol>
            </div>
          </section>
        ))}
      </div>

      {/* Connector & Position Sizer Settings */}
      <div className="hub-grid">
        <section className="hub-card">
          <div className="hub-header">
            <div>
              <h2 className="hub-title">Connector &amp; Risk Sizing Defaults</h2>
              <div className="detail-subtitle">
                Configure modular moomoo OpenD / Zerodha Kite toggles and default capital per market.
              </div>
            </div>
          </div>

          <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="sizer-inputs">
              <label className="field-label" htmlFor="cfg-moomoo-host">
                moomoo OpenD Host
                <input
                  id="cfg-moomoo-host"
                  type="text"
                  value={form.moomoo_host}
                  onChange={(e) => setForm({ ...form, moomoo_host: e.target.value })}
                />
              </label>
              <label className="field-label" htmlFor="cfg-moomoo-port">
                OpenD Port
                <input
                  id="cfg-moomoo-port"
                  type="number"
                  value={form.moomoo_port}
                  onChange={(e) => setForm({ ...form, moomoo_port: Number(e.target.value) })}
                />
              </label>
            </div>

            <div className="filter-group">
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
                <input
                  id="chk-moomoo-enabled"
                  type="checkbox"
                  checked={form.moomoo_enabled}
                  onChange={(e) => setForm({ ...form, moomoo_enabled: e.target.checked })}
                />
                Probe moomoo OpenD Gateway
              </label>
              <label
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 6,
                  fontSize: 13,
                  marginLeft: 14,
                }}
              >
                <input
                  id="chk-zerodha-enabled"
                  type="checkbox"
                  checked={form.zerodha_enabled}
                  onChange={(e) => setForm({ ...form, zerodha_enabled: e.target.checked })}
                />
                Check Zerodha Kite Connect Env Keys
              </label>
            </div>

            <div className="kv-grid">
              <label className="field-label" htmlFor="cfg-cap-us">
                US Capital (USD)
                <input
                  id="cfg-cap-us"
                  type="number"
                  value={form.default_capital_us}
                  onChange={(e) => setForm({ ...form, default_capital_us: Number(e.target.value) })}
                />
              </label>
              <label className="field-label" htmlFor="cfg-cap-jp">
                Japan Capital (JPY)
                <input
                  id="cfg-cap-jp"
                  type="number"
                  value={form.default_capital_jp}
                  onChange={(e) => setForm({ ...form, default_capital_jp: Number(e.target.value) })}
                />
              </label>
              <label className="field-label" htmlFor="cfg-cap-in">
                India Capital (INR)
                <input
                  id="cfg-cap-in"
                  type="number"
                  value={form.default_capital_in}
                  onChange={(e) => setForm({ ...form, default_capital_in: Number(e.target.value) })}
                />
              </label>
            </div>

            <div className="sizer-inputs">
              <label className="field-label" htmlFor="cfg-risk-pct">
                Default Risk / Swing Trade (%)
                <input
                  id="cfg-risk-pct"
                  type="number"
                  step="0.25"
                  min="0.25"
                  max="5"
                  value={form.default_risk_pct}
                  onChange={(e) => setForm({ ...form, default_risk_pct: Number(e.target.value) })}
                />
              </label>
              <label className="field-label" htmlFor="cfg-export-score">
                CSV Export Min Score
                <input
                  id="cfg-export-score"
                  type="number"
                  min="0"
                  max="100"
                  value={minExportScore}
                  onChange={(e) => setMinExportScore(Number(e.target.value))}
                />
              </label>
            </div>

            <div className="notes-footer">
              <span className="pos" style={{ fontSize: 12 }}>
                {savedMsg}
              </span>
              <button id="btn-save-broker-cfg" type="submit" className="btn btn-primary btn-sm" disabled={saving}>
                <Save size={13} />
                {saving ? 'Saving...' : 'Save Settings'}
              </button>
            </div>
          </form>
        </section>

        <section className="hub-card">
          <div className="hub-header">
            <div>
              <h2 className="hub-title">Market-Cap Tier Policy (Small Caps Optional)</h2>
              <div className="detail-subtitle">
                Default view screens Large + Mid Caps; enable Small Caps anytime in the Scanner toolbar.
              </div>
            </div>
            <span className="cap-guard-badge">
              <ShieldCheck size={13} />
              Configurable
            </span>
          </div>

          <div className="table-scroll">
            <table className="policy-table">
              <thead>
                <tr>
                  <th>Market</th>
                  <th>Broker</th>
                  <th>Large Cap</th>
                  <th>Mid Cap</th>
                  <th>Small Cap</th>
                  <th>Lot</th>
                </tr>
              </thead>
              <tbody>
                {benchmarks
                  .filter((bm) => !bm.filter_exchange)
                  .map((bm) => (
                    <tr key={bm.market}>
                      <td style={{ fontWeight: 700 }}>{bm.market === 'US' ? 'US' : bm.name}</td>
                      <td>{bm.broker_name.replace(' Kite', '')}</td>
                      <td className="mono">{bm.large_cap_label}</td>
                      <td className="mono">{bm.mid_cap_label}</td>
                      <td className="mono warn">{bm.small_cap_label || bm.small_cap_rule}</td>
                      <td className="mono">{bm.lot_size} sh</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>

          <p style={{ margin: 0, fontSize: 12.5, color: 'var(--ink-secondary)' }}>
            When adding a custom ticker, Meridian classifies live market cap (`price × shares
            outstanding`) automatically. Small Caps are hidden by default and can be enabled via
            the <strong>Small Caps: ON</strong> toggle or <strong>Small Only</strong> filter.
          </p>
        </section>
      </div>
    </div>
  );
}
