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
 *     rows with Show = YES under the bell icon and pops up new ones once. "Send to" says who gets it:
 *       empty = every CSP; "CSP: id, id"; "ADMIN: id, id" (the admin's own test IDs);
 *       "DISTRICT: a | b"; "REGION: a | b" (from the District / Region columns of the Agents tab).
 *
 * Admin page: https://bharathkumar60.github.io/BC-Cloud/admin.html (log in with ADMIN_USER /
 * ADMIN_PASS from Project Settings > Script properties; run setupAdmin once to create them).
 *
 * BC Cloud calls this script as a web app (Deploy > New deployment > Web app,
 * Execute as: Me, Who has access: Anyone).
 */

var AGENT_COLS = ['User ID', 'Password', 'Status', 'PC ID', 'PC Name', 'Last Seen', 'BC Cloud Version'];
var MSG_HEADERS = ['Date', 'Title', 'Message', 'Poster link', 'Show', 'Video link', 'Send to', 'Repeat', 'Seconds on screen'];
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
  var col = { header: hdr, name: 0, csp: 0, mobile: 0, bank: 0, district: 0, region: 0, sync: 0, place: [] };
  AGENT_COLS.forEach(function (h) { col[h] = 0; });
  heads.forEach(function (h, i) {
    var k = norm_(h);
    if (/district|mandal|village|city|town|state|location|place|address|branch/.test(k) && col.place.length < 3) col.place.push(i + 1);
    if (!col.district && /^(district|dist)(name)?$/.test(k)) col.district = i + 1;
    if (!col.sync && k === 'maindata') col.sync = i + 1;
    if (!col.region && /^(region|rbo)(name)?$/.test(k)) col.region = i + 1;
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
  var r = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, Utilities.getUuid() + Utilities.getUuid() + Date.now());
  for (var i = 0; i < 8; i++) p += a.charAt((r[i] & 255) % a.length);   // not Math.random: hard to guess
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
      if (hasAgent && id && !pw) pw = defaultPass_() && !(col.bank && isAdminBank_(r[col.bank - 1])) ? DEFAULT_MARK : NEW_MARK + newPassword_();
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

var POSTER_UPLOAD = true;          // false in the copy deployed before Drive access is allowed
var DEFAULT_MARK = '*DEFAULT*';   // Password cell value: agent uses the default password and must change it

var DEFAULT_PASS_CACHE_ = null;
function defaultPass_() {
  if (DEFAULT_PASS_CACHE_ === null) DEFAULT_PASS_CACHE_ = String(props_().getProperty('DEFAULT_PASS') || '');
  return DEFAULT_PASS_CACHE_;
}
/** The password that really works for this agent (the default one while the cell says *DEFAULT*). */
var NEW_MARK = '*NEW*';          // Password cell starts with this: admin gave a new password, agent must choose own
function effPass_(a) { return a.password !== DEFAULT_MARK ? plainPass_(a.password) : a.staff ? '' : defaultPass_(); }   // every CSP knows the default one: never for an employee
function plainPass_(pw) { pw = String(pw || ''); return pw.indexOf(NEW_MARK) === 0 ? pw.slice(NEW_MARK.length) : pw; }
/** Why this cannot be the agent's own password; '' = it can. */
function badOwnPass_(a, np) {
  if (np.length < (a.staff ? 8 : 6)) return 'New password must have at least ' + (a.staff ? 8 : 6) + ' characters.';
  if (np === defaultPass_() || np === DEFAULT_MARK) return 'Choose your own password, not the default one.';
  if (mustChange_(a) && np === effPass_(a)) return 'Choose a new password of your own, not the one you were given.';
  if (np.indexOf('*') === 0) return 'Password must not start with *';
  if (/^['=+@-]/.test(np)) return 'Password must start with a letter or a number.';      // the sheet would read a formula
  if (np.toUpperCase() === a.id.toUpperCase()) return 'Password must not be the same as the User ID.';
  return '';
}
function setOwnPass_(a, np) { a.sh.getRange(a.row, a.col.Password).setNumberFormat('@').setValue(np); }
/** Must the agent choose an own password (default password, or one the admin just gave)? */
function mustChange_(a) { return a.password === DEFAULT_MARK || String(a.password).indexOf(NEW_MARK) === 0; }

var OWNER_ID = '1A6813';
/** RD's own User ID: BC Cloud opens SBI Kiosk there without the bank software. Other IDs: Script property OWNER_IDS.
 *  Not ADMIN_IDS: that one changes with every test notification, and may hold a CSP's ID. */
function isOwner_(id) {
  // read once in a run: adminData asks for every agent, and each read of a Script property takes time
  if (!OWNERS_) OWNERS_ = String(props_().getProperty('OWNER_IDS') || OWNER_ID).split(/[\s,|]+/).map(same_).filter(String);
  return OWNERS_.indexOf(same_(id)) >= 0;
}
var OWNERS_ = null;
/** Bank = Admin in the Agents tab (chosen on the admin page): an employee with full access in BC Cloud, as RD has.
 *  BC Cloud gets "admin", and SBI as the bank to start with. The same ID and password open the admin page, without the
 *  Software page (needMain_). Only the main admin (ADMIN_USER) makes, changes or removes them; MAIN DATA cannot. */
var ADMIN_BANK = 'ADMIN';
function isAdminBank_(bank) { return same_(bank) === ADMIN_BANK; }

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
               pc: g('PC ID'), pcName: g('PC Name'), name: g('name'), bank: isAdminBank_(g('bank')) ? 'SBI' : (g('bank') || 'SBI').toUpperCase(),
               staff: isAdminBank_(g('bank')), admin: isOwner_(g('User ID')) || isAdminBank_(g('bank')),
               mobile: g('mobile'), district: g('district'), region: g('region') };
    }
  }
  return null;
}

/** Column "First Login": the day an agent's BC Cloud first locked to a PC (added on first use). */
function firstLoginCol_(sh, col) {
  if (col['First Login']) return col['First Login'];
  var heads = sh.getRange(col.header, 1, 1, sh.getLastColumn()).getDisplayValues()[0];
  for (var i = 0; i < heads.length; i++) if (norm_(heads[i]) === 'firstlogin') return (col['First Login'] = i + 1);
  var c = sh.getLastColumn() + 1;
  sh.getRange(col.header, c).setValue('First Login').setFontWeight('bold').setBackground('#073B82').setFontColor('#FFFFFF');
  return (col['First Login'] = c);
}

function touch_(a, version, extra) {
  a.sh.getRange(a.row, a.col['Last Seen']).setValue(new Date());
  if (version) a.sh.getRange(a.row, a.col['BC Cloud Version']).setValue(noFormula_(version));
  if (extra) extra();
}

function messages_() {
  var m = SpreadsheetApp.getActive().getSheetByName('Messages');
  if (!m || m.getLastRow() < 2) return [];
  var rows = m.getRange(2, 1, m.getLastRow() - 1, 9).getValues(), out = [];
  rows.forEach(function (r, i) {
    if (String(r[4]).trim().toUpperCase() !== 'YES' || (!r[2] && !r[3] && !r[1] && !r[5])) return;
    var img = String(r[3] || '').trim(), mm = /\/d\/([A-Za-z0-9_-]{20,})|[?&]id=([A-Za-z0-9_-]{20,})/.exec(img);
    if (mm && img.indexOf('drive.google.com') >= 0) img = 'https://drive.google.com/uc?export=download&id=' + (mm[1] || mm[2]);
    var date = r[0] instanceof Date ? Utilities.formatDate(r[0], Session.getScriptTimeZone(), 'dd-MM-yyyy') : String(r[0] || '');
    var o = { id: msgId_(r), date: date, title: String(r[1] || ''), text: String(r[2] || ''), image: img };
    if (String(r[5] || '').trim()) o.video = String(r[5]).trim();
    if (String(r[6] || '').trim()) o.to = String(r[6]).trim();       // never leaves the server: see messagesFor_
    var rep = parseRepeat_(r[7]);
    if (rep) o.repeat = rep;
    if (r[0] instanceof Date) o.ts = r[0].getTime();                  // never leaves the server either
    var secs = parseSecs_(r[8]);
    if (secs) o.secs = secs;
    out.push(o);
  });
  return out.reverse();          // newest (lowest in the sheet) first
}

/** "Repeat" cell of a scrolling notification: "15|1798050600" = again every 15 minutes until that time (seconds). */
function parseRepeat_(s) {
  var m = /^(\d{1,4})\|(\d{9,11})$/.exec(String(s || '').trim());
  return m && +m[1] >= 1 ? { every: +m[1], until: +m[2] } : null;
}

/** {every: minutes, until: seconds} from the admin -> the cell. It always ends: at most 30 days from now. */
function repeatCell_(r) {
  if (!r) return '';
  var every = Math.round(+r.every), until = Math.round(+r.until), now = Date.now() / 1000;
  if (!(every >= 1 && every <= 1440)) throw new Error('Repeat must be from 1 minute to 24 hours');
  if (!(until > now)) throw new Error('The repeat must end later than now');
  return every + '|' + Math.min(until, Math.round(now + 30 * 86400));
}

/** "Seconds on screen" of a scrolling notification: 3 seconds to 1 hour. Empty = BC Cloud's own 60 seconds. */
function parseSecs_(v) { v = Math.round(+v); return v >= 3 && v <= 3600 ? v : 0; }
function secsCell_(v) {
  if (v === undefined || v === null || v === '' || +v === 0) return '';
  if (!parseSecs_(v)) throw new Error('Time on the screen must be from 3 seconds to 60 minutes');
  return parseSecs_(v);
}

