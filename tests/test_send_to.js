// node tests/test_send_to.js : who gets a notification, with a small stand-in for the Google Sheet
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert'), crypto = require('crypto');
// like Google Sheets: ' keeps text as it is, = and + become a formula, 24/12 a date
const typed = v => typeof v !== 'string' ? v : v[0] === "'" ? v.slice(1) : /^[=+]/.test(v) ? '#ERROR!' : /^\d+\/\d+$/.test(v) ? new Date(0) : v;
class Sheet {
  getDataRange() { return this.getRange(1, 1, this.rows.length, this.w) }
  constructor(name, rows) { this.name = name; this.rows = rows; this.w = Math.max(0, ...rows.map(r => r.length)); }
  setFrozenRows() {} getName() { return this.name } getLastRow() { return this.rows.length } getLastColumn() { return this.w }
  appendRow(r) { this.rows.push(r.map(typed)); this.w = Math.max(this.w, r.length) } deleteRow(n) { this.rows.splice(n - 1, 1) } deleteRows(n, k) { this.rows.splice(n - 1, k) }
  getRange(r, c, h = 1, w = 1) {
    const at = () => Array.from({ length: h }, (_, i) => Array.from({ length: w }, (_, j) => (this.rows[r - 1 + i] || [])[c - 1 + j] ?? ''));
    const put = v => { for (let i = 0; i < h; i++) { const R = this.rows[r - 1 + i] ??= []; for (let j = 0; j < w; j++) { R[c - 1 + j] = typed(v[i][j]); this.w = Math.max(this.w, c + j) } } };
    const o = { setFormulas: () => o, getValues: at, getDisplayValues: () => at().map(x => x.map(String)), getValue: () => at()[0][0], getDisplayValue: () => String(at()[0][0]),
      setValue: v => (put([[v]]), o), clearContent: () => (put([['']]), o), setValues: v => (put(v), o), setNumberFormat: () => o, setFontWeight: () => o, setBackground: () => o, setFontColor: () => o };
    return o;
  }
}
function server(agents, main, realLogin) {
  const sheets = { Agents: new Sheet('Agents', agents), Messages: new Sheet('Messages', [['Date', 'Title', 'Message', 'Poster link', 'Show', 'Video link']]) };
  const cache = {}, props = { SECRET: 's' };
  const ctx = { console, Logger: { log() {} }, Session: { getScriptTimeZone: () => 'Asia/Kolkata' },
    SpreadsheetApp: { flush() {}, openById: () => ({ getSheetByName: () => main }), getActive: () => ({ getSheetByName: n => sheets[n] || null, getSheets: () => Object.values(sheets), insertSheet: n => sheets[n] = new Sheet(n, []) }) },
    CacheService: { getScriptCache: () => ({ get: k => cache[k] ?? null, put: (k, v) => { cache[k] = v }, remove: k => { delete cache[k] }, removeAll: ks => ks.forEach(k => delete cache[k]), getAll: ks => Object.fromEntries(ks.filter(k => k in cache).map(k => [k, cache[k]])) }) },
    PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] ?? null, setProperty: (k, v) => { props[k] = v } }) },
    ContentService: { MimeType: {}, createTextOutput: t => ({ setMimeType: () => t }) },
    LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
    Utilities: { getUuid: () => crypto.randomUUID(), DigestAlgorithm: {}, formatDate: () => '23-12-2026', base64EncodeWebSafe: b => Buffer.from(b).toString('base64url'),
      computeDigest: (_, s) => [...crypto.createHash('md5').update(s).digest()], computeHmacSha256Signature: (s, k) => [...crypto.createHmac('sha256', k).update(s).digest()] } };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../google-sheet/Code.gs'), 'utf8') + (realLogin ? '' : `\nneedAdmin_ = function () { ACTOR = { main: true, id: 'ADMIN', name: '' } };`), ctx);
  const api = b => JSON.parse(ctx.doPost({ postData: { contents: JSON.stringify({ machine_id: 'a'.repeat(64), ...b }) } }));
  return { api, sheets, props, cache, ctx, admin: (action, x) => { const r = api({ action, token: 't', ...x }); assert(r.ok, r.message); return r.data },
    sees: id => { const r = api({ action: 'messages', user_id: id }); assert(r.messages.every(m => !('to' in m))); return r.messages.map(m => m.title).sort().join() } };
}
const H = ['Name', 'CSP Code', 'Mobile', 'Bank', 'User ID', 'Password', 'Status', 'PC ID', 'PC Name', 'Last Seen', 'BC Cloud Version', 'District', 'Region'];
const A = (id, d, r) => [id, id, '9', 'SBI', id, 'secret1', 'ACTIVE', '', '', '', '', d, r];
const s = server([H, A('C1', 'Guntur', 'Vijayawada'), A('C2', ' guntur ', 'Tirupati'), A('C3', 'Krishna', 'Vijayawada'), A('C4', '', ''), A('RDTEST', '', '')]);
const post = (title, to) => s.admin('adminPostMessage', { msg: { title, text: 'x', to } });
post('all'); post('adm', { kind: 'admin', list: ['rdtest'] }); post('ids', { kind: 'csp', list: ['C2', 'c4'] });
post('dist', { kind: 'district', list: ['Guntur'] }); post('reg', { kind: 'region', list: ['Vijayawada', 'X'] });
const want = { C1: 'all,dist,reg', C2: 'all,dist,ids', C3: 'all,reg', C4: 'all,ids', RDTEST: 'adm,all', '': 'all', NOBODY: 'all', c2: 'all,dist,ids' };
for (const id in want) assert.equal(s.sees(id), want[id], id);
const l = s.api({ action: 'login', user_id: 'C3', password: 'secret1' });                    // login and the start-up check filter too
assert.equal(l.messages.map(m => m.title).sort().join(), 'all,reg');
assert.equal(s.api({ action: 'check', user_id: 'C3', token: l.token }).messages.length, 2);
for (const to of [{ kind: 'csp', list: [] }, { kind: 'district', list: [' '] }, { kind: 'typo', list: ['x'] }])
  assert(!s.api({ action: 'adminPostMessage', token: 't', msg: { title: 'bad', to } }).ok);      // never falls back to everyone
