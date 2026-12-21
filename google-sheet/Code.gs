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
 * Admin page: open the web app address with ?admin at the end (log in with ADMIN_USER /
 * ADMIN_PASS from Project Settings > Script properties; run setupAdmin once to create them).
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

function doGet(e) {
  if (e && e.parameter && 'admin' in e.parameter) return adminPage_();
  return out_({ ok: true, service: 'BC Cloud' });
}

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

// ------------------------------------------------------------------ admin page (<web app URL>?admin)
// One login for the admin: post messages, add agents, block / unblock, reset PC, new password.
// The admin User ID and password are in Project Settings > Script properties (ADMIN_USER, ADMIN_PASS).

function setupAdmin() {
  var p = props_();
  if (!p.getProperty('ADMIN_USER')) p.setProperty('ADMIN_USER', 'ADMIN');
  if (!p.getProperty('ADMIN_PASS')) p.setProperty('ADMIN_PASS', newPassword_() + newPassword_().slice(0, 2));
  Logger.log('ADMINLOGIN ' + p.getProperty('ADMIN_USER') + ' ' + p.getProperty('ADMIN_PASS'));
}

function adminToken_() {
  var p = props_(), u = p.getProperty('ADMIN_USER'), pw = p.getProperty('ADMIN_PASS');
  if (!u || !pw) return '';
  return token_('ADMIN', 'admin', u.toUpperCase() + '|' + pw);
}

function needAdmin_(t) {
  var good = adminToken_();
  if (!good || String(t || '') !== good) throw new Error('Please log in again.');
}

function adminLogin(user, pass) {
  var cache = CacheService.getScriptCache(), fails = +(cache.get('fail_ADMINPAGE') || 0);
  if (fails >= MAX_FAILS) throw new Error('Too many wrong tries. Wait 15 minutes.');
  var p = props_();
  if (!p.getProperty('ADMIN_PASS') || String(user || '').trim().toUpperCase() !== String(p.getProperty('ADMIN_USER')).toUpperCase()
      || String(pass || '') !== p.getProperty('ADMIN_PASS')) {
    cache.put('fail_ADMINPAGE', String(fails + 1), 900);
    throw new Error('Wrong admin ID or password');
  }
  return adminToken_();
}

function waLink_(mobile, name, id, pw) {
  var m = String(mobile || '').replace(/\D/g, '');
  if (m.length < 10) return '';
  var t = 'Namaste ' + name + ', BC Cloud login details:\nUser ID: ' + id + '\nPassword: ' + pw +
          '\n\nBC Cloud open chesi ee ID tho login avvandi. Ee ID mee PC ki matrame pani chestundi. Evariki share cheyakandi.';
  return 'https://wa.me/91' + m.slice(-10) + '?text=' + encodeURIComponent(t);
}

function adminData(t) {
  needAdmin_(t);
  var sh = agentsSheet_(), col = layout_(sh), n = sh.getLastRow() - col.header, agents = [];
  if (n > 0) {
    var v = sh.getRange(col.header + 1, 1, n, sh.getLastColumn()).getDisplayValues();
    v.forEach(function (r) {
      var g = function (k) { return col[k] ? String(r[col[k] - 1]).trim() : ''; };
      if (!g('User ID')) return;
      agents.push({ id: g('User ID'), name: g('name'), csp: g('csp'), mobile: g('mobile'), status: g('Status'),
                    pc: g('PC Name') || (g('PC ID') ? 'yes' : ''), seen: g('Last Seen'), ver: g('BC Cloud Version'),
                    wa: waLink_(g('mobile'), g('name'), g('User ID'), g('Password')) });
    });
  }
  var msgs = [], m = SpreadsheetApp.getActive().getSheetByName('Messages');
  if (m && m.getLastRow() > 1) {
    m.getRange(2, 1, m.getLastRow() - 1, 5).getDisplayValues().forEach(function (r, i) {
      msgs.push({ row: i + 2, date: r[0], title: r[1], text: r[2], poster: r[3], show: String(r[4]).toUpperCase() === 'YES' });
    });
  }
  return { agents: agents, messages: msgs.reverse() };
}

