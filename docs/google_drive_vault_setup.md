# Meridian Encrypted Google Drive Vault & Master Developer Setup

Zero keys, tokens, or user data are ever stored in Git. All secrets live exclusively in your **Render Environment Variables** and your private **Google Apps Script Properties**.

---

## Step 1 — Generate 3 Random Secrets (Locally or in Your Password Manager)

You need 3 strong random strings (never commit them to Git):
1. `MERIDIAN_MASTER_KEY` — 48+ random chars (used for AES-256-GCM + HKDF-SHA256 encryption)
2. `MERIDIAN_JWT_SECRET` — 48+ random chars (used to sign `HttpOnly` session cookies)
3. `GDRIVE_BRIDGE_TOKEN` — 48+ random chars (shared secret between Render and your Google Apps Script)

Quick way to generate 3 random secrets in any terminal (macOS/Linux/WSL):
```bash
python3 -c "import secrets; [print(secrets.token_urlsafe(36)) for _ in range(3)]"
```

---

## Step 2 — Deploy Your Private Google Drive Bridge (2 Minutes, 100% Free)

1. Open [script.google.com](https://script.google.com) signed into your personal Google Account.
2. Click **New project** and name it **Meridian Encrypted Vault**.
3. Paste the contents of [`docs/google_apps_script_bridge.gs`](./google_apps_script_bridge.gs) into `Code.gs` and save.
4. Click **Project Settings** (gear icon on the left) → **Script Properties** → **Add script property**:
   - **Property**: `BRIDGE_TOKEN`
   - **Value**: paste your `GDRIVE_BRIDGE_TOKEN`
   - Click **Save script properties**.
5. Click **Deploy → New deployment**:
   - Type: **Web app**
   - Execute as: **Me**
   - Who has access: **Anyone** *(safe: every request is rejected unless `BRIDGE_TOKEN` matches)*
   - Click **Deploy**, authorize Drive access for your account, and copy the **Web app URL** (`https://script.google.com/macros/s/.../exec`).

---

## Step 3 — Add Secrets to Render Dashboard

Open your **Meridian** service on [dashboard.render.com](https://dashboard.render.com) → **Environment** → **Add Environment Variable**:

| Key | Value |
| :--- | :--- |
| `MERIDIAN_MASTER_KEY` | Your random secret #1 |
| `MERIDIAN_JWT_SECRET` | Your random secret #2 |
| `GDRIVE_BRIDGE_URL` | Your Google Apps Script Web App URL |
| `GDRIVE_BRIDGE_TOKEN` | Your random secret #3 (exact match to `BRIDGE_TOKEN`) |
| `MERIDIAN_ADMIN_EMAILS` | Your master developer email address (e.g. `you@gmail.com`) |
| `MERIDIAN_ADMIN_USERNAMES` | Optional master developer username (e.g. `peer_rabani`) |

Click **Save Changes** — Render restarts automatically and connects to your private `MeridianVault` folder in Google Drive!

---

## Step 4 — Verify

1. Open your live Meridian URL and click **Sign In → Create Account**.
2. Register your master developer account using the email/username you placed in `MERIDIAN_ADMIN_EMAILS` / `MERIDIAN_ADMIN_USERNAMES`.
3. Confirm:
   - The Account modal banner reads **`AES-256-GCM Encrypted Google Drive Vault Connected`**.
   - A private `MeridianVault` folder appears in your Google Drive containing only unreadable `.enc` files (`users_index.enc`, `user_<id>_prefs.enc`, `user_<id>_trades.enc`).
   - The **`Dev Analytics`** tab appears in the top bar **only** for your master developer account (regular user accounts never see it and receive HTTP `403 Forbidden` on `/api/admin/*`).