const row = t => s.sheets.Messages.rows.findIndex(r => r[1] === t) + 1;
s.admin('adminEditMessage', { row: row('ids'), msg: { title: 'ids2', text: 'y' } });              // older admin app: audience stays
assert.equal(s.sees('C1'), want.C1); assert.equal(s.sees('C4'), 'all,ids2');
s.admin('adminResendMessage', { row: row('dist') }); assert.equal(s.sees('C3'), want.C3);         // resend keeps the audience
s.admin('adminEditMessage', { row: row('adm'), msg: { title: 'adm', text: 'x', to: { kind: 'all' } } }); assert.equal(s.sees('C3'), 'adm,all,reg');
s.sheets.Messages.rows.push([new Date(), 'typed', 'x', '', 'YES', '', 'Gunturr']); s.admin('adminShowMessage', { row: row('typed'), show: true });
assert.equal(s.sees('C1').includes('typed'), false);
const d = s.admin('adminData'); assert(d.sendTo && d.adminIds === 'RDTEST' && d.agents[0].district === 'Guntur');
assert.equal(JSON.stringify(d.messages.find(m => m.title === 'reg').to), '{"kind":"region","list":["Vijayawada","X"]}');
const p = server([H.slice(0, 11), A('C1').slice(0, 11)]);                                         // today's sheet: no District / Region
p.admin('adminPostMessage', { msg: { title: 'd', text: 'x', to: { kind: 'district', list: ['Guntur'] } } }); assert.equal(p.sees('C1'), '');

// ---- notification report
const w = server([H, A('C1', 'Guntur', ''), A('C2', '', ''), A('C3', '', '')]), T = 1766500000;
const poll = (id, views) => { delete w.cache.views_saved; return w.api({ action: 'messages', user_id: id, app_version: '25.9.19', views }) };
w.admin('adminPostMessage', { msg: { title: 'one', text: 'x' } });
const mid = w.admin('adminData').messages[0].id; assert.equal(mid, poll('C1', '').messages[0].id);     // the page and the PCs use the same ID
poll('C1', `${mid}~x~2~${T},<b>~x~1~${T},aaaaaa~zz~1~1`); poll('C2', ''); poll('C3');
assert.deepEqual(w.admin('adminViews').views, { C1: `${mid}~x~2~${T}`, C2: '' });                      // rubbish dropped; C3 is too old to report
assert.equal(w.sheets.Agents.rows[1][9], '');                                                          // a poll never touches the Agents tab
for (const k in w.cache) delete w.cache[k];
poll('C1', `${mid}~s~0~${T + 9}`); assert.equal(w.admin('adminViews').views.C1, `${mid}~x~2~${T}`);     // a new PC shows it again: the answer stays
poll('C1', `${mid}~x~30~${T + 60}`); w.ctx.doGet({ parameter: { action: 'uploadQueue' } });
assert.equal(w.sheets['Notification views'].rows.find(r => r[0] === 'C1')[1], `${mid}~x~30~${T + 60}`);  // saved without the admin page
assert.equal(w.admin('adminData').agents[0].liveVer, '25.9.19');

// ---- why an installation failed, and which devices are plugged in
{ const f = server([H, A('C1', '', ''), A('C2', '', '')]), mach = 'a'.repeat(64);
  f.api({ action: 'messages', user_id: 'C1', app_version: '25.9.38', views: '', devices: 'mantra:1,gps:0,<b>:1' });
  f.api({ action: 'messages', user_id: 'C2', app_version: '25.9.30', views: '' });
  const L = f.admin('adminData').agents; assert.equal(L[0].devices, 'mantra:1,gps:0'); assert.equal(L[1].devices, '');
  const s1 = f.api({ action: 'login', user_id: 'C1', password: f.sheets.Agents.rows[1][H.indexOf('Password')], machine_id: mach });
  if (s1.ok) {
    const send = events => assert.equal(f.api({ action: 'report', user_id: 'C1', token: s1.token, machine_id: mach, pc_name: 'P', events }).ok, true);
    const ev = (t, item, ok, detail) => ({ t, type: 'install', item, ver: '1', ok, detail });
    send([ev(1766500000, 'GPS', false, 'x'.repeat(950)), ev(1766500000, 'Peri', false, 'Setup failed · code 1603')]); send([ev(1766500900, 'GPS', true, '')]);
    const F = f.admin('adminReport').failures; assert.equal(F.length, 2);
    assert.equal(F.find(x => x.item === 'GPS').detail.length, 900); assert.equal(F.find(x => x.item === 'GPS').fixed, true); assert.equal(F.find(x => x.item === 'Peri').fixed, false);
    console.log('failures: OK');
  } else console.log('LOGIN', s1), process.exit(1);
}

// ---- repeat
const z = server([H, A('C1', '', '')]), nowS = () => Math.floor(Date.now() / 1000), rep = () => z.api({ action: 'messages', user_id: 'C1' }).messages.map(m => m.repeat);
const say = (repeat, to) => ({ msg: { title: 'r', text: 'x', repeat, to } }), end = nowS() + 7200;
z.admin('adminPostMessage', say({ every: 15, until: end })); assert.equal(JSON.stringify(rep()), JSON.stringify([{ every: 15, until: end }]));
const rid = z.api({ action: 'messages', user_id: 'C1' }).messages[0].id;
z.admin('adminEditMessage', { row: 2, msg: { title: 'r', text: 'x' } }); assert.equal(rep()[0].every, 15);      // an older admin app keeps it
z.admin('adminEditMessage', { row: 2, ...say(null) }); assert.equal(rep()[0], undefined);                          // stop
assert.equal(z.api({ action: 'messages', user_id: 'C1' }).messages[0].id, rid);                                   // and it is not shown as new
for (const bad of [{ every: 0.4, until: end }, { every: 1441, until: end }, { every: 15, until: nowS() - 5 }, { every: 'x', until: end }, { every: 15 }]) assert(!z.api({ action: 'adminPostMessage', token: 't', ...say(bad) }).ok);
z.admin('adminEditMessage', { row: 2, ...say({ every: 5, until: nowS() + 90 * 86400 }) }); assert(rep()[0].until <= nowS() + 30 * 86400 + 1);
z.sheets.Messages.rows[1][7] = `5|${nowS() - 9}`; delete z.cache.messages; assert.equal(rep()[0], undefined);      // over
z.sheets.Messages.rows[1][0] = vm.runInContext('new Date(Date.now() - 864e5)', z.ctx); z.sheets.Messages.rows[1][7] = `5|${nowS() - 86400 + 3600}`;
z.admin('adminResendMessage', { row: 2 }); assert(Math.abs(rep()[0].until - nowS() - 3600) < 3);                  // resend: one hour again
z.admin('adminShowMessage', { row: 2, show: false }); assert.equal(rep().length, 0);
assert(z.admin('adminData').repeat && z.admin('adminData').messages[0].repeat.every === 5);

