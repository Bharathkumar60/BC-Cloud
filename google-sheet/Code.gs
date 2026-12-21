/**
 * BC Cloud login + messages, run from your own Google Sheet.
 *
 * The sheet is the admin page:
 *   - Agents tab: one row per agent. Columns User ID, Password, Status, PC ID, PC Name,
 *     Last Seen and BC Cloud Version are added for you.
 *       Block an agent  -> Status = BLOCKED
 *       Agent changed PC -> clear the PC ID cell (menu: BC Cloud > Reset PC for selected rows)
 *       New password     -> type it in the Password cell (the old login stops working)
 *   - Messages tab: Date, Title, Message, Poster link, Show (YES/NO). Every BC Cloud shows
 *     rows with Show = YES under the bell icon and pops up new ones once.
 *
 * BC Cloud calls this script as a web app (Deploy > New deployment > Web app,
 * Execute as: Me, Who has access: Anyone).
 */

var AGENT_COLS = ['User ID', 'Password', 'Status', 'PC ID', 'PC Name', 'Last Seen', 'BC Cloud Version'];
var MSG_HEADERS = ['Date', 'Title', 'Message', 'Poster link', 'Show'];
var MAX_FAILS = 10;               // wrong passwords per User ID per 15 minutes

// ------------------------------------------------------------------ menu

function onOpen() {
  SpreadsheetApp.getUi().createMenu('BC Cloud')
    .addItem('1. Set up sheet', 'setupSheet')
    .addItem('2. Create IDs and passwords for new rows', 'createIds')
    .addSeparator()
    .addItem('Reset PC for selected rows', 'resetPcSelected')
    .addItem('Block selected rows', 'blockSelected')
    .addItem('Unblock selected rows', 'unblockSelected')
    .addSeparator()
    .addItem('Make WhatsApp links', 'makeWhatsAppLinks')
    .addToUi();
}

/** Message box in the sheet; ignored when run from the script editor. */
function alert_(msg) {
  try { SpreadsheetApp.getUi().alert('BC Cloud', msg, SpreadsheetApp.getUi().ButtonSet.OK); } catch (e) { Logger.log(msg); }
}

function props_() { return PropertiesService.getScriptProperties(); }

function secret_() {
  var s = props_().getProperty('SECRET');
  if (!s) {
    s = Utilities.getUuid() + Utilities.getUuid();
    props_().setProperty('SECRET', s);
  }
  return s;
}

/** The agents tab: one named "Agents", else the first tab. */
function agentsSheet_() {
  var ss = SpreadsheetApp.getActive();
  var name = props_().getProperty('AGENTS_SHEET');
  return (name && ss.getSheetByName(name)) || ss.getSheetByName('Agents') || ss.getSheets()[0];
}

function norm_(s) { return String(s || '').toLowerCase().replace(/[^a-z]/g, ''); }

/** Finds the heading row and the column of each field (1-based, 0 = missing). */
function layout_(sh) {
  var lastCol = Math.max(sh.getLastColumn(), 1);
  var top = sh.getRange(1, 1, Math.min(10, Math.max(sh.getLastRow(), 1)), lastCol).getDisplayValues();
  var hdr = 0;
  for (var r = 0; r < top.length && !hdr; r++) {
    for (var c = 0; c < top[r].length; c++) {
      var k = norm_(top[r][c]);
      if (k === 'userid' || k.indexOf('name') >= 0 || k.indexOf('csp') >= 0 || k.indexOf('kiosk') >= 0) { hdr = r + 1; break; }
    }
  }
  if (!hdr) hdr = 1;
  var heads = sh.getRange(hdr, 1, 1, lastCol).getDisplayValues()[0];
  var col = { header: hdr, name: 0, csp: 0, mobile: 0, bank: 0 };
  AGENT_COLS.forEach(function (h) { col[h] = 0; });
  heads.forEach(function (h, i) {
    var k = norm_(h);
    AGENT_COLS.forEach(function (want) { if (!col[want] && k === norm_(want)) col[want] = i + 1; });
    if (!col.mobile && (k.indexOf('mobile') >= 0 || k.indexOf('phone') >= 0 || k.indexOf('contact') >= 0)) col.mobile = i + 1;
    else if (!col.bank && k.indexOf('bank') >= 0) col.bank = i + 1;
    else if (!col.name && k.indexOf('name') >= 0 && k.indexOf('branch') < 0 && k.indexOf('district') < 0 && k.indexOf('village') < 0) col.name = i + 1;
    else if (!col.csp && (k.indexOf('csp') >= 0 || k.indexOf('kiosk') >= 0) && k.indexOf('name') < 0) col.csp = i + 1;
  });
  return col;
}

