import { useEffect, useState } from 'react';
import { X, Lock, ShieldCheck, LogOut, Save, User, Mail, KeyRound } from 'lucide-react';
import { api } from '../api';

function passwordStrength(pw) {
  if (!pw) return { label: '', level: 0 };
  let score = 0;
  if (pw.length >= 8) score += 1;
  if (pw.length >= 12) score += 1;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score += 1;
  if (/[0-9]/.test(pw) || /[^A-Za-z0-9]/.test(pw)) score += 1;
  if (score <= 1) return { label: 'Weak', level: 1 };
  if (score === 2) return { label: 'Fair', level: 2 };
  if (score === 3) return { label: 'Good', level: 3 };
  return { label: 'Strong', level: 4 };
}

export default function AuthModal({
  open,
  initialMode = 'login',
  user,
  vaultInfo,
  onClose,
  onAuthSuccess,
  onLogout,
  onSaveCustomizations,
}) {
  const [mode, setMode] = useState(initialMode); // 'login' | 'register'
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  // Customization form when signed in
  const [prefs, setPrefs] = useState({
    theme: 'dark',
    default_market: 'ALL',
    default_cap_tier: 'LARGE_MID',
    default_setup_filter: 'ALL',
    risk_pct: 1.0,
    capital_jp: 3000000,
    capital_us: 25000,
    capital_in: 1000000,
  });

  useEffect(() => {
    if (open) {
      setMode(initialMode);
      setError('');
      setNotice('');
      setPassword('');
      setConfirmPassword('');
    }
  }, [open, initialMode]);

  useEffect(() => {
    if (user?.customizations) {
      setPrefs({
        theme: user.customizations.theme || 'dark',
        default_market: user.customizations.default_market || 'ALL',
        default_cap_tier: user.customizations.default_cap_tier || 'LARGE_MID',
        default_setup_filter: user.customizations.default_setup_filter || 'ALL',
        risk_pct: user.customizations.risk_pct ?? 1.0,
        capital_jp: user.customizations.capital_jp ?? 3000000,
        capital_us: user.customizations.capital_us ?? 25000,
        capital_in: user.customizations.capital_in ?? 1000000,
      });
    }
  }, [user]);

  if (!open) return null;

  const strength = passwordStrength(password);

  const handleAuthSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');

    if (mode === 'register') {
      if (password !== confirmPassword) {
        setError('Passwords do not match.');
        return;
      }
      if (password.length < 8) {
        setError('Password must be at least 8 characters.');
        return;
      }
    }

    setSubmitting(true);
    try {
      const profile =
        mode === 'register'
          ? await api.register({ username: username.trim(), email: email.trim(), password })
          : await api.login({ identifier: identifier.trim(), password });
      onAuthSuccess(profile);
      onClose();
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handlePrefsSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError('');
    setNotice('');
    try {
      await onSaveCustomizations({
        ...prefs,
        risk_pct: Number(prefs.risk_pct) || 1.0,
        capital_jp: Number(prefs.capital_jp) || 3000000,
        capital_us: Number(prefs.capital_us) || 25000,
        capital_in: Number(prefs.capital_in) || 1000000,
      });
      setNotice('Customizations encrypted and saved to your vault.');
    } catch (err) {
      setError(err.message || 'Failed to save customizations.');
    } finally {
      setSubmitting(false);
    }
  };

  const driveConnected = user ? user.drive_connected : vaultInfo?.drive_connected;

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Account and Encrypted Vault">
      <div className="modal-card">
        <div className="modal-header">
          <div>
            <h2 className="modal-title">
              {user ? `Account · ${user.username}` : mode === 'register' ? 'Create Meridian Account' : 'Sign In to Meridian'}
            </h2>
            <div className="modal-sub">
              {user ? user.email : 'Sync private Buy/Sell records, watchlists, and customizations'}
            </div>
          </div>
          <button type="button" className="btn btn-ghost btn-icon" onClick={onClose} aria-label="Close modal">
            <X size={16} />
          </button>
        </div>

        <div className={`vault-pill-bar ${driveConnected ? 'connected' : 'local'}`}>
          <ShieldCheck size={14} />
          <span>
            {driveConnected
              ? 'AES-256-GCM Encrypted Google Drive Vault Connected'
              : 'AES-256-GCM Encrypted Vault (Local fallback active — set Render Drive env vars for Google Drive sync)'}
          </span>
        </div>

        {error && <div className="feedback-banner error" style={{ marginBottom: 12 }}>{error}</div>}
        {notice && <div className="feedback-banner success" style={{ marginBottom: 12 }}>{notice}</div>}

        {user ? (
          <form onSubmit={handlePrefsSubmit} className="modal-form">
            <div className="form-section-title">Saved User Customizations</div>

            <div className="form-grid-2">
              <label className="field-label">
                <span>Theme</span>
                <select
                  value={prefs.theme}
                  onChange={(e) => setPrefs((p) => ({ ...p, theme: e.target.value }))}
                >
                  <option value="dark">Dark Ink</option>
                  <option value="light">Light Desk</option>
                </select>
              </label>

              <label className="field-label">
                <span>Default Market</span>
                <select
                  value={prefs.default_market}
                  onChange={(e) => setPrefs((p) => ({ ...p, default_market: e.target.value }))}
                >
                  <option value="ALL">All Markets (JP · US · IN)</option>
                  <option value="JP">Japan (TSE)</option>
                  <option value="US">US (NYSE + NASDAQ)</option>
                  <option value="NASDAQ">US NASDAQ Only</option>
                  <option value="IN">India (NSE)</option>
                </select>
              </label>

              <label className="field-label">
                <span>Default Market-Cap Tier</span>
                <select
                  value={prefs.default_cap_tier}
                  onChange={(e) => setPrefs((p) => ({ ...p, default_cap_tier: e.target.value }))}
                >
                  <option value="LARGE_MID">Large + Mid Cap</option>
                  <option value="ALL">All Caps (+Small Caps)</option>
                  <option value="LARGE">Large Cap Only</option>
                  <option value="MID">Mid Cap Only</option>
                  <option value="SMALL">Small Cap Only</option>
                </select>
              </label>

              <label className="field-label">
                <span>Default Risk % per Trade</span>
                <input
                  type="number"
                  step="0.25"
                  min="0.1"
                  max="10"
                  value={prefs.risk_pct}
                  onChange={(e) => setPrefs((p) => ({ ...p, risk_pct: e.target.value }))}
                />
              </label>
            </div>

            <div className="form-section-title" style={{ marginTop: 6 }}>Position Sizer Capital Defaults</div>
            <div className="form-grid-3">
              <label className="field-label">
                <span>Japan (¥ JPY)</span>
                <input
                  type="number"
                  step="100000"
                  min="10000"
                  value={prefs.capital_jp}
                  onChange={(e) => setPrefs((p) => ({ ...p, capital_jp: e.target.value }))}
                />
              </label>
              <label className="field-label">
                <span>US ($ USD)</span>
                <input
                  type="number"
                  step="1000"
                  min="100"
                  value={prefs.capital_us}
                  onChange={(e) => setPrefs((p) => ({ ...p, capital_us: e.target.value }))}
                />
              </label>
              <label className="field-label">
                <span>India (₹ INR)</span>
                <input
                  type="number"
                  step="50000"
                  min="5000"
                  value={prefs.capital_in}
                  onChange={(e) => setPrefs((p) => ({ ...p, capital_in: e.target.value }))}
                />
              </label>
            </div>

            <div className="modal-actions">
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  onLogout();
                  onClose();
                }}
              >
                <LogOut size={14} />
                Sign Out
              </button>
              <button type="submit" className="btn btn-primary btn-sm" disabled={submitting}>
                <Save size={14} />
                {submitting ? 'Encrypting & Saving...' : 'Save Customizations'}
              </button>
            </div>
          </form>
        ) : (
          <>
            <div className="auth-mode-tabs">
              <button
                type="button"
                className={`auth-mode-tab ${mode === 'login' ? 'active' : ''}`}
                onClick={() => {
                  setMode('login');
                  setError('');
                }}
              >
                Sign In
              </button>
              <button
                type="button"
                className={`auth-mode-tab ${mode === 'register' ? 'active' : ''}`}
                onClick={() => {
                  setMode('register');
                  setError('');
                }}
              >
                Create Account
              </button>
            </div>

            <form onSubmit={handleAuthSubmit} className="modal-form">
              {mode === 'register' ? (
                <>
                  <label className="field-label">
                    <span><User size={12} /> Username</span>
                    <input
                      id="auth-username"
                      type="text"
                      required
                      minLength={3}
                      maxLength={24}
                      placeholder="e.g. trader_tokyo"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      autoComplete="username"
                    />
                  </label>

                  <label className="field-label">
                    <span><Mail size={12} /> Mail ID (Email)</span>
                    <input
                      id="auth-email"
                      type="email"
                      required
                      placeholder="you@example.com"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      autoComplete="email"
                    />
                  </label>
                </>
              ) : (
                <label className="field-label">
                  <span><User size={12} /> Username or Mail ID</span>
                  <input
                    id="auth-identifier"
                    type="text"
                    required
                    placeholder="Username or email address"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    autoComplete="username"
                  />
                </label>
              )}

              <label className="field-label">
                <span><KeyRound size={12} /> Password</span>
                <input
                  id="auth-password"
                  type="password"
                  required
                  minLength={mode === 'register' ? 8 : 1}
                  placeholder={mode === 'register' ? 'Minimum 8 characters' : 'Enter your password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                />
              </label>

              {mode === 'register' && (
                <>
                  {password && (
                    <div className="pw-strength-row">
                      <div className="pw-strength-track">
                        <div className={`pw-strength-fill lvl-${strength.level}`} style={{ width: `${strength.level * 25}%` }} />
                      </div>
                      <span className="mono">{strength.label}</span>
                    </div>
                  )}
                  <label className="field-label">
                    <span><Lock size={12} /> Confirm Password</span>
                    <input
                      id="auth-confirm-password"
                      type="password"
                      required
                      minLength={8}
                      placeholder="Re-enter password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      autoComplete="new-password"
                    />
                  </label>
                </>
              )}

              <div className="auth-privacy-note">
                Passwords are salted &amp; hashed with scrypt; your trades and customizations are encrypted
                with AES-256-GCM before storage in Meridian&apos;s private vault (never committed to Git).
                Trade logs power your personal P&amp;L ledger and platform performance analytics.
              </div>

              <div className="modal-actions">
                <button type="button" className="btn btn-sm" onClick={onClose}>
                  Continue as Guest
                </button>
                <button id="btn-auth-submit" type="submit" className="btn btn-primary btn-sm" disabled={submitting}>
                  {submitting
                    ? mode === 'register'
                      ? 'Creating Vault...'
                      : 'Signing In...'
                    : mode === 'register'
                      ? 'Create Encrypted Account'
                      : 'Sign In'}
                </button>
              </div>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