// ---- seconds on screen, 1 minute repeat, and text that Google Sheets would change
const y = server([H, A('C1', '', '')]), got = () => y.api({ action: 'messages', user_id: 'C1' }).messages;
y.admin('adminPostMessage', { msg: { title: 'old app', text: 'x' } }); assert(!('secs' in got()[0]));
y.admin('adminPostMessage', { msg: { title: '=1+1', text: '+91 9000000000', secs: 5, repeat: { every: 1, until: end } } });
assert.deepEqual([got()[0].secs, got()[0].repeat.every, got()[0].title, got()[0].text], [5, 1, '=1+1', '+91 9000000000']);
y.admin('adminEditMessage', { row: 3, msg: { title: '24/12', text: 'x' } }); assert.deepEqual([got()[0].secs, got()[0].title], [5, '24/12']);
y.admin('adminResendMessage', { row: 3 }); assert.deepEqual([got()[0].secs, got()[0].title, got().length], [5, '24/12', 2]);
y.admin('adminEditMessage', { row: 3, msg: { title: '24/12', text: 'x', secs: 0 } }); assert(!('secs' in got()[0]));
for (const secs of [2, 3601, 'x', -5]) assert(!y.api({ action: 'adminPostMessage', token: 't', msg: { title: 'b', text: 'x', secs } }).ok);
assert(y.admin('adminData').screenTime);

// ---- two admins at once: the row on an older page is wrong, the id is right
const tw = server([H, A('C1', '', '')]), titles = () => tw.sheets.Messages.rows.slice(1).map(r => r[1]).join();
for (const t of ['a', 'b', 'c', 'd']) tw.admin('adminPostMessage', { msg: { title: t, text: 'x' } });
const page = Object.fromEntries(tw.admin('adminData').messages.map(m => [m.title, { row: m.row, id: m.id }]));
tw.admin('adminDeleteMessage', page.a); assert.equal(titles(), 'b,c,d');
tw.admin('adminEditMessage', { ...page.c, msg: { title: 'c2', text: 'x' } }); assert.equal(titles(), 'b,c2,d');
tw.admin('adminShowMessage', { ...page.d, show: false }); assert.equal(tw.sheets.Messages.rows[3][4], 'NO');
tw.admin('adminResendMessage', page.b); assert.equal(titles(), 'c2,d,b');
for (const action of ['adminDeleteMessage', 'adminResendMessage', 'adminShowMessage', 'adminEditMessage'])          // gone or changed: nothing is touched
  for (const old of [page.a, page.c]) assert(!tw.api({ action, token: 't', ...old, msg: { title: 'z', text: 'z' } }).ok);
assert.equal(titles(), 'c2,d,b'); tw.admin('adminDeleteMessage', { row: 2 }); assert.equal(titles(), 'd,b');          // an older phone app: row only

// ---- bank wise: only that bank, whatever the name in the sheet looks like; a blank or unknown bank is never SBI
const B = (id, bank) => { const r = A(id, 'Guntur', 'R'); r[3] = bank; return r };
const k = server([H, B('S1', 'SBI'), B('S2', 'State  Bank of India'), B('B1', 'BOB'), B('B2', 'bank of baroda'), B('P1', 'PNB'), B('I1', 'INDIAN BANK'), B('N1', ''), B('U1', 'xyz')]);
const send = (title, list) => k.admin('adminPostMessage', { msg: { title, text: 'x', to: { kind: 'bank', list } } }), who = t => ['S1', 'S2', 'B1', 'B2', 'P1', 'I1', 'N1', 'U1', 'NOBODY', ''].filter(i => k.sees(i).split(',').includes(t)).join();
send('sbi', ['SBI']); send('bob', ['Bank of Baroda']); send('two', ['PNB', 'INDIAN BANK']); send('odd', ['XYZ']);
assert.deepEqual(['sbi', 'bob', 'two', 'odd'].map(who), ['S1,S2', 'B1,B2', 'P1,I1', 'U1']);
assert.equal(k.api({ action: 'login', user_id: 'B1', password: 'secret1' }).messages.map(m => m.title).join(), 'bob');      // also at login
assert.equal(k.api({ action: 'login', user_id: 'N1', password: 'secret1' }).messages.length, 0);
assert(!k.api({ action: 'adminPostMessage', token: 't', msg: { title: 'x', to: { kind: 'bank', list: [] } } }).ok);
const kd = k.admin('adminData'); assert(kd.sendBank); assert.equal(kd.agents.map(a => a.bank).join(), 'SBI,SBI,BOB,BOB,PNB,INDIAN BANK,,XYZ');
assert.equal(JSON.stringify(kd.messages.find(m => m.title === 'two').to), '{"kind":"bank","list":["PNB","INDIAN BANK"]}');
k.admin('adminEditAgent', { user_id: 'N1', agent: { name: 'N1', mobile: '9', bank: '' } }); assert.equal(k.admin('adminData').agents[6].bank, '');
k.admin('adminEditAgent', { user_id: 'N1', agent: { name: 'N1', mobile: '9', bank: 'PNB' } }); assert.equal(who('two'), 'P1,I1,N1');        // at once

