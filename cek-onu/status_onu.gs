/**
 * Penerima hasil cek_onu.py -> menulis sheet STATUS_ONU.
 *
 * Pasang di spreadsheet WO VISIT: Ekstensi > Apps Script > buat file baru, tempel kode ini.
 * Lalu Setelan proyek > Properti skrip > tambah ONU_SECRET (kata sandi panjang acak,
 * sama dengan apps_script_secret di cek_onu_config.json).
 * Deploy > Deployment baru > Aplikasi web: Jalankan sebagai "Saya", Akses "Siapa saja".
 * Salin URL Web App ke apps_script_url di cek_onu_config.json.
 */
const ONU_SHEET = 'STATUS_ONU';

function doPost(e) {
  try {
    const body = JSON.parse(e.postData.contents || '{}');
    const secret = PropertiesService.getScriptProperties().getProperty('ONU_SECRET');
    if (!secret || body.secret !== secret) return out_({ ok: false, error: 'secret tidak cocok' });
    const header = body.header || [], rows = body.rows || [];
    if (!header.length) return out_({ ok: false, error: 'header kosong' });

    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const sh = ss.getSheetByName(ONU_SHEET) || ss.insertSheet(ONU_SHEET);
    const data = [header].concat(rows.map(r => header.map((_, i) => r[i] == null ? '' : String(r[i]))));
    const lock = LockService.getScriptLock(); lock.waitLock(30000);
    try {
      sh.clearContents();
      sh.getRange(1, 1, data.length, header.length).setNumberFormat('@').setValues(data);
      sh.setFrozenRows(1);
    } finally { lock.releaseLock(); }
    return out_({ ok: true, n: rows.length });
  } catch (err) {
    return out_({ ok: false, error: String(err) });
  }
}

function out_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}