/** Title or text for a cell. Google Sheets would turn "=…" or "+91…" into a formula and "24/12" into a date: ' keeps it text. */
function cellText_(s) {
  s = String(s === undefined || s === null ? '' : s).trim();
  return /^['=+@-]/.test(s) || (/\d/.test(s) && s.length < 40) ? "'" + s : s;
}

/** Text that came from a PC: never a formula in the sheet (it could read the other columns). */
function noFormula_(s) { s = String(s === undefined || s === null ? '' : s); return /^\s*['=+@-]/.test(s) ? "'" + s : s; }

/** A notification's ID, from its row in the Messages tab. An edit or a resend makes a new one: it is shown (and counted) again. */
function msgId_(r) {
  return Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, String(r[0]) + '|' + r[1] + '|' + r[2] + '|' + r[3] + (r[5] ? '|' + r[5] : ''))).slice(0, 12);
}

/** Admin notices for the quick poll; kept 60 s in the cache so hundreds of PCs do not read the sheet. */
function cachedMessages_() {
  var c = CacheService.getScriptCache(), v = c.get('messages');
  if (v) return JSON.parse(v);
  var m = messages_();
  try { c.put('messages', JSON.stringify(m), 60); } catch (e) {}
  return m;
}

/** "Send to" cell -> {kind, list}. Text it does not know goes to nobody rather than to everybody. */
function parseTo_(s) {
  s = String(s || '').trim();
  if (!s || /^all$/i.test(s)) return { kind: 'all', list: [] };
  var m = /^(csp|admin|district|region|bank)\s*:\s*([\s\S]+)$/i.exec(s);
  if (!m) return { kind: 'none', list: [] };
  var kind = m[1].toLowerCase(), byId = kind === 'csp' || kind === 'admin';
  return { kind: kind, list: m[2].split(byId ? /[\s,|]+/ : '|').map(function (x) { return x.trim(); }).filter(String) };
}
function same_(s) { return String(s || '').trim().replace(/\s+/g, ' ').toUpperCase(); }

/** What the admin page chose -> text for the "Send to" cell. */
function sendTo_(to) {
  if (!to || to.kind === 'all') return '';
  var byId = to.kind === 'csp' || to.kind === 'admin';
  if (!byId && !(to.kind in GROUPS)) throw new Error('Choose who gets the notification');
  var list = (to.list || []).map(function (x) { return byId ? same_(x) : String(x).trim(); }).filter(String);
  if (!list.length) throw new Error('Choose who gets the notification');
  if (to.kind === 'admin') props_().setProperty('ADMIN_IDS', list.join(','));      // offered again next time
  return to.kind.toUpperCase() + ': ' + list.join(byId ? ', ' : ' | ');
}

/** Where groups_() keeps each kind of group. The bank is compared by its short name: "State Bank of India" is SBI. */
var GROUPS = { district: 0, region: 1, bank: 2 };
/** User ID -> [district, region, bank]; kept 10 minutes, so the 3-minute polls do not read the sheet. */
function groups_() {
  var c = CacheService.getScriptCache(), v = c.get('groups2');
  if (v) return JSON.parse(v);
  var sh = agentsSheet_(), col = layout_(sh), n = sh.getLastRow() - col.header, out = {};
  if (n > 0 && col['User ID'] && (col.district || col.region || col.bank)) {
    sh.getRange(col.header + 1, 1, n, sh.getLastColumn()).getDisplayValues().forEach(function (r) {
      var id = same_(r[col['User ID'] - 1]);
      if (id) out[id] = [col.district ? same_(r[col.district - 1]) : '', col.region ? same_(r[col.region - 1]) : '', col.bank ? mainBank_(r[col.bank - 1]) : ''];
    });
  }
  try { c.put('groups2', JSON.stringify(out), 600); } catch (e) {}
  return out;
}

/** A one-time notification pops up on PCs that open within this time; later it is only under the bell. */
var NEWS_MS = 24 * 3600 * 1000;
/** The notices this User ID may see. The choice is made here, so an old BC Cloud never gets one meant for others. */
function messagesFor_(userId, all) {
  var id = same_(userId), g = null;
  return all.filter(function (m) {
    var to = parseTo_(m.to);
    if (to.kind === 'all') return true;
    if (!id || to.kind === 'none') return false;
    if (to.kind === 'csp' || to.kind === 'admin') return to.list.some(function (x) { return same_(x) === id; });
    g = g || groups_();
    var mine = (g[id] || [])[GROUPS[to.kind]];
    return !!mine && to.list.some(function (x) { return (to.kind === 'bank' ? mainBank_(x) : same_(x)) === mine; });
  }).map(function (m) {
    var o = {};
    for (var k in m) if (k !== 'to' && k !== 'ts') o[k] = m[k];
    // decided here, because a PC's clock can be wrong. old: BC Cloud keeps it under the bell and does not pop it up
    var over = o.repeat && o.repeat.until * 1000 < Date.now();
    if (over) delete o.repeat;
    if (over || (!o.repeat && m.ts && Date.now() - m.ts > NEWS_MS)) o.old = true;
    return o;
  });
}

function doGet(e) {
  if (e && e.parameter && e.parameter.action === 'uploadQueue') { syncMainIfDue_(); saveViewsIfDue_(); return out_({ ok: true, jobs: uploadQueue_() }); }   // for the GitHub poll
  return out_({ ok: true, service: 'BC Cloud' });
}

function doPost(e) {
  var b = {}; OWNERS_ = null;
  try { b = JSON.parse(e.postData.contents); } catch (err) { return out_({ ok: false, message: 'Bad request' }); }
  if (/^admin/.test(String(b.action || ''))) return out_(adminApi_(b));
  var mid = String(b.machine_id || '');
  if (!/^[a-f0-9]{64}$/.test(mid)) return out_({ ok: false, message: 'Bad request' });
  if (b.action === 'messages') {                         // quick poll every 3 minutes, no lock, no sheet
    var uid = String(b.user_id || '').toUpperCase().replace(/[^A-Z0-9_-]/g, '').slice(0, 30);
    if (uid) CacheService.getScriptCache().put('hb_' + uid, String(Date.now()) + '|' + String(b.app_version || '').slice(0, 20) +
                                                         (b.views === undefined ? '' : '|' + cleanViews_(b.views) + '|' + cleanDevices_(b.devices) + (b.needs === undefined ? '' : '|' + cleanNeeds_(b.needs))), 21600);
    var ans = { ok: true, messages: messagesFor_(uid, cachedMessages_()) }, ask = uid && b.needs !== undefined && openInstalls_()[uid];
    if (ask) installFor_(ans, ask.split('|'), b);        // "Install now" on the admin page (remoteinstall.py)
    return out_(ans);
  }
  var lock = LockService.getScriptLock();
  try { lock.waitLock(20000); } catch (err) { return out_({ ok: false, retry: true, message: 'Server busy, try again' }); }
  try {
    var a = findAgent_(b.user_id || '');

    if (b.action === 'login') {
      var cache = CacheService.getScriptCache(), key = 'fail_' + String(b.user_id || '').toUpperCase();
      var pcKey = 'failpc_' + mid, fails = +(cache.get(key) || 0), pcFails = +(cache.get(pcKey) || 0);
      if (fails >= MAX_FAILS || pcFails >= 20) return out_({ ok: false, message: 'Too many wrong tries. Wait 15 minutes.' });
      var eff = a ? effPass_(a) : '';
      if (!a || !eff || String(b.password || '') !== eff) {
        cache.put(key, String(fails + 1), 900);
        cache.put(pcKey, String(pcFails + 1), 3600);     // one PC guessing many User IDs
        if (a && !eff) return out_({ ok: false, relogin: true, message: 'No password is set for this User ID yet. Ask BC Cloud admin for your password.' });
        return out_({ ok: false, relogin: true, message: 'Wrong User ID or password' });
      }
      if (a.status === 'BLOCKED') return out_({ ok: false, relogin: true, message: 'This User ID is blocked. Contact BC Cloud support.' });
      if (a.pc && a.pc !== mid) return out_({ ok: false, relogin: true, message: 'This User ID is locked to another PC (' + (a.pcName || 'unknown') + '). Ask BC Cloud support to reset the PC.' });
      dropLogout_(a.id);                                  // logged in again: an old permission does not count any more
      touch_(a, b.app_version, function () {
        if (!a.pc) {
          var fc = firstLoginCol_(a.sh, a.col);
          if (!a.sh.getRange(a.row, fc).getDisplayValue()) a.sh.getRange(a.row, fc).setValue(new Date());
          a.sh.getRange(a.row, a.col['PC ID']).setNumberFormat('@').setValue(mid);
          a.sh.getRange(a.row, a.col['PC Name']).setValue(noFormula_(String(b.pc_name || '').slice(0, 60)));
        }
      });
      return out_({ ok: true, token: token_(a.id, mid, eff), user_id: a.id, name: a.name, bank: a.bank, mobile: a.mobile, district: a.district, region: a.region, admin: a.admin,
                    must_change: mustChange_(a), messages: messagesFor_(a.id, messages_()) });
    }

    if (b.action === 'changepass') {
      if (!a) return out_({ ok: false, relogin: true, message: 'User ID not found. Please log in again.' });
      if (a.status === 'BLOCKED') return out_({ ok: false, relogin: true, message: 'This User ID is blocked. Contact BC Cloud support.' });
      if (a.pc !== mid || String(b.token || '') !== token_(a.id, mid, effPass_(a)))
        return out_({ ok: false, relogin: true, message: 'Please log in again.' });
      if (b.old_password !== undefined && String(b.old_password) !== effPass_(a))
        return out_({ ok: false, message: 'Current password is wrong.' });
      var np = String(b.new_password || '');
      var bad = badOwnPass_(a, np);
      if (bad) return out_({ ok: false, message: bad });
      setOwnPass_(a, np);
      return out_({ ok: true, token: token_(a.id, mid, np), user_id: a.id, name: a.name, bank: a.bank, mobile: a.mobile, district: a.district, region: a.region, admin: a.admin });
    }

    if (b.action === 'check') {
      if (!a) return out_({ ok: false, relogin: true, message: 'User ID not found. Please log in again.' });
      if (a.status === 'BLOCKED') return out_({ ok: false, relogin: true, message: 'This User ID is blocked. Contact BC Cloud support.' });
      if (a.pc !== mid) return out_({ ok: false, relogin: true, message: 'This User ID was moved to another PC. Please log in again.' });
      if (String(b.token || '') !== token_(a.id, mid, effPass_(a))) return out_({ ok: false, relogin: true, message: 'Password changed. Please log in again.' });
      touch_(a, b.app_version);
      return out_({ ok: true, user_id: a.id, name: a.name, bank: a.bank, mobile: a.mobile, district: a.district, region: a.region, admin: a.admin, must_change: mustChange_(a), messages: messagesFor_(a.id, messages_()) });
    }
    if (b.action === 'logout') {                          // a CSP logs out only when the admin allows it
      if (!a || a.pc !== mid || String(b.token || '') !== token_(a.id, mid, effPass_(a)))
        return out_({ ok: false, relogin: true, message: 'Please log in again.' });
      return out_({ ok: true, state: logout_(a, b) });
    }
    if (b.action === 'report') {
      if (!a || a.pc !== mid || String(b.token || '') !== token_(a.id, mid, effPass_(a)))
        return out_({ ok: false, relogin: true, message: 'Please log in again.' });
      var evs = (b.events || []).slice(0, 50), rows = [];
      evs = evs.filter(function (ev) {                   // how far an "Install now" is: its own tab, not an activity
        if (ev.type !== 'remote') return true;
        try { installState_(a.id, ev); } catch (e) { Logger.log('install now: ' + e); }
        return false;
      });
      evs.forEach(function (ev) {
        var t = +ev.t ? new Date(+ev.t * 1000) : new Date();
        var r = Math.max(0, Math.min(5, +ev.rating || 0));
        rows.push([t, a.id, noFormula_(a.name), noFormula_(String(b.pc_name || a.pcName || '').slice(0, 60)), noFormula_(String(ev.type || '').slice(0, 20)),
                   noFormula_(String(ev.item || '').slice(0, 80)), noFormula_(String(ev.ver || '').slice(0, 40)),
                   ev.type === 'rating' ? '' : (ev.ok ? 'OK' : 'FAILED'), r || '', noFormula_(String(ev.detail || '').slice(0, ev.type === 'rating' || ev.type === 'feedback' ? 600 : ev.type === 'install' ? 900 : 200))]);
      });
      if (rows.length) {
        var act = activitySheet_();
        act.getRange(act.getLastRow() + 1, 1, rows.length, rows[0].length).setValues(rows);
      }
      return out_({ ok: true, saved: rows.length });
    }
    return out_({ ok: false, message: 'Unknown action' });
  } finally {
    lock.releaseLock();
  }
}

// ------------------------------------------------------------------ log out with the admin's permission
// Script property LOGOUT_REQ: {User ID: [state, time]}, state w = waiting, y = allowed, n = refused.
var LOGOUT_KEEP_MS = 24 * 3600000, LOGOUT_YES_MS = 3600000;      // a request waits a day; a permission counts for an hour
function logouts_() {
  var o = {}, now = Date.now();
  try { o = JSON.parse(props_().getProperty('LOGOUT_REQ') || '{}'); } catch (e) {}
  Object.keys(o).forEach(function (k) { if (now - o[k][1] > (o[k][0] === 'y' ? LOGOUT_YES_MS : LOGOUT_KEEP_MS)) delete o[k]; });
  return o;
}
function saveLogouts_(o) {
  var ids = Object.keys(o).sort(function (x, y) { return o[y][1] - o[x][1]; }).slice(0, 200), s = {};     // a property holds 9 KB
  ids.forEach(function (k) { s[k] = o[k]; });
  props_().setProperty('LOGOUT_REQ', JSON.stringify(s));
}
function dropLogout_(id) { var o = logouts_(), k = same_(id); if (o[k]) { delete o[k]; saveLogouts_(o); } }
/** From BC Cloud, inside doPost's lock and after the login was checked. */
function logout_(a, b) {
  var o = logouts_(), k = same_(a.id), r = o[k];
  if (b.op === 'done') {
    if (!a.admin && !(r && r[0] === 'y')) return r ? r[0] : '';
    dropLogout_(a.id);
    activitySheet_().appendRow([new Date(), a.id, noFormula_(a.name), noFormula_(String(b.pc_name || a.pcName || '').slice(0, 60)), 'logout', 'BC Cloud', noFormula_(String(b.app_version || '').slice(0, 40)), 'OK', '', '']);
    return '';
  }
  if (a.admin) return 'y';
  if (b.op === 'ask' && (!r || r[0] === 'n')) { r = o[k] = ['w', Date.now()]; saveLogouts_(o); }
  return r ? r[0] : '';
}
/** Allow / Don't allow on the admin page. */
function adminLogout(t, userId, yes) {
  needAdmin_(t);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var o = logouts_(), k = same_(userId);
    if (!o[k]) throw new Error('This request is no longer open.');
    o[k] = [yes ? 'y' : 'n', Date.now()]; saveLogouts_(o);
    return {};
  } finally { lock.releaseLock(); }
}

// ------------------------------------------------------------------ notification report
// Every quick poll of BC Cloud carries what happened to its last 15 notifications (msgviews.py), as
// "id~code~seconds~time,…". The poll only puts that in the cache, next to the heartbeat: no lock and no sheet, so
// logins do not wait. The 5-minute GitHub poll and the report itself copy it to the "Notification views" tab.
function cleanViews_(s) {
  return String(s || '').split(',').filter(function (x) { return /^[\w-]{6,24}~[a-z]~\d{1,4}~\d{9,11}$/.test(x); }).slice(-15).join(',');
}

/** Which devices are plugged in (devices.py): "mantra:1,gps:0". From BC Cloud 1.0.33 on. */
function cleanDevices_(s) {
  return String(s || '').split(',').filter(function (x) { return /^(morpho|mantra|iris|gps|printer|atm):[01]$/.test(x); }).slice(0, 6).join(',');
}

function viewRank_(p) { return p[1] === 'l' ? 5 : p[1] === 'x' ? (+p[2] > 3 ? 5 : 4) : p[1] === 't' ? 3 : p[1] === 's' ? 2 : p[1] === 'b' ? 1 : 0; }

/** Saved and new views of one CSP together: the stronger one stays (a new PC shows old notifications again). */
function mergeViews_(old, now) {
  var by = {};
  (old + ',' + now).split(',').forEach(function (x) {
    var p = x.split('~');
    if (p.length === 4 && (!by[p[0]] || viewRank_(p) >= viewRank_(by[p[0]]))) by[p[0]] = p;
  });
  return Object.keys(by).map(function (k) { return by[k]; }).sort(function (x, y) { return x[3] - y[3]; }).slice(-60)
               .map(function (p) { return p.join('~'); }).join(',');
}