// ---- live only: what a PC that was off for days must not pop up is marked old
const o = server([H, A('C1', '', ''), A('C2', '', '')]), oc = { t: Date.now() }; o.ctx.Date = class extends Date { constructor(...a) { a.length ? super(...a) : super(oc.t) } static now() { return oc.t } };
const olds = id => { delete o.cache.messages; return o.api({ action: 'messages', user_id: id || 'C1' }).messages.map(m => { assert(!('ts' in m)); return m.title + (m.old ? '-' : '+') + (m.repeat ? 'r' : '') }).join() };
const om = (title, more) => o.admin('adminPostMessage', { msg: { title, text: 'x', ...more } }), S = () => Math.floor(oc.t / 1000), oid = t => { const m = o.admin('adminData').messages.find(m => m.title === t); return { row: m.row, id: m.id } };
om('one'); om('short', { repeat: { every: 30, until: S() + 3600 } }); om('long', { repeat: { every: 30, until: S() + 5 * 86400 } }); om('test', { to: { kind: 'admin', list: ['C1'] } });
assert.equal(olds(), 'test+,long+r,short+r,one+'); oc.t += 2 * 3600e3; assert.equal(olds(), 'test+,long+r,short-,one+');
oc.t += 4 * 86400e3; assert.equal(olds(), 'test-,long+r,short-,one-');
o.admin('adminEditMessage', { ...oid('one'), msg: { title: 'one', text: 'x', to: { kind: 'all' } } }); assert.equal(olds(), 'test-,long+r,short-,one-');     // saved without a change
o.admin('adminEditMessage', { ...oid('one'), msg: { title: 'one', text: 'new text' } }); assert.equal(olds(), 'test-,long+r,short-,one+');
o.admin('adminEditMessage', { ...oid('test'), msg: { title: 'test', text: 'x', to: { kind: 'all' } } }); assert.equal(olds('C2'), 'test+,long+r,short-,one+');   // checked by the admin first, sent to all days later
o.admin('adminResendMessage', oid('short')); assert.equal(olds(), 'short+r,test+,long+r,one+');

// ---- MAIN DATA sync
const MH = ['BC_CODE', 'BC NAME', '', 'DISTRICT', 'BANK', '', 'Region', 'Category', 'New District'];
const M = (id, nd = 'Guntur', bank = 'STATE BANK OF INDIA', name = id, mob = '9000000001') => [id, name, mob, 'OLD', bank, 'acc', 'REG 1 - X', 'RURAL', nd];
const many = Array.from({ length: 40 }, (_, i) => 'M1A' + (100 + i));
const master = new Sheet('Main Data', [MH, ...many.map(i => M(i)), M('NEWSBI1', 'ANANTAPUR'), M('NEWBOB1', 'Dr. B.R. Ambedkar Konaseema', 'BANK OF BARODA')]);
const q = server([H.slice(0, 11), ...many.map(i => A(i).slice(0, 11)), A('RDTEST').slice(0, 11)], master);
const clock = { t: Date.now() }; q.ctx.Date = class extends Date { constructor(...a) { a.length ? super(...a) : super(clock.t) } static now() { return clock.t } };
const later = () => { clock.t += 11 * 60e3 }, rows = () => q.sheets.Agents.rows, of = id => rows().find(r => r[4] === id), run = force => q.admin('adminSyncMain', { force });
assert.equal(run(), null);                                                                       // not set up: nothing happens
q.props.MAIN_SHEET = 'x'; q.props.MAIN_ADD = 'SBI';
const before = JSON.stringify(rows()); let r = run();
assert.equal(JSON.stringify(rows()), before);                                                     // trial run writes nothing
assert.deepEqual([r.linked, r.added, r.onlyMain, r.notInMain], [40, 1, 2, 1]);
q.props.MAIN_SYNC = 'on'; rows().find(r => r[4] === many[0])[2] = '9111111111';
r = run(); assert(!r.error, r.error); assert.equal(r.linked, 40);
assert.equal(of(many[0])[2], '9111111111');                                                       // first link keeps BC Cloud's own mobile
assert(of('NEWSBI1') && of('NEWSBI1')[13 - 2] === 'Anantapur' && !of('NEWBOB1')); assert(of('NEWSBI1')[5].startsWith('*NEW*'));
assert.equal(of('RDTEST')[6], 'ACTIVE'); assert.equal(q.sees('RDTEST'), '');
r = run(); assert.deepEqual([r.linked, r.added, r.updated, r.missing], [0, 0, 0, 0]);             // second pass: nothing to do
master.rows[1] = M(many[0], 'Palnadu', 'SBI', 'New Name', '9222222222'); r = run(); assert.equal(r.updated, 1);
assert.deepEqual([of(many[0])[0], of(many[0])[2], of(many[0])[11]], ['New Name', '9222222222', 'Palnadu']);
q.admin('adminPostMessage', { msg: { title: 'pal', text: 'x', to: { kind: 'district', list: ['palnadu'] } } });
assert.equal(q.sees(many[0]), 'pal'); assert.equal(q.sees(many[1]), '');
const cut = master.rows.splice(2, 1)[0]; run(); assert.equal(of(many[1])[6], 'ACTIVE');            // gone once: only noted
later(); r = run(); assert.equal(r.blocked, 1); assert.equal(of(many[1])[6], 'BLOCKED');
q.admin('adminAction', { op: 'unblock', user_id: many[1] }); later(); run(); assert.equal(of(many[1])[6], 'ACTIVE');   // the admin's unblock wins
q.admin('adminAction', { op: 'block', user_id: many[1] }); master.rows.push(cut); r = run(); assert.equal(r.back, 1); assert.equal(of(many[1])[6], 'ACTIVE');
q.admin('adminAction', { op: 'block', user_id: many[2] }); later(); run(); assert.equal(of(many[2])[6], 'BLOCKED');   // the admin's own block stays
const all = master.rows; master.rows = all.slice(0, 20); r = run(); assert(/only 19 members/.test(r.error)); later(); run();
master.rows = [['x'], ['y']]; assert(run().error); master.rows = [MH]; assert(run().error);
master.rows = [MH, ...all.slice(1, 28), ...Array.from({ length: 15 }, (_, i) => M('ZZZ' + 100 + i, 'Guntur', 'BOB'))]; r = run(); later(); r = run();   // right size, wrong people
assert(r.held > 10 && !r.blocked); assert.equal(rows().filter(x => x[6] === 'BLOCKED').length, 1);
r = run(true); assert(r.blocked > 10);                                                            // the admin confirmed it
master.rows = all; r = run(); assert(r.back > 10); assert.equal(rows().filter(x => x[6] === 'BLOCKED').length, 1); master.rows.push(M('NEWSBI2'), M('NEWBOB2', '', 'BANK OF BARODA')); r = run(); assert.equal(r.added, 1); assert(of('NEWSBI2'));
q.admin('adminAction', { op: 'delete', user_id: 'NEWSBI2' }); r = run(); assert.equal(r.added, 0); assert(!of('NEWSBI2'));   // deleted by the admin: stays deleted
// Indian Bank is left out of BC Cloud: never added, changed or blocked, and it does not look like people leaving
later(); run(); const nAll = rows().length, blockedNow = () => rows().filter(x => x[6] === 'BLOCKED').length, bl = blockedNow();
for (let i = 0; i < 15; i++) master.rows.push(M('IND' + 100 + i, 'Guntur', i % 2 ? 'INDIAN BANK' : 'Indian Bank')); master.rows.push(M('BOI1', 'Guntur', 'BANK OF INDIA'));
q.props.MAIN_ADD = 'all'; r = run(); assert.equal(rows().filter(x => /^IND/.test(x[4])).length, 0); assert(of('BOI1') && of('BOI1')[3] === 'BOI');
master.rows.find(x => x[0] === many[5])[4] = 'INDIAN BANK'; r = run(); later(); r = run(); later(); r = run();
assert(!r.error && !r.held, r.error); assert.equal(of(many[5])[6], 'ACTIVE'); assert.equal(blockedNow(), bl);
// taking them off the Agents tab: exactly that bank, copied to its own tab first
const g0 = [H.slice(0, 11), B('S1', 'SBI'), B('X1', 'INDIAN BANK'), B('O1', 'BOI'), B('O2', 'Bank of India'), B('X2', 'Indian  Bank'), B('N1', ''), B('X3', 'INDIAN BK'), B('Z1', 'STATE BANK OF INDIA')].map(x => x.slice(0, 11));
const dr = server(g0.map(x => x.slice())), left = () => dr.sheets.Agents.rows.slice(1).map(x => x[4]).join();
let c = dr.ctx.droppedBanksCheck(); assert.deepEqual([c.found, c.removed, dr.sheets.Agents.rows.length], [3, 0, 9]);
c = dr.ctx.droppedBanksRemove(); assert.deepEqual([c.removed, c.left, left()], [3, 5, 'S1,O1,O2,N1,Z1']);
assert.equal(JSON.stringify(dr.sheets[c.tab].rows.map(x => x.slice(0, 11))), JSON.stringify([0, 2, 5, 7].map(i => g0[i])));
assert.equal(dr.ctx.droppedBanksRemove().removed, 0); assert(!dr.api({ action: 'login', user_id: 'X1', password: 'secret1' }).ok); assert(dr.api({ action: 'login', user_id: 'O2', password: 'secret1' }).ok);
q.api({}); JSON.parse(q.ctx.doGet({ parameter: { action: 'uploadQueue' } }));
console.log('send-to and MAIN DATA tests: OK');