function setupSheet() {
  var ss = SpreadsheetApp.getActive();
  var sh = agentsSheet_();
  if (sh.getLastRow() === 0) {                     // brand-new sheet: name the tab and add the agent columns
    if (!ss.getSheetByName('Agents')) sh.setName('Agents');
    sh.getRange(1, 1, 1, 4).setValues([['Name', 'CSP Code', 'Mobile', 'Bank']])
      .setFontWeight('bold').setBackground('#073B82').setFontColor('#FFFFFF');
    sh.setFrozenRows(1);
    sh.getRange(2, 2, 1000, 2).setNumberFormat('@');
  }
  props_().setProperty('AGENTS_SHEET', sh.getName());
  var col = layout_(sh);
  var next = sh.getLastColumn() + 1;
  AGENT_COLS.forEach(function (h) {
    if (!col[h]) { sh.getRange(col.header, next).setValue(h).setFontWeight('bold').setBackground('#073B82').setFontColor('#FFFFFF'); next++; }
  });
  var m = ss.getSheetByName('Messages');
  if (!m) {
    m = ss.insertSheet('Messages');
    m.getRange(1, 1, 1, MSG_HEADERS.length).setValues([MSG_HEADERS]).setFontWeight('bold').setBackground('#073B82').setFontColor('#FFFFFF');
    m.getRange(2, 1, 1, 5).setValues([[new Date(), 'Welcome', 'BC Cloud messages will appear here.', '', 'NO']]);
    m.setColumnWidth(3, 420); m.setColumnWidth(4, 260); m.setFrozenRows(1);
  }
  secret_();
  alert_('Sheet is ready. Agents tab: "' + sh.getName() + '".\nNext: BC Cloud > Create IDs and passwords for new rows.');
}

function newPassword_() {
  var a = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789', p = '';
  for (var i = 0; i < 8; i++) p += a.charAt(Math.floor(Math.random() * a.length));
  return p;
}

function createIds() {
  var lock = LockService.getScriptLock(); lock.waitLock(30000);
  try {
    var sh = agentsSheet_(), col = layout_(sh);
    if (!col['User ID']) { setupSheet(); col = layout_(sh); }
    var first = col.header + 1, n = sh.getLastRow() - col.header;
    if (n < 1) return;
    var data = sh.getRange(first, 1, n, sh.getLastColumn()).getDisplayValues();
    var maxNo = 10000, made = 0;
    data.forEach(function (r) { var m = /^BC(\d+)$/i.exec(r[col['User ID'] - 1]); if (m) maxNo = Math.max(maxNo, +m[1]); });
    var ids = [], pws = [], st = [];
    data.forEach(function (r) {
      var hasAgent = (col.name && r[col.name - 1]) || (col.csp && r[col.csp - 1]);
      var id = r[col['User ID'] - 1], pw = r[col.Password - 1], s = r[col.Status - 1];
      if (hasAgent && !id) { id = 'BC' + (++maxNo); made++; }
      if (hasAgent && id && !pw) pw = newPassword_();
      if (hasAgent && !s) s = 'ACTIVE';
      ids.push([id]); pws.push([pw]); st.push([s]);
    });
    sh.getRange(first, col['User ID'], n, 1).setNumberFormat('@').setValues(ids);
    sh.getRange(first, col.Password, n, 1).setNumberFormat('@').setValues(pws);
    sh.getRange(first, col.Status, n, 1).setValues(st);
    alert_(made + ' new User IDs created.');
  } finally { lock.releaseLock(); }
}