/** {USER ID: views} of every BC Cloud that can report ('' = nothing yet). Saves what is new. */
function views_() {
  var ss = SpreadsheetApp.getActive(), sh = ss.getSheetByName('Notification views'), all = {}, rows = [], changed = false;
  if (sh && sh.getLastRow() > 1) rows = sh.getRange(2, 1, sh.getLastRow() - 1, 2).getValues();
  rows.forEach(function (r) { if (r[0]) all[String(r[0]).toUpperCase()] = String(r[1] || ''); });
  var ag = agentsSheet_(), col = layout_(ag), n = ag.getLastRow() - col.header, cache = CacheService.getScriptCache();
  var keys = n < 1 ? [] : ag.getRange(col.header + 1, col['User ID'], n, 1).getDisplayValues()
    .map(function (r) { return 'hb_' + String(r[0]).trim().toUpperCase(); }).filter(function (k) { return k.length > 3; });
  for (var c = 0; c < keys.length; c += 500) {
    var got = cache.getAll(keys.slice(c, c + 500));
    for (var k in got) {
      var p = String(got[k]).split('|'), id = k.slice(3);
      if (p.length < 3) continue;                            // an older BC Cloud: it cannot report
      var m = mergeViews_(all[id] || '', cleanViews_(p[2]));
      if (all[id] !== m) { all[id] = m; changed = true; }
    }
  }
  if (changed) {
    if (!sh) { sh = ss.insertSheet('Notification views'); sh.getRange(1, 1, 1, 2).setValues([['User ID', 'Views']]).setFontWeight('bold'); }
    var ids = Object.keys(all);
    sh.getRange(2, 1, ids.length, 2).setNumberFormat('@').setValues(ids.map(function (i) { return [i, all[i]]; }));
  }
  return all;
}

function saveViewsIfDue_() {
  var c = CacheService.getScriptCache();
  if (c.get('views_saved')) return;
  c.put('views_saved', '1', 540);
  try { views_(); } catch (e) { Logger.log('views: ' + e); }
  try { needs_(true); } catch (e) { Logger.log('needs: ' + e); }
}

function adminViews(t) { needAdmin_(t); return { views: views_() }; }

// ------------------------------------------------------------------ Install now (remoteinstall.py in BC Cloud)
// Every quick poll of BC Cloud says what does not work on its PC: "id~kind~version there~version wanted,…", kind m = missing,
// o = old, b = broken. '' = nothing. It goes in the cache with the heartbeat and every 9 minutes to the "Software needs" tab,
// so a PC that is off can be asked too. The admin's request is a row of the "Install now" tab; the PC gets its number with the
// next poll and answers with "remote" events in its report. One row per CSP: the newest request.
function cleanNeeds_(s) {
  return String(s || '').split(',').filter(function (x) { return /^[a-z0-9-]{2,40}~[mob]~[\w. -]{0,24}~[\w. -]{0,24}$/.test(x); }).slice(0, 12).join(',');
}

/** {USER ID: needs}. A PC that is on counts with what it said last; the others with what was saved. */
function needs_(save) {
  var ss = SpreadsheetApp.getActive(), sh = ss.getSheetByName('Software needs'), all = {}, changed = false;
  if (sh && sh.getLastRow() > 1) sh.getRange(2, 1, sh.getLastRow() - 1, 2).getDisplayValues().forEach(function (r) { if (r[0]) all[same_(r[0])] = cleanNeeds_(r[1]); });
  var ag = agentsSheet_(), col = layout_(ag), n = ag.getLastRow() - col.header, cache = CacheService.getScriptCache();
  var keys = n < 1 ? [] : ag.getRange(col.header + 1, col['User ID'], n, 1).getDisplayValues()
    .map(function (r) { return 'hb_' + same_(r[0]); }).filter(function (k) { return k.length > 3; });
  for (var c = 0; c < keys.length; c += 500) {
    var got = cache.getAll(keys.slice(c, c + 500));
    for (var k in got) {
      var p = String(got[k]).split('|'), id = k.slice(3);
      if (p.length < 5 || all[id] === p[4]) continue;        // an older BC Cloud does not say
      all[id] = p[4]; changed = true;
    }
  }
  if (save && changed) {
    if (!sh) { sh = ss.insertSheet('Software needs', ss.getSheets().length); sh.getRange(1, 1, 1, 2).setValues([['User ID', 'Needs']]).setFontWeight('bold'); }
    var ids = Object.keys(all);
    sh.getRange(2, 1, ids.length, 2).setNumberFormat('@').setValues(ids.map(function (i) { return [i, all[i]]; }));
  }
  return all;
}

// Software: the ids the admin chose, 'a,b'; empty = all that the PC needs
var INSTALL_HEADERS = ['User ID', 'Request', 'Asked by', 'State', 'State time', 'Details', 'Software'];
var INSTALL_DAYS = 30, INSTALL_OPEN = { asked: 1, waiting: 1, installing: 1 };
function installSheet_() {
  var ss = SpreadsheetApp.getActive(), sh = ss.getSheetByName('Install now');
  if (!sh) { sh = ss.insertSheet('Install now', ss.getSheets().length); sh.getRange(1, 1, 1, 7).setValues([INSTALL_HEADERS]).setFontWeight('bold'); }
  return sh;
}
/** {USER ID: {row, req, by, state, at, note, items}}; req and at are times in ms, kept as text. */
function installs_() {
  var sh = SpreadsheetApp.getActive().getSheetByName('Install now'), out = {};
  if (sh && sh.getLastRow() > 1) sh.getRange(2, 1, sh.getLastRow() - 1, 7).getDisplayValues().forEach(function (r, i) {
    if (r[0]) out[same_(r[0])] = { row: i + 2, req: r[1], by: r[2], state: r[3], at: +r[4] || 0, note: r[5], items: cleanItems_(r[6]) };
  });
  return out;
}
function cleanItems_(v) {
  return String(v || '').split(',').filter(function (x, i, a) { return /^[a-z0-9-]{2,40}$/.test(x) && a.indexOf(x) === i; }).slice(0, 20).join(',');
}
/** Adds the request to the answer of the quick poll. A BC Cloud before 25.9.50 cannot choose: it installs all that its PC needs. So it
    gets a request for chosen software only when it needs nothing else; the others wait until BC Cloud has updated itself. */
function installFor_(ans, ask, b) {
  var items = ask[1] ? ask[1].split(',') : [], need = cleanNeeds_(b.needs).split(',').filter(String).map(function (x) { return x.split('~')[0]; });
  if (items.length && !b.pick && (!need.length || need.some(function (n) { return items.indexOf(n) < 0; }))) return;
  ans.install = ask[0];
  if (items.length) ans.only = items.join(',');
}
function isOpen_(r) { return !!r && !!INSTALL_OPEN[r.state] && Date.now() - r.req < INSTALL_DAYS * 86400000; }
/** {USER ID: 'request|software'} still to be done; 60 s in the cache, so that 400 PCs do not read the sheet. */
function openInstalls_() {
  var c = CacheService.getScriptCache(), v = c.get('installs');
  if (v) return JSON.parse(v);
  var all = installs_(), out = {};
  for (var id in all) if (isOpen_(all[id])) out[id] = all[id].req + '|' + all[id].items;
  try { c.put('installs', JSON.stringify(out), 60); } catch (e) {}
  return out;
}
function saveInstall_(sh, row, id, r) {
  sh.getRange(row, 1, 1, 7).setNumberFormat('@').setValues([[id, r.req, r.by, r.state, String(r.at), r.note, r.items]]);
}

/** From the PC's report (its login was checked there). */
function installState_(id, ev) {
  var r = installs_()[same_(id)], st = String(ev.ver || '');
  if (!r || r.req !== String(ev.item || '') || !/^(waiting|installing|done|failed)$/.test(st)) return;
  if (!INSTALL_OPEN[r.state] && INSTALL_OPEN[st]) return;                                           // stopped or ended meanwhile
  r.state = st; r.at = Date.now(); r.note = noFormula_(String(ev.detail || '').slice(0, 300));
  saveInstall_(installSheet_(), r.row, same_(id), r);
  CacheService.getScriptCache().remove('installs');
}

/** Ask these CSPs' PCs to install the chosen software (ids of the update list), or without any all that they need: then only PCs
    where something is missing, old or broken. stop: do not ask any more. Chosen software joins a request that has not started. */
function adminInstallNow(t, ids, stop, items) {
  needAdmin_(t);
  if (!Array.isArray(ids) || !ids.length || ids.length > 1000) throw new Error('Choose a CSP first');
  var want = cleanItems_((items || []).join(','));
  if (items && items.length && !want) throw new Error('Choose a software first');
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var ag = agentsSheet_(), col = layout_(ag), n = ag.getLastRow() - col.header, may = {}, need = needs_(), all = installs_(), sh = installSheet_(), asked = 0, now = Date.now();
    if (n > 0) ag.getRange(col.header + 1, 1, n, ag.getLastColumn()).getDisplayValues().forEach(function (r) {
      var g = function (k) { return col[k] ? String(r[col[k] - 1]).trim() : ''; };
      if (g('User ID') && g('PC ID') && g('Status').toUpperCase() !== 'BLOCKED' && (isMain_() || !guarded_(g('User ID'), g('bank')))) may[same_(g('User ID'))] = 1;
    });
    ids.forEach(function (x) {
      var id = same_(x), r = all[id];
      if (stop) { if (!isOpen_(r) || r.state === 'installing') return; r.state = 'stopped'; r.at = now; r.note = ''; }
      else {
        if (!may[id] || (want ? need[id] === undefined : !need[id])) return;
        var all_ = want;
        if (isOpen_(r)) {
          if (!want || !r.items || r.state === 'installing') return;
          all_ = cleanItems_(r.items + ',' + want);
          if (all_ === r.items) return;
        }
        r = all[id] = { row: r ? r.row : Math.max(1, sh.getLastRow()) + 1, req: String(now), by: ACTOR.id, state: 'asked', at: now, note: '', items: all_ };
      }
      saveInstall_(sh, r.row, id, r); asked++;
    });
    CacheService.getScriptCache().remove('installs');
    return { count: asked };
  } finally { lock.releaseLock(); }
}

var ACTIVITY_HEADERS = ['Time', 'User ID', 'Name', 'PC Name', 'Event', 'Item', 'Version', 'Result', 'Rating', 'Details'];

/** Sheet "Activity": one row per open / install / uninstall / rating / feedback sent by BC Cloud. */
function activitySheet_() {
  var ss = SpreadsheetApp.getActive(), sh = ss.getSheetByName('Activity');
  if (!sh) {
    sh = ss.insertSheet('Activity');
    sh.getRange(1, 1, 1, ACTIVITY_HEADERS.length).setValues([ACTIVITY_HEADERS]).setFontWeight('bold');
    sh.setFrozenRows(1);
  }
  return sh;
}