// SBI Kiosk without the bank software: RD's own User ID only, whatever the test notifications were sent to
{
  const o = server([H, A('1A6813', '', ''), A('C1', '', ''), A('C2', '', '')]), who = id => {
    const r = o.api({ action: 'login', user_id: id, password: 'secret1' }); assert(r.ok, r.message);
    const c = o.api({ action: 'check', user_id: id, token: r.token }); assert(c.ok && c.admin === r.admin, c.message); return r.admin };
  o.props.ADMIN_IDS = 'C1';
  assert.deepStrictEqual(['1a6813', 'C1', 'C2'].map(who), [true, false, false]);
  o.props.OWNER_IDS = 'c2, 1A6813';
  assert.deepStrictEqual(['1A6813', 'C1', 'C2'].map(who), [true, false, true]);
}

// Bank = Admin (an employee): full access in BC Cloud, only from the admin page, and MAIN DATA never touches it
{
  const master = new Sheet('Main Data', [MH, M('CSP1'), M('EMP2'), M('XBAD', 'Guntur', 'Admin'), ...Array.from({ length: 20 }, (_, i) => M('F' + 1000 + i))]);
  const o = server([H, A('CSP1', '', ''), A('EMP2', '', '')], master), row = id => o.sheets.Agents.rows.find(r => r[4] === id);
  Object.assign(o.props, { MAIN_SHEET: 'm', MAIN_SYNC: 'on', MAIN_ADD: 'all', DEFAULT_PASS: 'first123' });
  const run = () => o.admin('adminSyncMain', { force: true });
  const login = (id, pw = 'secret1') => { const r = o.api({ action: 'login', user_id: id, password: pw }); assert(r.ok, r.message);
    const c = o.api({ action: 'check', user_id: id, token: r.token }); assert.deepStrictEqual([c.admin, c.bank], [r.admin, r.bank]); return [r.admin, r.bank].join() };
  const p1 = o.admin('adminAddAgent', { agent: { name: 'Emp', csp: 'emp1', mobile: '9000000009', bank: 'ADMIN' } }).password;
  const p2 = o.admin('adminEditAgent', { user_id: 'EMP2', agent: { name: 'Emp two', mobile: '9', bank: 'ADMIN' } }).password;
  assert.equal(login('EMP1', p1), 'true,SBI'); assert.equal(login('EMP2', p2), 'true,SBI'); assert.equal(login('CSP1'), 'false,SBI');
  for (let i = 0; i < 3; i++) { const r = run(); assert(!r.error, r.error); assert.equal(r.blocked + r.missing + r.notInMain, 0, JSON.stringify(r)) }
  master.rows.find(r => r[0] === 'EMP2')[1] = 'Changed'; run(); master.rows = master.rows.filter(r => r[0] !== 'EMP2'); run(); run();
  const after = [row('EMP1'), row('EMP2')].map(r => r.slice()); assert.equal(after.map(r => r[3] + r[6]).join(), 'ADMINACTIVE,ADMINACTIVE'); assert.equal(after[1][0], 'Emp two');
  assert.equal(login('EMP2', p2), 'true,SBI');
  assert.equal(login('XBAD', 'first123'), 'false,SBI');                       // "Admin" in MAIN DATA gives nothing
  const d = o.admin('adminData'); assert(d.adminBank); assert.equal(d.agents.filter(a => a.bank === 'ADMIN').map(a => a.id).join(), 'EMP2,EMP1');
  o.props.OWNER_IDS = 'CSP1'; assert.equal(o.admin('adminData').agents.filter(a => a.admin).map(a => a.id).sort().join(), 'CSP1,EMP1,EMP2'); delete o.props.OWNER_IDS;     // not CSPs: in no count
  o.admin('adminPostMessage', { msg: { title: 'sbi', text: 'x', to: { kind: 'bank', list: ['SBI'] } } }); o.admin('adminPostMessage', { msg: { title: 'emp', text: 'x', to: { kind: 'bank', list: ['ADMIN'] } } });
  assert.equal(o.sees('CSP1'), 'sbi'); assert.equal(o.sees('EMP1'), 'emp');
  o.admin('adminEditAgent', { user_id: 'EMP2', agent: { name: 'Emp two', mobile: '9', bank: 'BOB' } }); assert.equal(login('EMP2', p2), 'false,BOB');   // taken back
}