function adminAction(t, action, userId) {
  needAdmin_(t);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var a = findAgent_(userId);
    if (!a) throw new Error('User ID not found');
    if (action === 'block') a.sh.getRange(a.row, a.col.Status).setValue('BLOCKED');
    else if (action === 'unblock') a.sh.getRange(a.row, a.col.Status).setValue('ACTIVE');
    else if (action === 'resetpc') { a.sh.getRange(a.row, a.col['PC ID']).clearContent(); a.sh.getRange(a.row, a.col['PC Name']).clearContent(); }
    else if (action === 'newpass') {
      var pw = newPassword_();
      a.sh.getRange(a.row, a.col.Password).setNumberFormat('@').setValue(pw);
      var mob = a.col.mobile ? a.sh.getRange(a.row, a.col.mobile).getDisplayValue() : '';
      return { password: pw, wa: waLink_(mob, a.name, a.id, pw) };
    } else throw new Error('Unknown action');
    return {};
  } finally { lock.releaseLock(); }
}

function adminAddAgent(t, f) {
  needAdmin_(t);
  var name = String(f.name || '').trim(), csp = String(f.csp || '').trim().toUpperCase(), mobile = String(f.mobile || '').replace(/\D/g, '');
  if (!name) throw new Error('Name is needed');
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var sh = agentsSheet_(), col = layout_(sh);
    var id = csp;
    if (id && findAgent_(id)) throw new Error('User ID ' + id + ' already exists');
    if (!id) {
      var maxNo = 10000, n = sh.getLastRow() - col.header;
      if (n > 0) sh.getRange(col.header + 1, col['User ID'], n, 1).getDisplayValues().forEach(function (r) {
        var m = /^BC(\d+)$/i.exec(r[0]); if (m) maxNo = Math.max(maxNo, +m[1]); });
      id = 'BC' + (maxNo + 1);
    }
    var row = sh.getLastRow() + 1, pw = newPassword_();
    if (col.name) sh.getRange(row, col.name).setValue(name);
    if (col.csp) sh.getRange(row, col.csp).setNumberFormat('@').setValue(csp);
    if (col.mobile) sh.getRange(row, col.mobile).setNumberFormat('@').setValue(mobile);
    if (col.bank) sh.getRange(row, col.bank).setValue(String(f.bank || 'SBI').toUpperCase());
    sh.getRange(row, col['User ID']).setNumberFormat('@').setValue(id);
    sh.getRange(row, col.Password).setNumberFormat('@').setValue(pw);
    sh.getRange(row, col.Status).setValue('ACTIVE');
    try { makeWhatsAppLinks(); } catch (e) {}
    return { id: id, password: pw, wa: waLink_(mobile, name, id, pw) };
  } finally { lock.releaseLock(); }
}