/** Admin report: per agent opens / installs / failures / uninstalls / last use / ratings, plus recent events and what agents wrote (feedback). */
function adminReport(t) {
  needAdmin_(t);
  var sh = SpreadsheetApp.getActive().getSheetByName('Activity');
  var per = {}, recent = [], said = [], failed = [], done = {}, tz = Session.getScriptTimeZone(), counts = {};
  if (sh && sh.getLastRow() > 1) {
    var n = sh.getLastRow() - 1, start = Math.max(2, sh.getLastRow() - 20000 + 1);
    var v = sh.getRange(start, 1, sh.getLastRow() - start + 1, ACTIVITY_HEADERS.length).getValues();
    v.forEach(function (r) {
      var id = String(r[1] || '').toUpperCase();
      if (!id) return;
      var p = per[id] || (per[id] = { id: id, name: r[2], pc: r[3], opens: 0, installs: 0, failed: 0, uninstalls: 0,
                                       ratings: 0, ratingSum: 0, lastRating: '', last: 0, items: {} });
      var ts = r[0] instanceof Date ? r[0].getTime() : 0, ev = String(r[4]);
      if (ts > p.last) { p.last = ts; p.pc = r[3] || p.pc; p.name = r[2] || p.name; }
      if (ev === 'open') p.opens++;
      else if (ev === 'install') {
        if (r[7] === 'OK') { p.installs++; p.items[r[5]] = 1; counts[r[5]] = (counts[r[5]] || 0) + 1; done[id + '|' + r[5]] = ts; }
        else { p.failed++; failed.push({ ts: ts, id: id, name: r[2], pc: r[3], item: r[5], ver: r[6], detail: String(r[9] || '') }); }
      } else if (ev === 'uninstall') p.uninstalls++;
      else if (ev === 'rating' && +r[8]) { p.ratings++; p.ratingSum += +r[8]; p.lastRating = +r[8]; }
      if (ev === 'rating' || ev === 'feedback')
        said.push({ ts: ts, id: id, name: r[2], pc: r[3], ver: r[6], stars: +r[8] || 0, text: String(r[9] || '') });
    });
    v.slice(-150).reverse().forEach(function (r) {
      recent.push({ ts: r[0] instanceof Date ? r[0].getTime() : 0,
                    time: r[0] instanceof Date ? Utilities.formatDate(r[0], tz, 'dd-MM-yyyy HH:mm') : String(r[0]),
                    id: r[1], name: r[2], event: r[4], item: r[5], ver: r[6], result: r[7], rating: r[8], detail: r[9] });
    });
  }
  var agents = Object.keys(per).map(function (k) {
    var p = per[k];
    return { id: p.id, name: p.name, pc: p.pc, opens: p.opens, installs: p.installs, failed: p.failed,
             uninstalls: p.uninstalls, items: Object.keys(p.items).join(', '), lastRating: p.lastRating,
             avgRating: p.ratings ? Math.round(p.ratingSum / p.ratings * 10) / 10 : '',
             lastTs: p.last, last: p.last ? Utilities.formatDate(new Date(p.last), tz, 'dd-MM-yyyy HH:mm') : '' };
  }).sort(function (x, y) { return y.lastTs - x.lastTs; });                 // last used on top
  recent.sort(function (x, y) { return y.ts - x.ts; });
  said.sort(function (x, y) { return y.ts - x.ts; });
  failed.sort(function (x, y) { return y.ts - x.ts; });
  failed = failed.slice(0, 300);
  failed.forEach(function (f) { f.fixed = (done[f.id + '|' + f.item] || 0) > f.ts; });       // it went in later
  return { agents: agents, recent: recent, feedback: said.slice(0, 500), failures: failed, items: counts, log: isMain_() ? adminLogRows_() : null };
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
    var pwx = 'IF(' + pw + '="' + DEFAULT_MARK + '","(default password: ask BC Cloud admin)",IF(LEFT(' + pw + ',5)="' + NEW_MARK + '",MID(' + pw + ',6,99),' + pw + '))';
    f.push(['=IF(LEN(' + mob + ')<10,"",HYPERLINK("https://wa.me/91"&RIGHT(' + mob + ',10)&"?text="&ENCODEURL("Namaste "&' + nm + '&", BC Cloud login details:"&CHAR(10)&"User ID: "&' + id + '&CHAR(10)&"Password: "&' + pwx + '&CHAR(10)&CHAR(10)&"BC Cloud open chesi ee ID tho login avvandi. Ee ID mee PC ki matrame pani chestundi. Evariki share cheyakandi."),"Send"))']);
  }
  sh.getRange(col.header + 1, headCol, n, 1).setFormulas(f);
}

// ------------------------------------------------------------------ MAIN DATA (the admin's own master list)
// Another Google Sheet, only ever read. Script properties:
//   MAIN_SHEET  its spreadsheet ID (not in this file: the repo is public)     MAIN_TAB  tab name, "Main Data" if empty
//   MAIN_SYNC   "on" = write the changes; anything else = only count them (trial run)
//   MAIN_ADD    "all", "SBI" (only that bank) or "new" (only codes added to the sheet after the start)
// The "Main Data" column of the Agents tab holds what was last taken over for that CSP:
//   empty = never in MAIN DATA (left alone)   "OK <hash>"   "MISSING <time>"   "REMOVED <date>" (blocked by the sync)
// It runs at most every 10 minutes, started by the GitHub poll and by the admin page, so it needs no trigger.

var MAIN_EVERY_MS = 10 * 60 * 1000, MAIN_MAX_GONE = 10;

function mainDistrict_(s) {
  s = String(s || '').trim().replace(/\s+/g, ' ');
  if (/konaseema/i.test(s)) return 'Konaseema';                         // also "Dr. B.R. Ambedkar Konaseema"
  if (s.length > 4 && s === s.toUpperCase() && !/^(SPSR|YSR|NTR)\b/.test(s))
    s = s.toLowerCase().replace(/(^|\s)\S/g, function (c) { return c.toUpperCase(); });
  return s;
}
function mainBank_(s) {
  var k = norm_(s);
  var m = { statebankofindia: 'SBI', bankofbaroda: 'BOB', bankofindia: 'BOI', punjabnationalbank: 'PNB', idbibank: 'IDBI',
            indianbank: 'INDIAN BANK', indianbk: 'INDIAN BANK' };
  return m[k] || same_(s);
}

/** Banks RD does not use BC Cloud for. The sync leaves their MAIN DATA rows out: such a CSP is never added, changed or
 *  blocked by it. Exact short name, so Bank of India (BOI) is not touched. */
var DROP_BANKS = ['INDIAN BANK'];
function dropped_(bank) { return DROP_BANKS.indexOf(mainBank_(bank)) >= 0; }

/** Run in the editor. First droppedBanksCheck: only counts. Then droppedBanksRemove: copies those agents to their own tab,
 *  checks the copy and takes them off the Agents tab. To bring one back, copy its row from that tab. */
function droppedBanksCheck() { return droppedBanks_(false); }
function droppedBanksRemove() { return droppedBanks_(true); }
function droppedBanks_(remove) {
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var sh = agentsSheet_(), col = layout_(sh), n = sh.getLastRow() - col.header, w = sh.getLastColumn(), banks = {}, rows = [], onPc = 0;
    if (!col.bank || n < 1) throw new Error('No Bank column or no agents');
    var v = sh.getRange(col.header + 1, 1, n, w).getDisplayValues();
    v.forEach(function (r, i) {
      if (!same_(r[col['User ID'] - 1])) return;
      var b = mainBank_(r[col.bank - 1]) || '(blank)';
      banks[b] = (banks[b] || 0) + 1;
      if (dropped_(r[col.bank - 1])) { rows.push(i); if (col['PC ID'] && r[col['PC ID'] - 1]) onPc++; }
    });
    var res = { before: banks, found: rows.length, onPc: onPc, removed: 0 };
    var main = readMain_();                                              // Indian Bank in MAIN DATA, another bank here: stays, the admin decides
    if (main) res.otherBankHere = v.filter(function (r) { return main.dropped[same_(r[col['User ID'] - 1])] && !dropped_(r[col.bank - 1]); }).length;
    if (remove && rows.length) {
      var ss = SpreadsheetApp.getActive(), name = 'Removed Indian Bank ' + Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'dd-MM-yyyy HHmm');
      if (ss.getSheetByName(name)) throw new Error('The tab "' + name + '" is already there');
      var tab = ss.insertSheet(name), copy = [sh.getRange(col.header, 1, 1, w).getDisplayValues()[0]].concat(rows.map(function (i) { return v[i]; }));
      tab.getRange(1, 1, copy.length, w).setNumberFormat('@').setValues(copy);
      SpreadsheetApp.flush();
      if (JSON.stringify(tab.getRange(1, 1, copy.length, w).getDisplayValues()) !== JSON.stringify(copy)) throw new Error('The copy is not complete. Nothing was removed.');
      for (var k = rows.length - 1; k >= 0; k--) sh.deleteRow(col.header + 1 + rows[k]);     // from the bottom: the rows above keep their place
      SpreadsheetApp.flush();
      res.removed = rows.length; res.tab = name; res.left = sh.getLastRow() - col.header;
      CacheService.getScriptCache().remove('groups2');
    }
    Logger.log(JSON.stringify(res));
    return res;
  } finally { lock.releaseLock(); }
}

/** MAIN DATA as [{id, name, mobile, bank, district, region}]. Throws when it does not look like the list. */
function readMain_() {
  var id = props_().getProperty('MAIN_SHEET');
  if (!id) return null;
  var sh = SpreadsheetApp.openById(id).getSheetByName(props_().getProperty('MAIN_TAB') || 'Main Data');
  if (!sh || sh.getLastRow() < 2) throw new Error('MAIN DATA tab is missing or empty');
  var v = sh.getDataRange().getDisplayValues(), at = {};                 // all rows, also those a filter hides
  v[0].forEach(function (h, i) { at[norm_(h)] = i; });
  ['bccode', 'bcname', 'newdistrict', 'region', 'bank'].forEach(function (k) {
    if (at[k] === undefined) throw new Error('MAIN DATA has no column for ' + k);
  });
  var mob = at.mobile !== undefined ? at.mobile : at.mobileno !== undefined ? at.mobileno : at.bcname + 1;   // its heading is empty
  var seen = {}, out = [];
  out.dropped = {}; out.all = 0;                                          // all: with the dropped banks, to see a half-empty sheet
  v.slice(1).forEach(function (r) {
    var code = same_(r[at.bccode]).replace(/\s/g, '');
    if (!/^[A-Z0-9_-]{4,20}$/.test(code) || seen[code]) return;
    seen[code] = 1; out.all++;
    if (dropped_(r[at.bank])) { out.dropped[code] = 1; return; }
    var m = String(r[mob] || '').replace(/\D/g, '');
    out.push({ id: code, name: String(r[at.bcname]).trim(), mobile: m.length >= 10 && m.length <= 12 ? m.slice(-10) : '', bank: isAdminBank_(r[at.bank]) ? '' : mainBank_(r[at.bank]),
               district: mainDistrict_(r[at.newdistrict]), region: String(r[at.region] || '').trim() });
  });
  return out;
}

function mainHash_(x) {
  return Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.MD5,
    [x.name, x.mobile, x.bank, x.district, x.region].join('|'))).slice(0, 10);
}

function agentCol_(sh, col, key, title) {
  if (col[key]) return;
  var c = sh.getLastColumn() + 1;
  sh.getRange(col.header, c).setValue(title).setFontWeight('bold').setBackground('#073B82').setFontColor('#FFFFFF');
  col[key] = c;
}

/** One pass. force = the admin looked at a big drop and says it is right. Returns the counts, also kept in the MAIN_STATUS property for the admin page. */
function syncMain_(force) {
  var p = props_(), on = p.getProperty('MAIN_SYNC') === 'on', now = Date.now(), st = { at: now, on: on };
  try {
    var main = readMain_();                                              // outside the lock: logins do not wait for it
    if (!main) return null;
    st.rows = main.length;
    var last = +(p.getProperty('MAIN_ROWS') || 0);
    if (!main.length || (!force && main.all < last * 0.9)) { st.drop = !!main.length; throw new Error('MAIN DATA has only ' + main.all + ' members, it had ' + last + '. Nothing was changed.'); }
    var lock = LockService.getScriptLock(); lock.waitLock(20000);
    try { applyMain_(main, on, now, st, force); } finally { lock.releaseLock(); }
    if (on) {
      if (!st.held) p.setProperty('MAIN_ROWS', String(main.all));
      if (st.added || st.updated || st.linked) CacheService.getScriptCache().remove('groups2');
      if (st.added) try { makeWhatsAppLinks(); } catch (e) {}
    }
  } catch (e) { st.error = String((e && e.message) || e); }
  p.setProperty('MAIN_STATUS', JSON.stringify(st));
  return st;
}