// ---- the admin page with an employee's own ID: everything except software and Admin users; checked by the server
{
  const o = server([H, A('C1', '', ''), A('E1', '', ''), A('E2', '', ''), A('1A6813', '', '')], undefined, true), row = id => o.sheets.Agents.rows.find(r => r[4] === id);
  Object.assign(o.props, { ADMIN_USER: 'ADMIN', ADMIN_PASS: 'mainpass1', DEFAULT_PASS: 'first123', SOFT_PIN: 'x' });
  const go = (action, x) => o.api({ action, ...x }), no = (r, re) => { assert.equal(r.ok, false); assert(re.test(r.message), r.message) };
  const wait = () => Object.keys(o.cache).forEach(k => { if (/^fail/.test(k)) delete o.cache[k] });
  const main = go('adminLogin', { user: 'admin', pass: 'mainpass1' }), M_ = main.token; assert(main.ok && main.dev);
  assert.deepEqual(go('adminData', { token: M_ }).data.me, { main: true, id: 'ADMIN', name: '' });
  // a CSP cannot get in, whatever is right about the password
  no(go('adminLogin', { user: 'C1', pass: 'secret1' }), /Wrong admin/); no(go('adminLogin', { user: '1A6813', pass: 'secret1' }), /Wrong admin/); no(go('adminLogin', { user: '', pass: '' }), /Wrong admin/); wait();
  // made by the main admin: a password of its own, never the default one every CSP knows
  const add = go('adminAddAgent', { token: M_, agent: { name: 'Emp', csp: 'emp9', mobile: '9000000009', bank: 'Admin' } }).data; assert(/^\w{8}$/.test(add.password) && add.wa.includes(add.password));
  const ed = go('adminEditAgent', { token: M_, user_id: 'E1', agent: { name: 'Emp one', mobile: '9000000001', bank: 'ADMIN' } }).data; assert(/^\w{8}$/.test(ed.password) && ed.wa);
  assert(!go('adminEditAgent', { token: M_, user_id: 'E1', agent: { name: 'Emp one', mobile: '9000000001', bank: 'ADMIN' } }).data.password);      // only when it becomes one
  go('adminEditAgent', { token: M_, user_id: 'E2', agent: { name: 'Emp two', mobile: '9', bank: 'ADMIN' } });
  go('adminSetDefaultPass', { token: M_, pass: 'other123' }); assert(row('E1')[5].startsWith('*NEW*')); assert.equal(row('C1')[5], '*DEFAULT*');
  row('E2')[5] = '*DEFAULT*'; no(go('adminLogin', { user: 'E2', pass: 'other123' }), /Wrong/); no(go('login', { user_id: 'E2', password: 'other123' }), /No password|Wrong/); wait();
  // first login: an own password first
  const first = go('adminLogin', { user: 'e1', pass: ed.password }); assert(first.choose && !first.token && !first.ok);
  for (const [np, re] of [['short1', /8 char/], ['other123', /default/], [ed.password, /given/], ['=A1&B2&C3', /start/], ['*NEW*abcdef', /start/]]) no(go('adminLogin', { user: 'E1', pass: ed.password, new_pass: np }), re);
  no(go('adminLogin', { user: 'E1', pass: 'wrong', new_pass: 'ownpass11' }), /Wrong/); assert(row('E1')[5].startsWith('*NEW*'));
  const li = go('adminLogin', { user: 'E1', pass: ed.password, new_pass: 'ownpass11' }), E = li.token; assert(li.ok && /^E\.E1\./.test(E)); assert.equal(row('E1')[5], 'ownpass11');
  assert(go('adminLogin', { user: 'E1', pass: 'ownpass11', dev: li.dev }).ok); assert(go('login', { user_id: 'E1', password: 'ownpass11' }).admin);
  // allowed
  const d = go('adminData', { token: E }).data; assert.deepEqual(d.me, { main: false, id: 'E1', name: 'Emp one' }); assert.equal(d.softwareUpload, false);
  assert.equal(d.agents.filter(a => a.locked_admin).map(a => a.id).join(), 'E1,E2,1A6813,EMP9'); assert.equal(d.agents.filter(a => a.locked_admin && a.wa).length, 0);
  assert(!JSON.stringify(d).includes(add.password) && !JSON.stringify(d).includes('ownpass11'));
  const np = go('adminAction', { token: E, op: 'newpass', user_id: 'C1' }); assert(np.ok && np.data.password);
  for (const op of ['block', 'unblock', 'resetpc', 'unlock']) assert(go('adminAction', { token: E, op, user_id: 'C1' }).ok);
  assert(go('adminAddAgent', { token: E, agent: { name: 'New', csp: 'C7', mobile: '9', bank: 'BOB' } }).ok); assert(go('adminEditAgent', { token: E, user_id: 'C7', agent: { name: 'New 7', mobile: '9', bank: 'PNB' } }).ok);
  assert(go('adminPostMessage', { token: E, msg: { title: 'hello', text: 'x' } }).ok); assert.equal(go('adminReport', { token: E }).data.log, null); assert(go('adminViews', { token: E }).ok);
  assert(go('adminAction', { token: E, op: 'delete', user_id: 'C7' }).ok);
  // refused: software, Admin users, RD's own ID, making an Admin
  const before = JSON.stringify(o.sheets.Agents.rows), soft = /Software page/, prot = /Only the main admin/;
  for (const [a, x] of [['adminUploadStart', { file: { name: 'a.exe', size: 5000 } }], ['adminUploadCheck', { upload: { fileId: 'x'.repeat(25), pkg: 'l1rd' } }], ['adminUploadPublish', { upload: { job: 'abcdefg', version: '1' } }], ['adminUploadStatus', { job: 'abcdefg' }], ['adminSoftPin', { pin: '1234' }], ['adminSoftPin', { new_pin: '1234' }]]) no(go(a, { token: E, ...x }), soft);
  for (const id of ['E1', 'E2', 'EMP9', '1a6813', ' 1A6813 ']) { for (const op of ['block', 'unblock', 'delete', 'resetpc', 'newpass', 'unlock']) no(go('adminAction', { token: E, op, user_id: id }), prot);
    no(go('adminEditAgent', { token: E, user_id: id, agent: { name: 'x', mobile: '1', bank: 'SBI' } }), prot) }
  for (const bank of ['ADMIN', 'admin', ' Admin ']) { no(go('adminEditAgent', { token: E, user_id: 'C1', agent: { name: 'x', mobile: '1', bank } }), prot); no(go('adminAddAgent', { token: E, agent: { name: 'x', csp: 'X1', bank } }), prot) }
  for (const bank of ['="ADMIN"', '+"ADMIN"', '{"ADMIN"}']) { no(go('adminEditAgent', { token: E, user_id: 'C1', agent: { name: 'x', bank } }), /Choose the bank/); no(go('adminAddAgent', { token: E, agent: { name: 'x', csp: 'X1', bank } }), /Choose the bank/) }
  no(go('adminAddAgent', { token: E, agent: { name: 'x', csp: '=A1', bank: 'SBI' } }), /CSP code/); no(go('adminAddAgent', { token: E, agent: { name: 'x', csp: 'admin', bank: 'SBI' } }), /already/);
  assert.equal(JSON.stringify(o.sheets.Agents.rows), before);
  go('adminEditAgent', { token: E, user_id: 'C1', agent: { name: '={"n","","","ADMIN"}', mobile: '9', bank: 'SBI' } }); assert.equal(row('C1')[0], '={"n","","","ADMIN"}');      // kept as text
  no(go('adminChangePass', { token: E, old_pass: 'mainpass1', new_pass: 'takeover1' }), /Current password/); assert.equal(o.props.ADMIN_PASS, 'mainpass1');
  // forged or foreign tokens
  for (const t of ['', 'E.E1.' + '0'.repeat(64), E.replace('E.E1.', 'E.E2.'), E.replace('E.E1.', 'E.C1.'), E.replace('E.E1.', 'E.ADMIN.'), go('login', { user_id: 'E1', password: 'ownpass11' }).token]) no(go('adminData', { token: t }), /log in again/);
  // an employee's browser key gives no extra tries for the main password
  wait(); for (let i = 0; i < 5; i++) no(go('adminLogin', { user: 'ADMIN', pass: 'guess' + i, dev: li.dev }), /Wrong/);
  no(go('adminLogin', { user: 'ADMIN', pass: 'guess', dev: li.dev }), /Too many/); assert(go('adminLogin', { user: 'ADMIN', pass: 'mainpass1', dev: main.dev }).ok); wait();
  // own password; then the old token is dead. Block, bank change, new password and delete end it at once
  let t = go('adminChangePass', { token: E, old_pass: 'ownpass11', new_pass: 'ownpass22' }).token; assert(t); no(go('adminData', { token: E }), /log in again/); assert(go('adminData', { token: t }).ok);
  const act = (op, id = 'E1') => assert(go('adminAction', { token: M_, op, user_id: id }).ok), dead = () => { no(go('adminData', { token: t }), /log in again/); no(go('adminPostMessage', { token: t, msg: { title: 'late' } }), /log in again/) };
  act('block'); dead(); no(go('adminLogin', { user: 'E1', pass: 'ownpass22' }), /blocked/); act('unblock'); assert(go('adminData', { token: t }).ok);
  go('adminEditAgent', { token: M_, user_id: 'E1', agent: { name: 'E', mobile: '9', bank: 'SBI' } }); dead(); no(go('adminLogin', { user: 'E1', pass: 'ownpass22' }), /Wrong/); wait();
  const again = go('adminEditAgent', { token: M_, user_id: 'E1', agent: { name: 'E', mobile: '9', bank: 'ADMIN' } }).data.password; dead();
  t = go('adminLogin', { user: 'E1', pass: again, new_pass: 'ownpass33' }).token; assert(go('adminData', { token: t }).ok); act('newpass'); dead();
  act('delete'); dead(); assert(go('adminData', { token: M_ }).ok);
  // who did what: for the main admin, without passwords
  const log = go('adminReport', { token: M_ }).data.log, has = (id, a, x) => log.some(l => l.id === id && l.action === a && l.target === x);
  assert(has('E1', 'newpass', 'C1') && has('E1', 'add agent', 'C7') && has('ADMIN', 'add agent', 'EMP9') && has('ADMIN', 'block', 'E1') && has('E1', 'own password', '')); assert(log.some(l => l.id === 'E1' && l.action === 'send notification' && l.detail === 'hello'));
  assert(log.every(l => l.ts > 0));
  assert(!/ownpass|mainpass|other123/.test(JSON.stringify(log)) && !JSON.stringify(log).includes(add.password));
  // what a PC sends never becomes a formula
  const mid = go('login', { user_id: 'C1', password: go('adminAction', { token: M_, op: 'newpass', user_id: 'C1' }).data.password, pc_name: '=IMPORTXML("x")', app_version: '=1+1' }); assert(mid.ok, mid.message);
  assert.equal(row('C1')[8], '=IMPORTXML("x")'); assert.equal(row('C1')[10], '=1+1');
  // stars and feedback reach the admin page with the reason, whole and never as a formula
  const long = '=' + 'క'.repeat(450), ev = (type, t, rating, detail) => ({ type, t, item: 'BC Cloud', ver: '25.9.28', ok: true, rating, detail });
  assert.equal(go('report', { user_id: 'C1', token: mid.token, events: [ev('rating', 1000, 2, 'BC Cloud is slow: x'), ev('feedback', 2000, 0, long), ev('open', 3000, 0, 'z'.repeat(900))] }).saved, 3);
  const rep = go('adminReport', { token: M_ }).data;
  assert.equal(JSON.stringify(rep.feedback.map(f => [f.id, f.stars, f.text])), JSON.stringify([['C1', 0, long], ['C1', 2, 'BC Cloud is slow: x']]));
  assert.equal(rep.agents[0].lastRating, 2); assert.equal(rep.recent[0].detail.length, 200);
}
// ---- the web page's short answer: the same agents and the same WhatsApp text as the phone app's long one; one read of the owner list
{
  const f = server([H, ...Array.from({ length: 50 }, (_, i) => { const r = A('F' + i); r[0] = i ? 'Ravi * Kumar ' + i : 'No Mobile'; r[2] = i ? '9000000' + (100 + i) : '9'; return r }), (r => (r[3] = 'ADMIN', r[2] = '9000000001', r))(A('EMP1')), (r => (r[3] = 'ADMIN', r[2] = '9000000002', r[5] = '*DEFAULT*', r))(A('EMP2'))]);
  let owner = 0; const ps = f.ctx.PropertiesService.getScriptProperties; f.ctx.PropertiesService.getScriptProperties = () => { const p = ps(); return { ...p, getProperty: k => { if (k === 'OWNER_IDS') owner++; return p.getProperty(k) } } };
  const long = f.admin('adminData'); assert.equal(owner, 1); const lite = f.admin('adminData', { lite: 1 });
  assert(!('waText' in long) && long.agents.every(a => 'wa' in a && !('wp' in a)) && lite.agents.every(a => !('wa' in a)));
  const fill = a => !a.wp ? '' : 'https://wa.me/91' + a.mobile.slice(-10) + '?text=' + encodeURIComponent(lite.waText[a.bank === 'ADMIN' ? 'staff' : 'csp'].replace(/\{(name|id|pw)\}/g, (_, k) => ({ name: a.name.replace(/[*\s]+/g, ' ').trim(), id: a.id, pw: a.wp })[k]));
  assert.deepEqual(lite.agents.map(fill), long.agents.map(a => a.wa)); assert.equal(long.agents.filter(a => !a.wa).map(a => a.id).join(), 'F0,EMP2');
  const strip = d => JSON.stringify(d.agents.map(({ wa, wp, ...a }) => a)); assert.equal(strip(lite), strip(long));
  // an employee gets no password of an Admin user, short or long
  f.ctx.needAdmin_ = () => { f.ctx.ACTOR = { main: false, id: 'EMP1', name: 'E' } };
  for (const x of [{}, { lite: 1 }]) for (const a of f.admin('adminData', x).agents) assert.equal(!!(a.wa || a.wp), !['F0', 'EMP1', 'EMP2'].includes(a.id));
}
{ // login gives the page its data at once, only when asked and only after the right password
  const g = server([H, A('C1')], null, true); g.props.ADMIN_USER = 'ADMIN'; g.props.ADMIN_PASS = 'mainpass1';
  const go = x => g.api({ action: 'adminLogin', user: 'admin', ...x });
  assert.equal(go({ pass: 'mainpass1', data: 1 }).data.agents[0].wp !== undefined, true); assert(!('data' in go({ pass: 'mainpass1' }))); assert(!('data' in go({ pass: 'bad', data: 1 })));
}
console.log('admin tests: OK');

