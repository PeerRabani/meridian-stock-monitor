/**
 * Meridian Encrypted Google Drive Vault Bridge (Google Apps Script)
 *
 * Security notes:
 * - Meridian encrypts ALL user data with AES-256-GCM in Python BEFORE sending it here.
 * - This script only reads/writes opaque .enc ciphertext files in a private Drive folder.
 * - Do NOT paste your secret token directly in code; store it in:
 *     Project Settings -> Script Properties -> Add script property:
 *       Property: BRIDGE_TOKEN
 *       Value:    <your random 48-char secret>
 * - Deploy -> New deployment -> Web app:
 *     Execute as: Me
 *     Who has access: Anyone (requests are rejected unless BRIDGE_TOKEN matches)
 */

const FOLDER_NAME = 'MeridianVault';
const SAFE_FILENAME_RE = /^[a-zA-Z0-9_.-]+\.enc$/;

function _json(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function _constantTimeEquals(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length || a.length === 0) {
    return false;
  }
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

function _getOrCreateVaultFolder() {
  const it = DriveApp.getFoldersByName(FOLDER_NAME);
  if (it.hasNext()) {
    return it.next();
  }
  return DriveApp.createFolder(FOLDER_NAME);
}

function doPost(e) {
  const lock = LockService.getScriptLock();
  try {
    const body = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    const expectedToken = PropertiesService.getScriptProperties().getProperty('BRIDGE_TOKEN') || '';
    if (!expectedToken || !_constantTimeEquals(String(body.token || ''), expectedToken)) {
      return _json({ ok: false, error: 'Unauthorized bridge token.' });
    }

    const action = String(body.action || '');
    if (action === 'ping') {
      const folder = _getOrCreateVaultFolder();
      return _json({ ok: true, folder: folder.getName() });
    }

    const filename = String(body.filename || '');
    if (!SAFE_FILENAME_RE.test(filename)) {
      return _json({ ok: false, error: 'Invalid vault filename.' });
    }

    lock.waitLock(15000);
    const folder = _getOrCreateVaultFolder();

    if (action === 'get') {
      const files = folder.getFilesByName(filename);
      if (!files.hasNext()) {
        return _json({ ok: true, found: false });
      }
      const content = files.next().getBlob().getDataAsString('UTF-8');
      return _json({ ok: true, found: true, content: content });
    }

    if (action === 'put') {
      const content = String(body.content || '');
      const files = folder.getFilesByName(filename);
      if (files.hasNext()) {
        const file = files.next();
        file.setContent(content);
      } else {
        folder.createFile(filename, content, MimeType.PLAIN_TEXT);
      }
      return _json({ ok: true, saved: filename });
    }

    if (action === 'delete') {
      const files = folder.getFilesByName(filename);
      while (files.hasNext()) {
        files.next().setTrashed(true);
      }
      return _json({ ok: true, deleted: filename });
    }

    return _json({ ok: false, error: 'Unsupported action.' });
  } catch (err) {
    return _json({ ok: false, error: String(err && err.message ? err.message : err) });
  } finally {
    try {
      lock.releaseLock();
    } catch (_) {}
  }
}