function applyMain_(main, on, now, st, force) {
  var p = props_(), sh = agentsSheet_(), col = layout_(sh);
  if (!col['User ID']) throw new Error('Agents tab has no User ID column');
  if (on) {
    agentCol_(sh, col, 'district', 'District'); agentCol_(sh, col, 'region', 'Region'); agentCol_(sh, col, 'sync', 'Main Data');
  }
  var n = sh.getLastRow() - col.header, w = sh.getLastColumn();
  var rows = n > 0 ? sh.getRange(col.header + 1, 1, n, w).getDisplayValues() : [];
  var byId = {}, have = {}, today = Utilities.formatDate(new Date(now), Session.getScriptTimeZone(), 'dd-MM-yyyy');
  main.forEach(function (x) { byId[x.id] = x; });
  st.linked = st.updated = st.added = st.blocked = st.back = st.notInMain = st.missing = 0;
  var put = function (i, key, val) {                                     // an empty cell in MAIN DATA never wipes a value here
    if (!col[key] || val === '' || String(rows[i][col[key] - 1]).trim() === val) return;
    if (!on) return;
    var c = sh.getRange(col.header + 1 + i, col[key]);
    if (key === 'mobile') c.setNumberFormat('@');
    c.setValue(val);
  };
  var gone = [];
  rows.forEach(function (r, i) {
    var id = same_(r[col['User ID'] - 1]);
    if (!id) return;
    have[id] = 1;
    if (col.bank && isAdminBank_(r[col.bank - 1])) return;                // an employee: not in MAIN DATA, never changed or blocked by it
    var x = byId[id], mark = col.sync ? String(r[col.sync - 1]).trim() : '';
    if (!x) {
      if (main.dropped[id]) return;                                      // a bank BC Cloud leaves out: neither gone nor blocked
      if (!mark) st.notInMain++;
      else if (mark.indexOf('REMOVED') !== 0) gone.push({ i: i, mark: mark });
      return;
    }
    var ok = 'OK ' + mainHash_(x);
    if (mark === ok) return;
    if (!mark) {                                                         // first meeting: only what BC Cloud did not have
      st.linked++;
      if (same_(r[col.name - 1]) !== same_(x.name)) st.nameDiff = (st.nameDiff || 0) + 1;
      if (x.mobile && String(r[col.mobile - 1]).replace(/\D/g, '').slice(-10) !== x.mobile) st.mobileDiff = (st.mobileDiff || 0) + 1;
    } else {
      if (mark.indexOf('REMOVED') === 0) {
        st.back++;
        if (same_(r[col.Status - 1]) === 'BLOCKED' && mark.indexOf('was blocked') < 0) put(i, 'Status', 'ACTIVE');
      } else st.updated++;
      put(i, 'name', x.name); put(i, 'mobile', x.mobile); put(i, 'bank', x.bank);
    }
    put(i, 'district', x.district); put(i, 'region', x.region); put(i, 'sync', ok);
  });

  // gone from MAIN DATA: noted first, login blocked when still gone in a later pass. Many at once = a broken sheet, not people leaving
  st.missing = gone.length;
  if (gone.length > MAIN_MAX_GONE && !force) st.held = gone.length;
  else gone.forEach(function (g) {
    var m = /^MISSING (\d+)$/.exec(g.mark);
    if (!m && !force) put(g.i, 'sync', 'MISSING ' + now);
    else if (force || now - m[1] >= MAIN_EVERY_MS * 0.9) {
      var was = same_(rows[g.i][col.Status - 1]) === 'BLOCKED';           // blocked by the admin before: stays so if the row returns
      st.blocked++; put(g.i, 'Status', 'BLOCKED'); put(g.i, 'sync', 'REMOVED ' + today + (was ? ' (was blocked)' : ''));
    }
  });

  // in MAIN DATA only
  var rule = p.getProperty('MAIN_ADD') || '', skip = {}, add = [];
  (p.getProperty('MAIN_SKIP') || '').split(',').forEach(function (c) { if (c) skip[c] = 1; });
  var fresh = main.filter(function (x) { return !have[x.id]; });
  st.onlyMain = fresh.length;
  if (on && rule && p.getProperty('MAIN_SKIP') === null) {               // the start: remember who the admin left out
    fresh.forEach(function (x) { if (rule === 'new' || (rule !== 'all' && x.bank !== rule)) skip[x.id] = 1; });
    p.setProperty('MAIN_SKIP', Object.keys(skip).join(','));
  }
  if (rule) add = fresh.filter(function (x) { return !skip[x.id] && (rule === 'all' || rule === 'new' || x.bank === rule); });
  st.added = add.length;
  if (!on || !add.length) return;
  var dp = defaultPass_(), block = add.map(function (x) {
    var r = [];
    for (var c = 0; c < w; c++) r.push('');
    var set = function (k, v) { if (col[k]) r[col[k] - 1] = v; };
    set('name', x.name); set('csp', x.id); set('mobile', x.mobile); set('bank', x.bank); set('district', x.district); set('region', x.region);
    set('User ID', x.id); set('Password', dp ? DEFAULT_MARK : NEW_MARK + newPassword_()); set('Status', 'ACTIVE'); set('sync', 'OK ' + mainHash_(x));
    return r;
  });
  var start = sh.getLastRow() + 1;
  ['csp', 'mobile', 'User ID', 'Password'].forEach(function (k) { if (col[k]) sh.getRange(start, col[k], block.length, 1).setNumberFormat('@'); });
  sh.getRange(start, 1, block.length, w).setValues(block);
}

/** Called often; really runs once in 10 minutes. */
function syncMainIfDue_() {
  try {
    var c = CacheService.getScriptCache();
    if (!props_().getProperty('MAIN_SHEET') || c.get('mainsync')) return;
    c.put('mainsync', '1', MAIN_EVERY_MS / 1000);
    syncMain_();
  } catch (e) {}
}
function mainStatus_() { try { return JSON.parse(props_().getProperty('MAIN_STATUS') || 'null'); } catch (e) { return null; } }
function adminSyncMain(t, force) { needAdmin_(t); return syncMain_(!!force); }
/** Run in the editor: counts only, no names. */
function testMainData() { Logger.log('MAINDATA ' + JSON.stringify(syncMain_())); }

// ------------------------------------------------------------------ admin page (docs/admin.html)
// One login for the admin: post messages, add agents, block / unblock, reset PC, new password.
// The admin User ID and password are in Project Settings > Script properties (ADMIN_USER, ADMIN_PASS).

function setupAdmin() {
  var p = props_();
  if (!p.getProperty('ADMIN_USER')) p.setProperty('ADMIN_USER', 'ADMIN');
  if (!p.getProperty('ADMIN_PASS')) p.setProperty('ADMIN_PASS', newPassword_() + newPassword_().slice(0, 2));
  Logger.log('ADMINLOGIN ' + p.getProperty('ADMIN_USER') + ' ' + p.getProperty('ADMIN_PASS'));
}

/** Admin login token: changes every 12 hours, so a copied token stops working within a day,
    and at once when the admin password changes. */
function adminToken_(slot) {
  var p = props_(), u = p.getProperty('ADMIN_USER'), pw = p.getProperty('ADMIN_PASS');
  if (!u || !pw) return '';
  if (slot === undefined) slot = Math.floor(Date.now() / 43200000);
  return token_('ADMIN', 'admin|' + slot, u.toUpperCase() + '|' + pw);
}

/** Who is asking: {main: true} or, for an employee, {main: false, agent: row of the Agents tab}. Set by needAdmin_. */
var ACTOR = null;

function needAdmin_(t) {
  var now = Math.floor(Date.now() / 43200000), good = adminToken_(now);
  t = String(t || ''); ACTOR = null;
  if (good && (t === good || t === adminToken_(now - 1))) { ACTOR = { main: true, id: String(props_().getProperty('ADMIN_USER')).toUpperCase(), name: '' }; return; }
  var m = /^E\.([A-Z0-9_-]{2,30})\.[0-9a-f]{64}$/.exec(t), a = m && findAgent_(m[1]);
  if (!a || !staffOk_(a) || (t !== staffToken_(a, now) && t !== staffToken_(a, now - 1))) throw new Error('Please log in again.');
  ACTOR = { main: false, id: a.id, name: a.name, agent: a };
}
/** An employee's token goes by the row as it is now: blocked, deleted, another bank or a new password ends it at once. */
function staffOk_(a) { return a.staff && a.status !== 'BLOCKED' && !!effPass_(a) && !mustChange_(a); }
function staffToken_(a, slot) {
  if (slot === undefined) slot = Math.floor(Date.now() / 43200000);
  return 'E.' + a.id.toUpperCase() + '.' + token_(a.id, 'staff|' + slot, effPass_(a));
}
function isMain_() { return !!(ACTOR && ACTOR.main); }
/** The main admin only: software, and everything about Admin users. */
function needMain_(t, why) { needAdmin_(t); if (!isMain_()) throw new Error(why || 'Only the main admin can do this.'); }
function guarded_(id, bank) { return isAdminBank_(bank) || isOwner_(id); }
function mayChange_(id, bank) { if (!isMain_() && guarded_(id, bank)) throw new Error('Only the main admin can change an Admin user.'); }

/** Who did what on the admin page: tab "Admin log" (no passwords in it). A fault here never stops the work itself. */
var LOG_HEADERS = ['Time', 'Admin', 'Name', 'Action', 'For', 'Details'];
function adminLog_(b) {
  try {
    if (!ACTOR) return;
    var a = b.agent || {}, m = b.msg || {}, u = b.upload || {}, to = m.to ? (m.to.kind || '') + (m.to.list && m.to.list.length ? ': ' + m.to.list.join(', ') : '') : '';
    var what = { adminAction: [b.op, b.user_id], adminInstallNow: [b.stop ? 'stop install now' : 'install now', (b.ids || []).join(', '), (b.items || []).join(', ')], adminAddAgent: ['add agent', b.logId || a.csp, [a.name, a.bank].join(', ')], adminEditAgent: ['edit agent', b.user_id, [a.name, a.mobile, a.bank].join(', ')],
                 adminSetDefaultPass: ['default password'], adminPostMessage: ['send notification', to, m.title || m.text], adminEditMessage: ['edit notification', to, m.title || m.text],
                 adminShowMessage: [b.show ? 'show notification' : 'hide notification', 'row ' + b.row], adminResendMessage: ['resend notification', 'row ' + b.row], adminDeleteMessage: ['delete notification', 'row ' + b.row],
                 adminSyncMain: b.force ? ['MAIN DATA: block those who left'] : null, adminChangePass: ['own password'], adminLogout: [b.yes ? 'allow log out' : 'refuse log out', b.user_id], adminUploadPublish: ['publish software', u.name || u.job, u.version] }[b.action];
    if (!what) return;
    var ss = SpreadsheetApp.getActive(), sh = ss.getSheetByName('Admin log');
    if (!sh) { sh = ss.insertSheet('Admin log', ss.getSheets().length); sh.appendRow(LOG_HEADERS); }
    sh.appendRow([new Date(), ACTOR.id, noFormula_(ACTOR.name), what[0], noFormula_(String(what[1] || '').slice(0, 200)), noFormula_(String(what[2] || '').slice(0, 200))]);
    if (sh.getLastRow() > 5000) sh.deleteRows(2, 1000);
  } catch (e) {}
}
function adminLogRows_() {
  var sh = SpreadsheetApp.getActive().getSheetByName('Admin log'), n = sh ? Math.min(200, sh.getLastRow() - 1) : 0;
  if (n < 1) return [];
  return sh.getRange(sh.getLastRow() - n + 1, 1, n, LOG_HEADERS.length).getValues().reverse().map(function (r) {
    return { ts: r[0] instanceof Date ? r[0].getTime() : 0, id: String(r[1]), name: String(r[2]), action: String(r[3]), target: String(r[4]), detail: String(r[5]) };
  });
}

/** A browser where the admin logged in before gets a signed key (kept in that browser only). Wrong tries from
 *  other browsers lock only those (5 per 15 minutes, all of them together); the admin's own browser keeps its
 *  own allowance, so a stranger guessing cannot lock the admin out. */
function devTag_(user) { return user === String(props_().getProperty('ADMIN_USER') || '').toUpperCase() ? 'adminpage' : 'adminpage|' + user; }   // a key counts only for its own user
function adminDevKey_(user) { var id = Utilities.getUuid(); return id + '.' + token_('DEV', id, devTag_(user)); }
function adminDevOk_(k, user) {
  var m = /^([0-9a-f-]{36})\.([0-9a-f]{64})$/.exec(String(k || ''));
  return m && token_('DEV', m[1], devTag_(user)) === m[2] ? m[1] : '';
}

/** The main admin (Script properties), or an employee: Bank = Admin in the Agents tab, with their BC Cloud User ID and
 *  password. The first time an employee must choose an own password: {choose: true}, then again with newPass. */
function adminLogin(user, pass, dev, newPass) {
  user = String(user || '').trim().toUpperCase(); pass = String(pass || '');
  var cache = CacheService.getScriptCache(), devId = adminDevOk_(dev, user);
  var key = devId ? 'fail_ADMINDEV_' + devId : 'fail_ADMINPAGE', limit = devId ? 10 : 5;
  var fails = +(cache.get(key) || 0);
  if (fails >= limit) throw new Error('Too many wrong tries. Wait 15 minutes.');
  var p = props_(), main = !!p.getProperty('ADMIN_PASS') && user === String(p.getProperty('ADMIN_USER')).toUpperCase(), a = null;
  var ok = main && pass === p.getProperty('ADMIN_PASS');
  if (!main && /^[A-Z0-9_-]{2,30}$/.test(user)) {
    a = findAgent_(user);
    ok = !!a && a.staff && !!effPass_(a) && pass === effPass_(a);
  }
  if (!ok) {
    cache.put(key, String(fails + 1), 900);
    throw new Error('Wrong admin ID or password');
  }
  if (a && a.status === 'BLOCKED') throw new Error('This User ID is blocked.');
  if (a && mustChange_(a)) {
    if (!newPass) return { choose: true };
    var bad = badOwnPass_(a, String(newPass));
    if (bad) throw new Error(bad);
    var lock = LockService.getScriptLock(); lock.waitLock(20000);
    try {
      a = findAgent_(user);                                              // rows may have moved while waiting
      if (!a || !a.staff || a.status === 'BLOCKED' || pass !== effPass_(a)) throw new Error('Please log in again.');
      setOwnPass_(a, String(newPass)); SpreadsheetApp.flush();
    } finally { lock.releaseLock(); }
    a = findAgent_(user);
    if (!a || !staffOk_(a)) throw new Error('Please log in again.');
  }
  cache.remove(key);
  return { token: a ? staffToken_(a) : adminToken_(), dev: devId ? dev : adminDevKey_(user) };
}

/** bccloud.in's State Admin opens the admin page without a second password. The State login's own server says whether
 *  that session is a State Admin's (it answers getLoginHistory to nobody else); a DM's or an ended session gets nothing. */