function adminPostMessage(t, f) {
  needAdmin_(t);
  var title = String(f.title || '').trim(), text = String(f.text || '').trim(), poster = String(f.poster || '').trim();
  if (!title && !text && !poster) throw new Error('Type a message or a poster link');
  if (poster && !/^https:\/\//.test(poster)) throw new Error('Poster link must start with https://');
  var ss = SpreadsheetApp.getActive(), m = ss.getSheetByName('Messages');
  if (!m) { m = ss.insertSheet('Messages'); m.appendRow(MSG_HEADERS); }
  m.appendRow([new Date(), title, text, poster, 'YES']);
  return {};
}

function adminShowMessage(t, row, show) {
  needAdmin_(t);
  var m = SpreadsheetApp.getActive().getSheetByName('Messages');
  row = +row;
  if (!m || row < 2 || row > m.getLastRow()) throw new Error('Message not found');
  m.getRange(row, 5).setValue(show ? 'YES' : 'NO');
  return {};
}

function adminPage_() {
  return HtmlService.createHtmlOutput(ADMIN_HTML).setTitle('BC Cloud Admin')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

var ADMIN_HTML = String.raw`<!DOCTYPE html><html><head><base target="_top"><style>
*{box-sizing:border-box}body{margin:0;font:14px Segoe UI,Arial,sans-serif;background:#f1f5fb;color:#1b2a41}
header{background:#0b3d91;color:#fff;padding:14px 20px;display:flex;align-items:center;gap:12px}
header b{font-size:20px}header span{opacity:.8}header button{margin-left:auto}
main{max-width:1100px;margin:0 auto;padding:16px}
.card{background:#fff;border-radius:10px;box-shadow:0 1px 4px #0002;padding:16px;margin-bottom:16px}
h2{margin:0 0 12px;font-size:17px;color:#0b3d91}
input,textarea,select{width:100%;padding:9px;border:1px solid #c5d0e0;border-radius:6px;font:inherit;margin:4px 0 10px}
textarea{min-height:80px}button{background:#1a73e8;color:#fff;border:0;border-radius:6px;padding:9px 16px;font:inherit;cursor:pointer}
button.s{padding:5px 9px;font-size:12px;margin:1px}button.g{background:#5f6b7a}button.r{background:#d93025}button.w{background:#18a66c}
.tabs{display:flex;gap:8px;margin-bottom:12px}.tabs button{background:#dfe7f3;color:#0b3d91}.tabs button.on{background:#0b3d91;color:#fff}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:6px;border-bottom:1px solid #e3e9f2;text-align:left;vertical-align:top}
th{background:#eef3fa;position:sticky;top:0}.wrap{max-height:520px;overflow:auto}
.bad{color:#d93025;font-weight:600}.ok{color:#18a66c;font-weight:600}.muted{color:#6b7a90;font-size:12px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:0 14px}@media(max-width:700px){.grid{grid-template-columns:1fr}}
#err{color:#d93025;margin:8px 0}.msg{border-left:4px solid #1a73e8;padding:8px 12px;margin:8px 0;background:#f7faff}.msg.off{opacity:.5;border-color:#999}
.box{background:#e9f7ef;border:1px solid #18a66c;padding:12px;border-radius:8px;margin-top:10px}
#login{max-width:360px;margin:60px auto}
</style></head><body>
<header><b>BC Cloud</b><span>Admin</span><button id="out" class="g" style="display:none" onclick="logout()">Log out</button></header>
<main>
<div id="login" class="card"><h2>Admin login</h2>
<label>Admin ID</label><input id="u" autocomplete="username">
<label>Password</label><input id="p" type="password" autocomplete="current-password" onkeydown="if(event.key=='Enter')login()">
<button onclick="login()">Log in</button><div id="err"></div></div>
<div id="app" style="display:none">
<div class="tabs"><button id="t1" class="on" onclick="tab(1)">🔔 Notifications</button><button id="t2" onclick="tab(2)">👥 Agents</button><button id="t3" onclick="tab(3)">➕ Add agent</button></div>
<div id="p1"><div class="card"><h2>Send a notification to all agents</h2>
<label>Title</label><input id="mt" placeholder="Eg: Holiday notice">
<label>Message</label><textarea id="mx" placeholder="Type the message"></textarea>
<label>Poster link (optional)</label><input id="mp" placeholder="Google Drive image link, shared as 'Anyone with the link'">
<button onclick="postMsg()">Send to all</button> <span id="ms" class="ok"></span></div>
<div class="card"><h2>Sent notifications</h2><div id="ml" class="muted">Loading…</div></div></div>
<div id="p2" style="display:none"><div class="card"><h2>Agents <span id="cnt" class="muted"></span></h2>
<input id="q" placeholder="Search name, ID, mobile, PC" oninput="draw()">
<div class="wrap"><table><thead><tr><th>User ID</th><th>Name</th><th>Mobile</th><th>Status</th><th>PC</th><th>Last seen</th><th></th></tr></thead><tbody id="tb"></tbody></table></div>
<div id="res"></div></div></div>
<div id="p3" style="display:none"><div class="card"><h2>Add a new agent</h2><div class="grid">
<div><label>Name</label><input id="an"></div><div><label>CSP code (becomes the User ID)</label><input id="ac" placeholder="Leave empty for a BC number"></div>
<div><label>Mobile (WhatsApp)</label><input id="am" inputmode="numeric"></div><div><label>Bank</label><select id="ab"><option>SBI</option><option>BOB</option><option>BOI</option><option>PNB</option><option>IDBI</option></select></div></div>
<button onclick="addAgent()">Create ID and password</button><div id="ares"></div></div></div>
</div></main>
<script>
var T=sessionStorage.getItem('bct')||'',D={agents:[],messages:[]};
function $(i){return document.getElementById(i)}
function el(t,txt,cls){var e=document.createElement(t);if(txt!=null)e.textContent=txt;if(cls)e.className=cls;return e}
function call(fn,args,ok){var r=google.script.run.withSuccessHandler(ok).withFailureHandler(function(e){var m=(e&&e.message)||String(e);if(/log in again/i.test(m)){logout();$('err').textContent=m}else alert(m)});r[fn].apply(r,args)}
function login(){$('err').textContent='';google.script.run.withSuccessHandler(function(t){T=t;sessionStorage.setItem('bct',t);start()}).withFailureHandler(function(e){$('err').textContent=e.message||e}).adminLogin($('u').value,$('p').value)}
function logout(){T='';sessionStorage.removeItem('bct');$('app').style.display='none';$('out').style.display='none';$('login').style.display=''}
function start(){$('login').style.display='none';$('app').style.display='';$('out').style.display='';load()}
function load(){call('adminData',[T],function(d){D=d;draw();drawMsgs()})}
function tab(n){for(var i=1;i<4;i++){$('p'+i).style.display=i==n?'':'none';$('t'+i).className=i==n?'on':''}}
function btn(txt,cls,f){var b=el('button',txt,'s '+cls);b.onclick=f;return b}
function draw(){var q=$('q').value.toLowerCase(),tb=$('tb');tb.innerHTML='';var n=0;
D.agents.forEach(function(a){if(q&&(a.id+' '+a.name+' '+a.mobile+' '+a.pc+' '+a.csp).toLowerCase().indexOf(q)<0)return;if(++n>300)return;
var tr=el('tr');tr.appendChild(el('td',a.id));tr.appendChild(el('td',a.name));tr.appendChild(el('td',a.mobile));
var bl=a.status.toUpperCase()=='BLOCKED';tr.appendChild(el('td',a.status,bl?'bad':'ok'));tr.appendChild(el('td',a.pc||'-'));
tr.appendChild(el('td',(a.seen||'-')+(a.ver?' (v'+a.ver+')':'')));var td=el('td');
td.appendChild(bl?btn('Unblock','w',function(){act('unblock',a)}):btn('Block','r',function(){if(confirm('Block '+a.id+'?'))act('block',a)}));
if(a.pc)td.appendChild(btn('Reset PC','g',function(){if(confirm('Reset PC for '+a.id+'? The agent can then log in on a new PC.'))act('resetpc',a)}));
td.appendChild(btn('New password','g',function(){if(confirm('Make a new password for '+a.id+'? The old one stops working.'))act('newpass',a)}));
if(a.wa){var w=el('a','WhatsApp');w.href=a.wa;w.target='_blank';w.style.cssText='display:inline-block;background:#18a66c;color:#fff;padding:5px 9px;border-radius:6px;font-size:12px;margin:1px;text-decoration:none';td.appendChild(w)}
tr.appendChild(td);tb.appendChild(tr)});$('cnt').textContent='('+D.agents.length+' total'+(n>300?', showing 300 — search to narrow':'')+')'}
function act(a,ag){call('adminAction',[T,a,ag.id],function(r){var res=$('res');res.innerHTML='';
if(r&&r.password){var b=el('div',null,'box');b.appendChild(el('div','New password for '+ag.id+': '+r.password));if(r.wa){var l=el('a','Send on WhatsApp');l.href=r.wa;l.target='_blank';b.appendChild(l)}res.appendChild(b)}load()})}
function drawMsgs(){var l=$('ml');l.innerHTML='';if(!D.messages.length){l.textContent='No notifications yet.';return}
D.messages.forEach(function(m){var d=el('div',null,'msg'+(m.show?'':' off'));d.appendChild(el('b',m.title||'(no title)'));d.appendChild(el('span','  '+m.date,'muted'));
if(m.text)d.appendChild(el('div',m.text));if(m.poster)d.appendChild(el('div','Poster: '+m.poster,'muted'));
d.appendChild(m.show?btn('Hide from agents','g',function(){call('adminShowMessage',[T,m.row,false],load)}):btn('Show again','w',function(){call('adminShowMessage',[T,m.row,true],load)}));l.appendChild(d)})}
function postMsg(){var f={title:$('mt').value,text:$('mx').value,poster:$('mp').value};call('adminPostMessage',[T,f],function(){$('mt').value=$('mx').value=$('mp').value='';$('ms').textContent='Sent. Agents see it within a few minutes.';setTimeout(function(){$('ms').textContent=''},6000);load()})}
function addAgent(){var f={name:$('an').value,csp:$('ac').value,mobile:$('am').value,bank:$('ab').value};call('adminAddAgent',[T,f],function(r){var b=$('ares');b.innerHTML='';var x=el('div',null,'box');
x.appendChild(el('div','Created. User ID: '+r.id+'   Password: '+r.password));if(r.wa){var l=el('a','Send on WhatsApp');l.href=r.wa;l.target='_blank';x.appendChild(el('br'));x.appendChild(l)}b.appendChild(x);
$('an').value=$('ac').value=$('am').value='';load()})}
if(T)start();
</script></body></html>`;