// ---- log out only with the admin's permission
{ const f = server([H, A('C1', '', ''), A('C2', '', '')]), mach = 'a'.repeat(64), pw = f.sheets.Agents.rows[1][H.indexOf('Password')];
  const login = () => f.api({ action: 'login', user_id: 'C1', password: pw, machine_id: mach }), s = login(); assert(s.ok, s.message);
  const ask = (op, token = s.token) => f.api({ action: 'logout', op, user_id: 'C1', token, machine_id: mach, pc_name: 'P' });
  const waits = () => f.admin('adminData').agents.filter(a => a.out).map(a => a.id).join();
  const reqs = () => JSON.parse(f.props.LOGOUT_REQ || '{}');
  assert.equal(ask('state').state, ''); assert.equal(waits(), '');
  assert.equal(ask('done').state, ''); assert(!f.sheets.Activity);                              // not allowed yet: nothing is written
  assert.equal(ask('ask').state, 'w'); const at = reqs().C1[1]; assert.equal(ask('ask').state, 'w'); assert.equal(reqs().C1[1], at); assert.equal(waits(), 'C1');
  const bad = ask('ask', 'x'); assert(!bad.ok && bad.relogin);                                  // only with the login of that PC
  assert(!f.api({ action: 'adminLogout', token: 't', user_id: 'C2', yes: true }).ok);            // nobody asked
  f.admin('adminLogout', { user_id: 'C1', yes: false }); assert.equal(ask('state').state, 'n'); assert.equal(waits(), '');
  assert.equal(ask('ask').state, 'w'); f.admin('adminLogout', { user_id: 'C1', yes: true }); assert.equal(ask('ask').state, 'y');
  ask('done'); assert.equal(ask('state').state, ''); assert.equal(f.sheets.Activity.rows.at(-1)[4], 'logout');
  ask('ask'); f.admin('adminLogout', { user_id: 'C1', yes: true }); login(); assert.equal(ask('state').state, '');      // a new login ends the permission
  f.props.LOGOUT_REQ = JSON.stringify({ C1: ['y', Date.now() - 2 * 3600000] }); assert.equal(ask('state').state, '');   // it counts for an hour
  console.log('logout: OK');
}