var STATE_API = 'https://script.google.com/macros/s/AKfycbxzaXO8ore_lJxBnHxtole7fxtsec_9pI1te52Ojh3Flcw7aLKX4AaNwiXRfAIP_QpZ/exec';
function adminFromState_(t) {
  t = String(t || '');
  if (/^[0-9a-f]{64}$/.test(t)) {
    var r = null;
    try { r = JSON.parse(UrlFetchApp.fetch(STATE_API + '?action=getLoginHistory&token=' + t, { muteHttpExceptions: true }).getContentText()); } catch (e) {}
    var good = r && r.success === true && Array.isArray(r.loginHistory) && adminToken_();
    if (good) return good;
  }
  throw new Error('State Admin login needed.');
}

/** Admin changes their own password from the admin page; returns a fresh login token. */
function adminChangePass(t, oldPass, newPass) {
  needAdmin_(t);
  if (!isMain_()) {                                                      // an employee: the same password as in BC Cloud
    var lock = LockService.getScriptLock(); lock.waitLock(20000);
    try {
      var a = findAgent_(ACTOR.id);
      if (!a || !staffOk_(a)) throw new Error('Please log in again.');
      if (String(oldPass || '') !== effPass_(a)) throw new Error('Current password is wrong');
      var bad = badOwnPass_(a, String(newPass || ''));
      if (bad) throw new Error(bad);
      setOwnPass_(a, String(newPass)); SpreadsheetApp.flush();
      return staffToken_(findAgent_(ACTOR.id));
    } finally { lock.releaseLock(); }
  }
  var p = props_();
  if (String(oldPass || '') !== p.getProperty('ADMIN_PASS')) throw new Error('Current password is wrong');
  newPass = String(newPass || '');
  if (newPass.length < 8) throw new Error('New password must have at least 8 characters');
  p.setProperty('ADMIN_PASS', newPass);
  return adminToken_();
}

/** The password for the WhatsApp message; '' = no message can be sent. */
function waPass_(mobile, pw) {
  if (String(mobile || '').replace(/\D/g, '').length < 10) return '';
  return pw === DEFAULT_MARK ? defaultPass_() : plainPass_(pw);      // '': no password to send yet, press New password first
}
function waLink_(mobile, name, id, pw, staff) {
  pw = waPass_(mobile, pw);
  return pw ? 'https://wa.me/91' + String(mobile).replace(/\D/g, '').slice(-10) + '?text=' + encodeURIComponent(waText_(name, id, pw, staff)) : '';
}
function waText_(name, id, pw, staff) {
  // *...* is bold in WhatsApp; User ID and password stay without marks (copying a message copies the marks too)
  return ['🙏 నమస్తే *' + String(name).replace(/[*\s]+/g, ' ').trim() + '* గారు,',
           '',
           '🔐 *మీ BC Cloud Login Details:*',
           '',
           '🆔 *User ID:* ' + id,
           '',
           '🔑 *Password:* ' + pw,
           '',
           '💻 BC Cloud Application ఓపెన్ చేసి, పై User ID & Passwordతో లాగిన్ అవ్వండి.',
           ''].concat(staff ? ['🛠️ *Admin page* (అదే User ID, Password):', 'https://bharathkumar60.github.io/BC-Cloud/admin.html', ''] : [],
           ['📥 *BC Cloud Download Link:*',
           'https://github.com/Bharathkumar60/BC-Cloud/releases/latest/download/BC.Cloud.exe',
           '',
           '🖥️ పై లింక్ ద్వారా Application డౌన్లోడ్ చేసుకొని, మీ కంప్యూటర్లో ఇన్స్టాల్ చేసుకోండి.',
           '',
           '⚠️ *ముఖ్యమైన సూచనలు:*',
           '',
           '✅ ఈ Login ID మీ PCకి మాత్రమే పనిచేస్తుంది.',
           '',
           '🚫 మీ User ID & Password ఇతరులకు షేర్ చేయకండి.',
           '',
           '🔄 మొదటిసారి లాగిన్ అయిన వెంటనే మీ సొంత Password సెట్ చేసుకోండి.',
           '',
           '🤝 *Thank you – BC Cloud*']).join('\n');
}

/** lite = the web page: the long WhatsApp text goes once (waText) and each agent has only the password for it (wp),
 *  not a 3 KB link each. The phone app asks without lite and gets the links (wa) as before. */
function adminData(t, lite) {
  needAdmin_(t);
  var sh = agentsSheet_(), col = layout_(sh), n = sh.getLastRow() - col.header, agents = [], outs = logouts_();
  if (n > 0) {
    var v = sh.getRange(col.header + 1, 1, n, sh.getLastColumn()).getDisplayValues();
    var heads = sh.getRange(col.header, 1, 1, sh.getLastColumn()).getDisplayValues()[0];
    heads.forEach(function (h, i) { if (norm_(h) === 'firstlogin') col['First Login'] = i + 1; });
    // real times (not the sheet's display text, whose day/month order depends on the sheet's locale)
    var tz = Session.getScriptTimeZone();
    var rawCol = function (k) { return col[k] ? sh.getRange(col.header + 1, col[k], n, 1).getValues() : null; };
    var seenRaw = rawCol('Last Seen'), firstRaw = rawCol('First Login');
    var ts = function (raw, i) { var x = raw && raw[i][0]; return x instanceof Date ? x.getTime() : 0; };
    var fmt = function (t) { return t ? Utilities.formatDate(new Date(t), tz, 'dd-MM-yyyy HH:mm') : ''; };
    // live heartbeats (BC Cloud polls every 3 minutes, also when it only runs by the clock)
    var hb = {};
    try {
      var keys = v.map(function (r) { return col['User ID'] ? 'hb_' + String(r[col['User ID'] - 1]).trim().toUpperCase() : ''; })
                  .filter(function (k) { return k.length > 3; });
      keys = keys.concat(keys.map(function (k) { return 'fail_' + k.slice(3); }));    // wrong-password locks too
      for (var c = 0; c < keys.length; c += 500) { var got = CacheService.getScriptCache().getAll(keys.slice(c, c + 500)); for (var k in got) hb[k] = got[k]; }
    } catch (e) {}
    var need = {}, inst_ = {};
    try { need = needs_(); inst_ = installs_(); } catch (e) {}
    var inst = function (id) { var r = inst_[id]; return r ? { state: INSTALL_OPEN[r.state] && !isOpen_(r) ? 'stopped' : r.state, at: r.at, req: +r.req, by: r.by, note: r.note, items: r.items } : undefined; };
    v.forEach(function (r, i) {
      var g = function (k) { return col[k] ? String(r[col[k] - 1]).trim() : ''; };
      if (!g('User ID')) return;
      var live = String(hb['hb_' + g('User ID').toUpperCase()] || '').split('|');
      var staff = isAdminBank_(g('bank')), admin = staff || isOwner_(g('User ID'));                      // as guarded_
      var send = !(admin && !isMain_()) && !(staff && g('Password') === DEFAULT_MARK);                  // the message holds the password
      agents.push({ id: g('User ID'), name: g('name'), csp: g('csp'), mobile: g('mobile'), bank: mainBank_(g('bank')), district: g('district'), region: g('region'), main: g('sync').split(' ')[0], status: g('Status'),
                    pc: g('PC Name') || (g('PC ID') ? 'yes' : ''), ver: g('BC Cloud Version'),
                    seenTs: ts(seenRaw, i), seen: ts(seenRaw, i) ? fmt(ts(seenRaw, i)) : g('Last Seen'),
                    firstTs: ts(firstRaw, i), first: ts(firstRaw, i) ? fmt(ts(firstRaw, i)) : g('First Login'),
                    liveTs: +live[0] || 0, liveVer: live[1] || '', devices: live[3] || '', needs: need[same_(g('User ID'))], install: inst(same_(g('User ID'))),
                    locked: +(hb['fail_' + g('User ID').toUpperCase()] || 0) >= MAX_FAILS,
                    pwdefault: g('Password') === DEFAULT_MARK,
                    out: (outs[same_(g('User ID'))] || [])[0] === 'w' ? outs[same_(g('User ID'))][1] : undefined,      // asks to log out
                    place: col.place.map(function (c) { return String(r[c - 1]).trim(); }).filter(String).join(', '),
                    locked_admin: !isMain_() && admin,
                    admin: admin || undefined,       // not a CSP: the page and the phone app leave them out of every count
                    wp: lite && send ? waPass_(g('mobile'), g('Password')) : undefined,
                    wa: lite ? undefined : send ? waLink_(g('mobile'), g('name'), g('User ID'), g('Password'), staff) : '' });
    });
  }
  var msgs = [], m = SpreadsheetApp.getActive().getSheetByName('Messages');
  if (m && m.getLastRow() > 1) {
    var raw = m.getRange(2, 1, m.getLastRow() - 1, 9).getValues();
    m.getRange(2, 1, m.getLastRow() - 1, 7).getDisplayValues().forEach(function (r, i) {
      msgs.push({ row: i + 2, id: msgId_(raw[i]), ts: raw[i][0] instanceof Date ? raw[i][0].getTime() : 0, date: r[0], title: r[1], text: r[2], poster: r[3], show: String(r[4]).toUpperCase() === 'YES', video: r[5], to: parseTo_(r[6]), repeat: parseRepeat_(raw[i][7]), secs: parseSecs_(raw[i][8]) });
    });
  }
  return { waText: lite ? { csp: waText_('{name}', '{id}', '{pw}', false), staff: waText_('{name}', '{id}', '{pw}', true) } : undefined,
           agents: agents, messages: msgs.reverse(), defaultSet: !!defaultPass_(), posterUpload: POSTER_UPLOAD, videoField: true, softwareUpload: isMain_(), softPinSet: softPinSet_(), me: { main: isMain_(), id: ACTOR.id, name: ACTOR.name }, sendTo: true, sendBank: true, adminBank: true, views: true, repeat: true, screenTime: true, installNow: true, mainData: mainStatus_(),
           adminIds: String(props_().getProperty('ADMIN_IDS') || OWNER_ID) };
}

/** End the "Too many wrong tries" wait for these User IDs and PCs. */
function clearFails_(ids, pcs) {
  var keys = [];
  (ids || []).forEach(function (id) { if (id) keys.push('fail_' + String(id).trim().toUpperCase()); });
  (pcs || []).forEach(function (pc) { if (pc) keys.push('failpc_' + String(pc).trim()); });
  var cache = CacheService.getScriptCache();
  for (var c = 0; c < keys.length; c += 500) cache.removeAll(keys.slice(c, c + 500));
}

function adminAction(t, action, userId) {
  needAdmin_(t);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var a = findAgent_(userId);
    if (!a) throw new Error('User ID not found');
    mayChange_(a.id, a.staff ? ADMIN_BANK : '');
    if (action !== 'block' && action !== 'delete') clearFails_([a.id], [a.pc]);   // a fresh start also ends a wrong-password lock
    if (action === 'block') a.sh.getRange(a.row, a.col.Status).setValue('BLOCKED');
    else if (action === 'unblock') a.sh.getRange(a.row, a.col.Status).setValue('ACTIVE');
    else if (action === 'delete') {
      a.sh.deleteRow(a.row);
      var sk = props_().getProperty('MAIN_SKIP');                         // still in MAIN DATA: the sync must not add it again
      if (sk !== null) props_().setProperty('MAIN_SKIP', (sk ? sk + ',' : '') + same_(a.id));
    }
    else if (action === 'unlock') clearFails_([a.id], [a.pc]);
    else if (action === 'resetpc') { a.sh.getRange(a.row, a.col['PC ID']).clearContent(); a.sh.getRange(a.row, a.col['PC Name']).clearContent(); }
    else if (action === 'newpass') {
      var pw = newPassword_();
      a.sh.getRange(a.row, a.col.Password).setNumberFormat('@').setValue(NEW_MARK + pw);   // first login: choose own
      var mob = a.col.mobile ? a.sh.getRange(a.row, a.col.mobile).getDisplayValue() : '';
      return { password: pw, wa: waLink_(mob, a.name, a.id, NEW_MARK + pw, a.staff) };
    } else throw new Error('Unknown action');
    return {};
  } finally { lock.releaseLock(); }
}

/** Bank from the admin page, for the cell: plain capitals, so nothing in it can become a formula. */
function bankCell_(b) {
  b = same_(b);
  if (b && !/^[A-Z][A-Z0-9 .&()-]{1,39}$/.test(b)) throw new Error('Choose the bank');
  return b;
}

function adminEditAgent(t, userId, f) {
  needAdmin_(t);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var a = findAgent_(userId);
    if (!a) throw new Error('User ID not found');
    var name = String(f.name || '').trim(), bank = bankCell_(f.bank), out = {};
    if (!name) throw new Error('Name is needed');
    mayChange_(a.id, a.staff ? ADMIN_BANK : ''); mayChange_('', bank);
    if (a.col.name) a.sh.getRange(a.row, a.col.name).setValue(noFormula_(name));
    if (a.col.mobile && f.mobile !== undefined) a.sh.getRange(a.row, a.col.mobile).setNumberFormat('@').setValue(String(f.mobile || '').replace(/\D/g, ''));
    if (a.col.bank && bank) {
      if (isAdminBank_(bank) && !a.staff) {                              // a CSP becomes an employee: a fresh password, before the rights
        var pw = NEW_MARK + newPassword_();
        setOwnPass_(a, pw); clearFails_([a.id], [a.pc]);
        out = { password: plainPass_(pw), wa: waLink_(f.mobile !== undefined ? f.mobile : a.mobile, name, a.id, pw, true) };
      }
      a.sh.getRange(a.row, a.col.bank).setValue(bank);
    }
    CacheService.getScriptCache().remove('groups2');           // a bank-wise notification goes by the new bank at once
    return out;
  } finally { lock.releaseLock(); }
}