function forSelected_(fn) {
  var sh = agentsSheet_(), col = layout_(sh);
  if (SpreadsheetApp.getActiveSheet().getName() !== sh.getName()) {
    SpreadsheetApp.getUi().alert('Select rows on the "' + sh.getName() + '" tab first.'); return;
  }
  var rl = SpreadsheetApp.getActiveRangeList(); if (!rl) return;
  rl.getRanges().forEach(function (rg) {
    for (var r = rg.getRow(); r < rg.getRow() + rg.getNumRows(); r++) if (r > col.header) fn(sh, col, r);
  });
}
function resetPcSelected() { forSelected_(function (sh, col, r) { sh.getRange(r, col['PC ID']).clearContent(); sh.getRange(r, col['PC Name']).clearContent(); }); }
function blockSelected() { forSelected_(function (sh, col, r) { sh.getRange(r, col.Status).setValue('BLOCKED'); }); }
function unblockSelected() { forSelected_(function (sh, col, r) { sh.getRange(r, col.Status).setValue('ACTIVE'); }); }

// ------------------------------------------------------------------ web app (BC Cloud calls this)

function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }

function token_(userId, machineId, password) {
  var sig = Utilities.computeHmacSha256Signature(String(userId).toUpperCase() + '|' + machineId + '|' + password, secret_());
  return sig.map(function (b) { return ('0' + (b & 255).toString(16)).slice(-2); }).join('');
}

function findAgent_(userId) {
  var sh = agentsSheet_(), col = layout_(sh);
  if (!col['User ID']) return null;
  var n = sh.getLastRow() - col.header;
  if (n < 1) return null;
  var ids = sh.getRange(col.header + 1, col['User ID'], n, 1).getDisplayValues();
  var want = String(userId).trim().toUpperCase();
  for (var i = 0; i < n; i++) {
    if (String(ids[i][0]).trim().toUpperCase() === want) {
      var row = col.header + 1 + i;
      var v = sh.getRange(row, 1, 1, sh.getLastColumn()).getDisplayValues()[0];
      var g = function (k) { return col[k] ? String(v[col[k] - 1]).trim() : ''; };
      return { sh: sh, col: col, row: row, id: g('User ID'), password: g('Password'), status: g('Status').toUpperCase(),
               pc: g('PC ID'), pcName: g('PC Name'), name: g('name'), bank: (g('bank') || 'SBI').toUpperCase() };
    }
  }
  return null;
}

function touch_(a, version, extra) {
  a.sh.getRange(a.row, a.col['Last Seen']).setValue(new Date());
  if (version) a.sh.getRange(a.row, a.col['BC Cloud Version']).setValue(String(version));
  if (extra) extra();
}

function messages_() {
  var m = SpreadsheetApp.getActive().getSheetByName('Messages');
  if (!m || m.getLastRow() < 2) return [];
  var rows = m.getRange(2, 1, m.getLastRow() - 1, 5).getValues(), out = [];
  rows.forEach(function (r, i) {
    if (String(r[4]).trim().toUpperCase() !== 'YES' || (!r[2] && !r[3] && !r[1])) return;
    var img = String(r[3] || '').trim(), mm = /\/d\/([A-Za-z0-9_-]{20,})|[?&]id=([A-Za-z0-9_-]{20,})/.exec(img);
    if (mm && img.indexOf('drive.google.com') >= 0) img = 'https://drive.google.com/uc?export=download&id=' + (mm[1] || mm[2]);
    var date = r[0] instanceof Date ? Utilities.formatDate(r[0], Session.getScriptTimeZone(), 'dd-MM-yyyy') : String(r[0] || '');
    var id = Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, String(r[0]) + '|' + r[1] + '|' + r[2] + '|' + r[3])).slice(0, 12);
    out.push({ id: id, date: date, title: String(r[1] || ''), text: String(r[2] || ''), image: img });
  });
  return out.reverse();          // newest (lowest in the sheet) first
}

function doGet() { return out_({ ok: true, service: 'BC Cloud' }); }

