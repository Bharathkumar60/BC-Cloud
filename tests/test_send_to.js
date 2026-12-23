// node tests/test_send_to.js : who gets a notification, with a small stand-in for the Google Sheet
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert'), crypto = require('crypto');
class Sheet {
  constructor(name, rows) { this.name = name; this.rows = rows; this.w = Math.max(...rows.map(r => r.length)); }
  getName() { return this.name } getLastRow() { return this.rows.length } getLastColumn() { return this.w }
  appendRow(r) { this.rows.push(r) } deleteRow(n) { this.rows.splice(n - 1, 1) }
  getRange(r, c, h = 1, w = 1) {
    const at = () => Array.from({ length: h }, (_, i) => Array.from({ length: w }, (_, j) => (this.rows[r - 1 + i] || [])[c - 1 + j] ?? ''));
    const put = v => { for (let i = 0; i < h; i++) for (let j = 0; j < w; j++) this.rows[r - 1 + i][c - 1 + j] = v[i][j] };
    const o = { getValues: at, getDisplayValues: () => at().map(x => x.map(String)), getValue: () => at()[0][0], getDisplayValue: () => String(at()[0][0]),
      setValue: v => (put([[v]]), o), setValues: v => (put(v), o), setNumberFormat: () => o, setFontWeight: () => o, setBackground: () => o, setFontColor: () => o };
    return o;
  }
}
function server(agents) {
  const sheets = { Agents: new Sheet('Agents', agents), Messages: new Sheet('Messages', [['Date', 'Title', 'Message', 'Poster link', 'Show', 'Video link']]) };
  const cache = {}, props = { SECRET: 's' };
  const ctx = { console, Logger: { log() {} }, Session: { getScriptTimeZone: () => 'Asia/Kolkata' },
    SpreadsheetApp: { getActive: () => ({ getSheetByName: n => sheets[n] || null, getSheets: () => Object.values(sheets) }) },
    CacheService: { getScriptCache: () => ({ get: k => cache[k] ?? null, put: (k, v) => { cache[k] = v }, remove: k => { delete cache[k] }, getAll: () => ({}) }) },
    PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] ?? null, setProperty: (k, v) => { props[k] = v } }) },
    ContentService: { MimeType: {}, createTextOutput: t => ({ setMimeType: () => t }) },
    LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
    Utilities: { DigestAlgorithm: {}, formatDate: () => '23-12-2026', base64EncodeWebSafe: b => Buffer.from(b).toString('base64url'),
      computeDigest: (_, s) => [...crypto.createHash('md5').update(s).digest()], computeHmacSha256Signature: (s, k) => [...crypto.createHmac('sha256', k).update(s).digest()] } };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../google-sheet/Code.gs'), 'utf8') + '\nneedAdmin_ = function () {};', ctx);
  const api = b => JSON.parse(ctx.doPost({ postData: { contents: JSON.stringify({ machine_id: 'a'.repeat(64), ...b }) } }));
  return { api, sheets, props, admin: (action, x) => { const r = api({ action, token: 't', ...x }); assert(r.ok, r.message); return r.data },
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
console.log('send-to tests: OK');