/** Video link for a notification: YouTube or a Google Drive file shared with "Anyone with the link". */
function videoLink_(v) {
  v = String(v || '').trim();
  if (!v) return '';
  if (!/^https:\/\/(www\.|m\.)?(youtube\.com|youtu\.be|drive\.google\.com)\//.test(v)) throw new Error('Video link must be a YouTube or Google Drive link');
  return v;
}

function msgHeader_(m) {
  if (!m.getRange(1, 6).getValue()) m.getRange(1, 6).setValue('Video link');
  if (!m.getRange(1, 7).getValue()) m.getRange(1, 7).setValue('Send to');
  if (!m.getRange(1, 8).getValue()) m.getRange(1, 8).setValue('Repeat');
  if (!m.getRange(1, 9).getValue()) m.getRange(1, 9).setValue('Seconds on screen');
}

/** The row of a message. Rows move when another admin (web page, phone app) deletes or resends one, so the page also
 *  sends the message's id: then the row is found by that id, and nothing is changed if it is gone. */
function msgRow_(row, id) {
  var m = SpreadsheetApp.getActive().getSheetByName('Messages'), last = m ? m.getLastRow() : 0;
  row = +row;
  if (id && last > 1) {
    var v = m.getRange(2, 1, last - 1, 6).getValues(), is = function (r) { return r >= 2 && r <= last && msgId_(v[r - 2]) === String(id); };
    if (!is(row)) for (row = last; row > 1 && !is(row); row--);
  }
  if (!m || !(row >= 2 && row <= last)) throw new Error(id ? 'This notification was changed or deleted. Refresh and try again.' : 'Message not found. Refresh and try again.');
  return { m: m, row: row };
}

/** One change to the Messages tab at a time: two admins at once must not move rows under each other. */
function msgLock_(work) {
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try { var out = work(); SpreadsheetApp.flush(); return out; } finally { lock.releaseLock(); CacheService.getScriptCache().remove('messages'); }
}

function adminEditMessage(t, row, f, id) {
  needAdmin_(t);
  var title = String(f.title || '').trim(), text = String(f.text || '').trim(), poster = String(f.poster || '').trim();
  var video = videoLink_(f.video);
  if (!title && !text && !poster && !video) throw new Error('Type a message or a poster link');
  if (poster && !/^https:\/\//.test(poster)) throw new Error('Poster link must start with https://');
  var to = f.to === undefined ? null : sendTo_(f.to);        // an older admin app sends none: keep what it was
  var rep = f.repeat === undefined ? null : repeatCell_(f.repeat), secs = f.secs === undefined ? null : secsCell_(f.secs);   // the same for these
  return msgLock_(function () {
    var x = msgRow_(row, id);
    msgHeader_(x.m);
    var was = x.m.getRange(x.row, 1, 1, 7).getValues()[0];
    var news = [title, text, poster, video].join('|') !== [was[1], was[2], was[3], was[5]].map(function (v) { return String(v).trim(); }).join('|') ||
               (to !== null && to !== String(was[6]).trim());
    if (news && was[0] instanceof Date && Date.now() - was[0].getTime() > NEWS_MS / 2) x.m.getRange(x.row, 1).setValue(new Date());   // changed, or for other CSPs: it is news again
    if (rep !== null) x.m.getRange(x.row, 8).setNumberFormat('@').setValue(rep);
    if (secs !== null) x.m.getRange(x.row, 9).setValue(secs);
    if (to !== null) x.m.getRange(x.row, 7).setValue(to);
    x.m.getRange(x.row, 2, 1, 3).setValues([[cellText_(title), cellText_(text), poster]]);
    x.m.getRange(x.row, 6).setValue(video);
    return {};
  });
}

function adminDeleteMessage(t, row, id) {
  needAdmin_(t);
  return msgLock_(function () {
    var x = msgRow_(row, id);
    x.m.deleteRow(x.row);
    return {};
  });
}

/** Resend: the message moves to the bottom (newest) with today's date, so every BC Cloud shows it again,
    also where it was already closed. */
function adminResendMessage(t, row, id) {
  needAdmin_(t);
  return msgLock_(function () {
    var x = msgRow_(row, id), v = x.m.getRange(x.row, 1, 1, 9).getValues()[0], rep = parseRepeat_(v[7]), now = new Date();
    if (rep) {                                    // it repeats for as long as it did the first time
      var len = v[0] instanceof Date ? rep.until - v[0].getTime() / 1000 : 0;
      rep = len > 0 ? rep.every + '|' + Math.round(now.getTime() / 1000 + len) : '';
    }
    x.m.appendRow([now, cellText_(v[1]), cellText_(v[2]), v[3], 'YES', v[5], v[6], rep || '', parseSecs_(v[8]) || '']);
    x.m.deleteRow(x.row);                         // last: if the line above fails, nothing is lost
    return {};
  });
}

function adminAddAgent(t, f) {
  needAdmin_(t);
  var name = String(f.name || '').trim(), csp = String(f.csp || '').trim().toUpperCase(), mobile = String(f.mobile || '').replace(/\D/g, '');
  if (!name) throw new Error('Name is needed');
  if (csp && !/^[A-Z0-9_-]{2,30}$/.test(csp)) throw new Error('CSP code: only letters and numbers');
  if (csp && csp === String(props_().getProperty('ADMIN_USER') || '').toUpperCase()) throw new Error('User ID ' + csp + ' already exists');
  var bank = bankCell_(f.bank) || 'SBI', staff = isAdminBank_(bank);
  mayChange_(csp, bank);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var sh = agentsSheet_(), col = layout_(sh);
    if (staff && !col.bank) throw new Error('The Agents tab has no Bank column');
    var id = csp;
    if (id && findAgent_(id)) throw new Error('User ID ' + id + ' already exists');
    if (!id) {
      var maxNo = 10000, n = sh.getLastRow() - col.header;
      if (n > 0) sh.getRange(col.header + 1, col['User ID'], n, 1).getDisplayValues().forEach(function (r) {
        var m = /^BC(\d+)$/i.exec(r[0]); if (m) maxNo = Math.max(maxNo, +m[1]); });
      id = 'BC' + (maxNo + 1);
    }
    var row = sh.getLastRow() + 1, pw = defaultPass_() && !staff ? DEFAULT_MARK : NEW_MARK + newPassword_();   // first login: choose own
    if (col.name) sh.getRange(row, col.name).setValue(noFormula_(name));
    if (col.csp) sh.getRange(row, col.csp).setNumberFormat('@').setValue(csp);
    if (col.mobile) sh.getRange(row, col.mobile).setNumberFormat('@').setValue(mobile);
    if (col.bank) sh.getRange(row, col.bank).setValue(bank);
    sh.getRange(row, col['User ID']).setNumberFormat('@').setValue(id);
    sh.getRange(row, col.Password).setNumberFormat('@').setValue(pw);
    sh.getRange(row, col.Status).setValue('ACTIVE');
    var out = { id: id, password: pw === DEFAULT_MARK ? 'default (must change)' : plainPass_(pw), wa: waLink_(mobile, name, id, pw, staff) };
  } finally { lock.releaseLock(); }
  CacheService.getScriptCache().remove('groups2');
  try { makeWhatsAppLinks(); } catch (e) {}      // outside the lock: logins never wait for this
  return out;
}

function adminPostMessage(t, f) {
  needAdmin_(t);
  var title = String(f.title || '').trim(), text = String(f.text || '').trim(), poster = String(f.poster || '').trim();
  var video = videoLink_(f.video);
  if (!title && !text && !poster && !video) throw new Error('Type a message or a poster link');
  if (poster && !/^https:\/\//.test(poster)) throw new Error('Poster link must start with https://');
  var to = sendTo_(f.to), rep = repeatCell_(f.repeat), secs = secsCell_(f.secs);
  return msgLock_(function () {
    var ss = SpreadsheetApp.getActive(), m = ss.getSheetByName('Messages');
    if (!m) { m = ss.insertSheet('Messages'); m.appendRow(MSG_HEADERS); }
    msgHeader_(m);
    m.appendRow([new Date(), cellText_(title), cellText_(text), poster, 'YES', video, to, rep, secs]);
    return {};
  });
}

function adminShowMessage(t, row, show, id) {
  needAdmin_(t);
  return msgLock_(function () {
    var x = msgRow_(row, id);
    x.m.getRange(x.row, 5).setValue(show ? 'YES' : 'NO');
    return {};
  });
}

/** The admin page (docs/admin.html on GitHub Pages) posts {action: 'admin…', token, …} here. */
/** Admin sets the default password (kept only in Script properties, never in GitHub).
 *  Agents who never logged in (no PC yet) and have no own password switch to it; others keep theirs. */
function adminSetDefaultPass(t, pass) {
  needAdmin_(t);
  pass = String(pass || '');
  if (pass.length < 6) throw new Error('Default password must have at least 6 characters');
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    props_().setProperty('DEFAULT_PASS', pass);
    DEFAULT_PASS_CACHE_ = pass;
    var sh = agentsSheet_(), col = layout_(sh), n = sh.getLastRow() - col.header, moved = 0, kept = 0, already = 0;
    if (n > 0) {
      var v = sh.getRange(col.header + 1, 1, n, sh.getLastColumn()).getDisplayValues();
      var pws = v.map(function (r) { return [r[col.Password - 1]]; });
      v.forEach(function (r, i) {
        if (!String(r[col['User ID'] - 1]).trim()) return;
        if (col.bank && isAdminBank_(r[col.bank - 1])) { kept++; return; }      // an employee never gets the password every CSP knows
        if (pws[i][0] === DEFAULT_MARK) { already++; return; }
        if (String(r[col['PC ID'] - 1]).trim()) { kept++; return; }    // already logged in: keeps own password
        pws[i][0] = DEFAULT_MARK; moved++;
      });
      sh.getRange(col.header + 1, col.Password, n, 1).setNumberFormat('@').setValues(pws);
      // agents who tried the default before it was saved are locked out: let them try again now
      clearFails_(v.map(function (r) { return r[col['User ID'] - 1]; }), v.map(function (r) { return r[col['PC ID'] - 1]; }));
    }
    return { moved: moved, kept: kept, already: already };
  } finally { lock.releaseLock(); }
}

// ------------------------------------------------------------------ posters uploaded from the admin page
// Saved in the Drive folder "BC Cloud posters" (made on first use), shared as "anyone with the link"
// so every BC Cloud can download it. The admin page shrinks photos before sending them.
function posterFolder_() {
  var p = props_(), id = p.getProperty('POSTER_FOLDER');
  if (id) { try { return DriveApp.getFolderById(id); } catch (e) {} }
  var f = DriveApp.createFolder('BC Cloud posters');
  p.setProperty('POSTER_FOLDER', f.getId());
  return f;
}
/** Run once from the editor to allow Drive access (Google asks for permission). */
function authorizePosters() { posterFolder_(); }

function adminUploadPoster(t, data) {
  needAdmin_(t);
  var m = /^data:image\/(jpeg|png);base64,([A-Za-z0-9+\/=]+)$/.exec(String(data || ''));
  if (!m) throw new Error('Choose a JPG or PNG image');
  var bytes = Utilities.base64Decode(m[2]);
  if (bytes.length > 3 * 1024 * 1024) throw new Error('Poster is too big (max 3 MB)');
  var name = 'poster-' + Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyyMMdd-HHmmss') + (m[1] === 'png' ? '.png' : '.jpg');
  var f = posterFolder_().createFile(Utilities.newBlob(bytes, 'image/' + m[1], name));
  f.setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);
  return { link: 'https://drive.google.com/file/d/' + f.getId() + '/view' };
}

/* ------------------------------------------------------------------ admin upload of new software
   The admin page sends the installer straight to the admin's Google Drive (resumable upload, so big files work).
   The job waits in a queue here. A GitHub workflow (admin-upload-poll.yml) asks for the queue every few minutes
   (no GitHub key is kept here), copies the file into a release and reads its name / version / installer type
   (package-stage.yml). The admin checks that and presses Publish; the next poll publishes it (package-publish.yml).
   If script property GH_TOKEN holds a GitHub key with "Actions: read and write", jobs also start at once. */
var GH_REPO = 'Bharathkumar60/BC-Cloud';
var ADMIN_ORIGIN = 'https://bharathkumar60.github.io';

function uploadFolder_() {
  var p = props_(), id = p.getProperty('UPLOAD_FOLDER');
  if (id) { try { return DriveApp.getFolderById(id); } catch (e) {} }
  var f = DriveApp.createFolder('BC Cloud software uploads');
  p.setProperty('UPLOAD_FOLDER', f.getId());
  return f;
}