function doPost(e) {
  var b = {};
  try { b = JSON.parse(e.postData.contents); } catch (err) { return out_({ ok: false, message: 'Bad request' }); }
  var mid = String(b.machine_id || '');
  if (!/^[a-f0-9]{64}$/.test(mid)) return out_({ ok: false, message: 'Bad request' });
  var lock = LockService.getScriptLock();
  try { lock.waitLock(20000); } catch (err) { return out_({ ok: false, retry: true, message: 'Server busy, try again' }); }
  try {
    var a = findAgent_(b.user_id || '');

    if (b.action === 'login') {
      var cache = CacheService.getScriptCache(), key = 'fail_' + String(b.user_id || '').toUpperCase();
      var fails = +(cache.get(key) || 0);
      if (fails >= MAX_FAILS) return out_({ ok: false, message: 'Too many wrong tries. Wait 15 minutes.' });
      if (!a || !a.password || String(b.password || '') !== a.password) {
        cache.put(key, String(fails + 1), 900);
        return out_({ ok: false, relogin: true, message: 'Wrong User ID or password' });
      }
      if (a.status === 'BLOCKED') return out_({ ok: false, relogin: true, message: 'This User ID is blocked. Contact BC Cloud support.' });
      if (a.pc && a.pc !== mid) return out_({ ok: false, relogin: true, message: 'This User ID is locked to another PC (' + (a.pcName || 'unknown') + '). Ask BC Cloud support to reset the PC.' });
      touch_(a, b.app_version, function () {
        if (!a.pc) {
          a.sh.getRange(a.row, a.col['PC ID']).setNumberFormat('@').setValue(mid);
          a.sh.getRange(a.row, a.col['PC Name']).setValue(String(b.pc_name || '').slice(0, 60));
        }
      });
      return out_({ ok: true, token: token_(a.id, mid, a.password), user_id: a.id, name: a.name, bank: a.bank, messages: messages_() });
    }

    if (b.action === 'check') {
      if (!a) return out_({ ok: false, relogin: true, message: 'User ID not found. Please log in again.' });
      if (a.status === 'BLOCKED') return out_({ ok: false, relogin: true, message: 'This User ID is blocked. Contact BC Cloud support.' });
      if (a.pc !== mid) return out_({ ok: false, relogin: true, message: 'This User ID was moved to another PC. Please log in again.' });
      if (String(b.token || '') !== token_(a.id, mid, a.password)) return out_({ ok: false, relogin: true, message: 'Password changed. Please log in again.' });
      touch_(a, b.app_version);
      return out_({ ok: true, user_id: a.id, name: a.name, bank: a.bank, messages: messages_() });
    }
    return out_({ ok: false, message: 'Unknown action' });
  } finally {
    lock.releaseLock();
  }
}

/** Adds a WhatsApp column with a "Send" link per agent: opens WhatsApp with the agent's
    User ID and password ready to send. Run again after adding agents. */
function makeWhatsAppLinks() {
  var sh = agentsSheet_(), col = layout_(sh), n = sh.getLastRow() - col.header;
  if (n < 1) return;
  var headCol = 0, heads = sh.getRange(col.header, 1, 1, sh.getLastColumn()).getDisplayValues()[0];
  heads.forEach(function (h, i) { if (norm_(h) === 'whatsapp') headCol = i + 1; });
  if (!headCol) {
    headCol = sh.getLastColumn() + 1;
    sh.getRange(col.header, headCol).setValue('WhatsApp').setFontWeight('bold').setBackground('#18A66C').setFontColor('#FFFFFF');
  }
  var L = function (c) { var s = ''; while (c > 0) { var m = (c - 1) % 26; s = String.fromCharCode(65 + m) + s; c = Math.floor((c - 1) / 26); } return s; };
  var f = [];
  for (var r = col.header + 1; r <= col.header + n; r++) {
    var mob = L(col.mobile) + r, id = L(col['User ID']) + r, pw = L(col.Password) + r, nm = L(col.name) + r;
    f.push(['=IF(LEN(' + mob + ')<10,"",HYPERLINK("https://wa.me/91"&RIGHT(' + mob + ',10)&"?text="&ENCODEURL("Namaste "&' + nm + '&", BC Cloud login details:"&CHAR(10)&"User ID: "&' + id + '&CHAR(10)&"Password: "&' + pw + '&CHAR(10)&CHAR(10)&"BC Cloud open chesi ee ID tho login avvandi. Ee ID mee PC ki matrame pani chestundi. Evariki share cheyakandi."),"Send"))']);
  }
  sh.getRange(col.header + 1, headCol, n, 1).setFormulas(f);
}