function uploadJobs_() { try { return JSON.parse(props_().getProperty('UPLOAD_JOBS') || '{}'); } catch (e) { return {}; } }
function saveUploadJobs_(j) {
  var now = Date.now();
  Object.keys(j).forEach(function (k) { if (now - j[k].t > 3 * 86400000) delete j[k]; });   // forget after 3 days
  props_().setProperty('UPLOAD_JOBS', JSON.stringify(j));
}

/** Start a GitHub job at once when a key is set; without one (or if GitHub refuses) the next poll does it. */
function ghDispatch_(workflow, inputs) {
  var t = props_().getProperty('GH_TOKEN');
  if (!t || !/^(github_pat_|ghp_)/.test(t)) return false;
  try {
    var r = UrlFetchApp.fetch('https://api.github.com/repos/' + GH_REPO + '/actions/workflows/' + workflow + '/dispatches', {
      method: 'post', contentType: 'application/json', muteHttpExceptions: true,
      headers: { Authorization: 'Bearer ' + t, Accept: 'application/vnd.github+json', 'User-Agent': 'BC-Cloud-admin' },
      payload: JSON.stringify({ ref: 'main', inputs: inputs }) });
    return r.getResponseCode() === 204;
  } catch (e) { return false; }
}

/** For the GitHub poll: jobs still to check or to publish. No secrets in it. */
function uploadQueue_() {
  var j = uploadJobs_(), out = [];
  Object.keys(j).forEach(function (k) {
    var x = j[k];
    if (x.done) return;
    out.push({ job: k, drive_id: x.drive_id, file_name: x.file_name, pkg: x.pkg, publish: x.publish || null });
  });
  return out;
}

/** Software PIN: a second lock on the Software page. Only a salted hash is kept, in script property SOFT_PIN;
 *  the PIN is never in the page, the repository or the sheet. 5 wrong tries lock the Software page for 15 minutes. */
function pinHash_(pin) { return token_('SOFTPIN', 'pin', String(pin)); }
function softPinSet_() { return !!props_().getProperty('SOFT_PIN'); }
function needSoftPin_(pin) {
  var h = props_().getProperty('SOFT_PIN');
  if (!h) throw new Error('Set the Software PIN first.');
  var cache = CacheService.getScriptCache(), n = +(cache.get('softpin_fails') || 0);
  if (n >= 5) throw new Error('Too many wrong PINs. Try again after 15 minutes.');
  if (pinHash_(String(pin || '')) !== h) {
    cache.put('softpin_fails', String(n + 1), 900);
    throw new Error('Wrong Software PIN.');
  }
}
/** Check the PIN (opening the page), set it the first time, or change it (old PIN needed). */
function adminSoftPin(t, pin, newPin) {
  needMain_(t, 'Only the main admin can use the Software page.');
  if (newPin !== undefined && newPin !== null && newPin !== '') {
    newPin = String(newPin);
    if (!/^[0-9]{4,12}$/.test(newPin)) throw new Error('PIN must be 4 to 12 digits.');
    if (softPinSet_()) needSoftPin_(pin);
    props_().setProperty('SOFT_PIN', pinHash_(newPin));
    return { pinSet: true };
  }
  needSoftPin_(pin);
  CacheService.getScriptCache().remove('softpin_fails');
  return { ok: true };
}

/** Step 1: a Drive upload link the admin page sends the file to (the file never passes through this script). */
function adminUploadStart(t, f, pin) {
  needMain_(t, 'Only the main admin can use the Software page.'); needSoftPin_(pin);
  var name = String(f.name || '').trim(), size = +f.size || 0;
  if (!/^[A-Za-z0-9._()\ +-]{3,120}\.(exe|msi|zip)$/i.test(name)) throw new Error('Choose an .exe, .msi or .zip file (simple file name, no special characters).');
  if (size < 1024 || size > 1500 * 1024 * 1024) throw new Error('File size must be under 1.5 GB.');
  var r = UrlFetchApp.fetch('https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&supportsAllDrives=true', {
    method: 'post', contentType: 'application/json; charset=UTF-8', muteHttpExceptions: true,
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), Origin: ADMIN_ORIGIN,
               'X-Upload-Content-Type': 'application/octet-stream', 'X-Upload-Content-Length': String(size) },
    payload: JSON.stringify({ name: name, parents: [uploadFolder_().getId()] })
  });
  var url = r.getHeaders()['Location'] || r.getHeaders()['location'];
  if (r.getResponseCode() !== 200 || !url) throw new Error('Google Drive did not accept the upload (' + r.getResponseCode() + ').');
  return { url: url };
}

/** Step 2: the file is in Drive. Share it for the GitHub job only and queue the check. */
function adminUploadCheck(t, f, pin) {
  needMain_(t, 'Only the main admin can use the Software page.'); needSoftPin_(pin);
  var id = String(f.fileId || ''), pkg = String(f.pkg || '').trim().toLowerCase();
  if (!/^[A-Za-z0-9_-]{20,}$/.test(id)) throw new Error('Upload not found');
  if (!/^[a-z0-9-]{2,40}$/.test(pkg)) throw new Error('Choose the software');
  var file = DriveApp.getFileById(id), inFolder = false, ps = file.getParents();
  while (ps.hasNext()) if (ps.next().getId() === uploadFolder_().getId()) inFolder = true;
  if (!inFolder) throw new Error('Upload not found');
  file.setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);
  var job = Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyMMdd-HHmmss') + '-' + Utilities.getUuid().slice(0, 4);
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try { var j = uploadJobs_(); j[job] = { t: Date.now(), drive_id: id, file_name: file.getName(), pkg: pkg }; saveUploadJobs_(j); }
  finally { lock.releaseLock(); }
  var now = ghDispatch_('package-stage.yml', { job: job, drive_id: id, file_name: file.getName(), pkg: pkg });
  return { job: job, started: now };
}

/** The check's result (staging/<job>.json on the staging branch), or {status:'checking'}. */
function adminUploadStatus(t, job) {
  needMain_(t, 'Only the main admin can use the Software page.');
  job = String(job || '');
  if (!/^[a-z0-9-]{6,40}$/.test(job)) throw new Error('Bad job');
  var r = UrlFetchApp.fetch('https://raw.githubusercontent.com/' + GH_REPO + '/staging/staging/' + job + '.json?t=' + Date.now(),
                            { muteHttpExceptions: true, headers: { 'Cache-Control': 'no-cache' } });
  if (r.getResponseCode() !== 200) return { status: 'checking' };
  var d = JSON.parse(r.getContentText());
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    var j = uploadJobs_(), x = j[job];
    if (x && (d.status === 'failed' || d.status === 'published') && !x.done) {
      x.done = true;
      try { DriveApp.getFileById(x.drive_id).setSharing(DriveApp.Access.PRIVATE, DriveApp.Permission.NONE); } catch (e) {}
      saveUploadJobs_(j);
    }
    if (x && x.publish && d.status === 'ready') d.status = 'publishing';
  } finally { lock.releaseLock(); }
  return d;
}

/** Step 3: the admin checked name and version: queue it for the software list. */
function adminUploadPublish(t, f, pin) {
  needMain_(t, 'Only the main admin can use the Software page.'); needSoftPin_(pin);
  var job = String(f.job || ''), version = String(f.version || '').trim();
  if (!/^[a-z0-9-]{6,40}$/.test(job)) throw new Error('Bad job');
  if (!/^[0-9A-Za-z][0-9A-Za-z.\-_ ]{0,40}$/.test(version)) throw new Error('Type the version');
  var p = { version: version, name: String(f.name || '').trim().slice(0, 80).replace(/[^\w .()+&\/-]/g, ''),
            bank: String(f.bank || 'common').toLowerCase().replace(/[^a-z]/g, '') || 'common',
            testers: String(f.testers || '').toUpperCase().replace(/[^A-Z0-9,]/g, '') };
  var lock = LockService.getScriptLock(); lock.waitLock(20000);
  try { var j = uploadJobs_(); if (!j[job]) throw new Error('Upload not found. Upload it again.'); j[job].publish = p; saveUploadJobs_(j); }
  finally { lock.releaseLock(); }
  var now = ghDispatch_('package-publish.yml', { job: job, version: p.version, name: p.name, bank: p.bank, testers: p.testers });
  return { started: now };
}

/** Test from the editor: a small known zip goes through the queue like an admin upload (it is never published:
    its version is already in the list). Also logs a Drive upload link to try a browser upload with. */
function testUploadFlow() {
  var blob = UrlFetchApp.fetch('https://github.com/' + GH_REPO + '/releases/download/gps-ch341-3.8.2023.02/CH341-Driver-3.8.zip').getBlob().setName('CH341-Driver-3.8.zip');
  var f = uploadFolder_().createFile(blob);
  f.setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);
  var job = 'test-' + Utilities.formatDate(new Date(), 'Asia/Kolkata', 'MMddHHmmss');
  var j = uploadJobs_(); j[job] = { t: Date.now(), drive_id: f.getId(), file_name: f.getName(), pkg: 'ch341' }; saveUploadJobs_(j);
  var r = UrlFetchApp.fetch('https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable', {
    method: 'post', contentType: 'application/json; charset=UTF-8', muteHttpExceptions: true,
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), Origin: ADMIN_ORIGIN,
               'X-Upload-Content-Type': 'application/octet-stream', 'X-Upload-Content-Length': '2048' },
    payload: JSON.stringify({ name: 'browser-upload-test.bin', parents: [uploadFolder_().getId()] }) });
  Logger.log('JOB ' + job + ' SIZE ' + f.getSize());
  Logger.log('PUTURL ' + (r.getHeaders()['Location'] || r.getHeaders()['location']));
}

/** Run once from the editor: allows Drive uploads and outside calls (Google asks for permission). */
function authorizeUploads() { uploadFolder_(); UrlFetchApp.fetch('https://raw.githubusercontent.com/' + GH_REPO + '/main/README.md', { muteHttpExceptions: true }); }

function adminApi_(b) {
  ACTOR = null;
  var r = adminDo_(b);
  if (r.ok) { if (b.action === 'adminAddAgent') b.logId = r.data.id; adminLog_(b); }
  return r;
}
function adminDo_(b) {
  try {
    switch (b.action) {
      case 'adminLogin': var li = adminLogin(b.user, b.pass, b.dev, b.new_pass);
        if (li.choose) return { ok: false, choose: true, message: 'Choose your own password first (8 characters or more).' };
        var lr = { ok: true, token: li.token, dev: li.dev };
        if (b.data) try { lr.data = adminData(li.token, true); } catch (e) {}      // the page opens without a second wait
        return lr;
      case 'adminFromState': return { ok: true, token: adminFromState_(b.state) };
      case 'adminData': return { ok: true, data: adminData(b.token, b.lite) };
      case 'adminSetDefaultPass': return { ok: true, data: adminSetDefaultPass(b.token, b.pass) };
      case 'adminLogout': return { ok: true, data: adminLogout(b.token, b.user_id, b.yes === true) };
      case 'adminAction': return { ok: true, data: adminAction(b.token, b.op, b.user_id) };
      case 'adminInstallNow': return { ok: true, data: adminInstallNow(b.token, b.ids, !!b.stop, b.items) };
      case 'adminAddAgent': return { ok: true, data: adminAddAgent(b.token, b.agent || {}) };
      case 'adminUploadStart': return { ok: true, data: adminUploadStart(b.token, b.file || {}, b.pin) };
      case 'adminUploadCheck': return { ok: true, data: adminUploadCheck(b.token, b.upload || {}, b.pin) };
      case 'adminSoftPin': return { ok: true, data: adminSoftPin(b.token, b.pin, b.new_pin) };
      case 'adminUploadStatus': return { ok: true, data: adminUploadStatus(b.token, b.job) };
      case 'adminUploadPublish': return { ok: true, data: adminUploadPublish(b.token, b.upload || {}, b.pin) };
      case 'adminPostMessage': return { ok: true, data: adminPostMessage(b.token, b.msg || {}) };
      case 'adminShowMessage': return { ok: true, data: adminShowMessage(b.token, b.row, !!b.show, b.id) };
      case 'adminEditAgent': return { ok: true, data: adminEditAgent(b.token, b.user_id, b.agent || {}) };
      case 'adminEditMessage': return { ok: true, data: adminEditMessage(b.token, b.row, b.msg || {}, b.id) };
      case 'adminResendMessage': return { ok: true, data: adminResendMessage(b.token, b.row, b.id) };
      case 'adminDeleteMessage': return { ok: true, data: adminDeleteMessage(b.token, b.row, b.id) };
      case 'adminSyncMain': return { ok: true, data: adminSyncMain(b.token, b.force) };
      case 'adminViews': return { ok: true, data: adminViews(b.token) };
      case 'adminReport': return { ok: true, data: adminReport(b.token) };
      case 'adminUploadPoster': return { ok: true, data: adminUploadPoster(b.token, b.data) };
      case 'adminChangePass': return { ok: true, token: adminChangePass(b.token, b.old_pass, b.new_pass) };
    }
    return { ok: false, message: 'Unknown action' };
  } catch (e) {
    return { ok: false, message: String((e && e.message) || e) };
  }
}
