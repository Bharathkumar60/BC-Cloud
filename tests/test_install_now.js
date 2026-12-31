// node tests/test_install_now.js : "Install now" of the admin page, with the stand-in Google Sheet of test_send_to.js
const fs = require('fs'), path = require('path'), assert = require('assert');
const src = fs.readFileSync(path.join(__dirname, 'test_send_to.js'), 'utf8');
const { server, H, A } = new Function('require', '__dirname', src.slice(0, src.indexOf('const s = server(')) + '\nreturn { server, H, A };')(require, __dirname);

const s = server([H, A('C1'), A('C2'), A('C3'), A('C4'), A('C5')]), NEED = 'periservices~o~1.1.80~1.1.84,ch341~m~~3.8';
const tok = {}, clear = () => delete s.cache.installs;
for (const id of ['C1', 'C2', 'C3', 'C4']) { const r = s.api({ action: 'login', user_id: id, password: 'secret1' }); assert(r.ok, r.message); tok[id] = r.token }
const poll = (id, needs, x) => s.api({ action: 'messages', user_id: id, app_version: '25.9.42', views: '', devices: '', ...(needs === undefined ? {} : { needs }), ...x });
const say = (id, req, state, detail = '') => s.api({ action: 'report', user_id: id, token: tok[id], events: [{ type: 'remote', t: 1, item: req, ver: state, ok: true, detail }] });
const row = id => s.admin('adminData', { lite: 1 }).agents.find(a => a.id === id);
const ask = (ids, x) => s.admin('adminInstallNow', { ids, ...x }).count;

// only a PC that said it needs something; an old BC Cloud, a healthy PC and one that never logged in are never asked
poll('C1', NEED); poll('C2', ''); poll('C3'); poll('C5', NEED);
assert.equal(row('C1').needs, NEED); assert.equal(row('C2').needs, ''); assert.equal(row('C3').needs, undefined);
assert.equal(ask(['C1', 'C2', 'C3', 'C5', 'NOBODY']), 1);
assert.equal(row('C1').install.state, 'asked'); assert.equal(row('C1').install.by, 'ADMIN');
assert.equal(ask(['C1']), 0);                                                              // already asked
const req = poll('C1', NEED).install; assert(/^\d{13}$/.test(req));
assert(!('install' in poll('C2', ''))); assert(!('install' in poll('C1')));               // an old BC Cloud gets nothing it does not know
// the PC tells how far it is; nothing of it is counted as an activity
say('C1', req, 'waiting', 'SBI Kiosk is open'); assert.equal(row('C1').install.note, 'SBI Kiosk is open'); assert.equal(poll('C1', NEED).install, req);
say('C1', '123', 'done'); say('C1', req, 'hacked'); assert.equal(row('C1').install.state, 'waiting');
say('C1', req, 'installing'); assert.equal(ask(['C1'], { stop: 1 }), 0);
say('C1', req, 'done', '=1+1'); assert.equal(row('C1').install.state, 'done'); assert.equal(row('C1').install.note, '=1+1');
assert(!('install' in poll('C1', ''))); say('C1', req, 'waiting'); assert.equal(row('C1').install.state, 'done');
assert(!s.sheets.Activity || s.sheets.Activity.rows.length === 1);
// not without the PC's own login
poll('C4', NEED); ask(['C4']); const r4 = poll('C4', NEED).install;
assert(!s.api({ action: 'report', user_id: 'C4', token: 'x', events: [{ type: 'remote', item: r4, ver: 'done' }] }).ok); assert.equal(row('C4').install.state, 'asked');
// stop, then ask again: a new number in the same row
assert.equal(ask(['C4'], { stop: 1 }), 1); assert(!('install' in poll('C4', NEED))); assert.equal(row('C4').install.state, 'stopped');
assert.equal(ask(['C4']), 1); assert.equal(s.sheets['Install now'].rows.filter(r => r[0] === 'C4').length, 1);
// a PC that is off: what it needed was saved, and the request waits for it, at most 30 days
s.ctx.needs_(true); delete s.cache.hb_C4; assert.equal(row('C4').needs, NEED); assert.equal(row('C4').install.state, 'asked');
s.sheets['Install now'].rows.find(r => r[0] === 'C4')[1] = String(Date.now() - 31 * 86400e3); clear();
assert(!('install' in poll('C4', NEED))); assert.equal(row('C4').install.state, 'stopped'); assert.equal(ask(['C4']), 1);
// blocked: not asked. Rubbish in needs is dropped
s.admin('adminAction', { op: 'block', user_id: 'C1' }); poll('C1', NEED); assert.equal(ask(['C1']), 0);
poll('C2', 'x|y,<b>~m~~1,ch341~z~~1,ch341~m~~3.8'); assert.equal(row('C2').needs, 'ch341~m~~3.8');
assert(!s.api({ action: 'adminInstallNow', token: 't', ids: [] }).ok);
// chosen software. This BC Cloud can choose (pick); an older one is asked only when it needs nothing else
const TVS = 'tvs-speed40plus', pick = { items: [TVS] };
poll('C2', ''); poll('C3', `${TVS}~o~1.2~1.3.0`); assert.equal(ask(['C2', 'C3', 'C5'], pick), 2); assert.equal(row('C2').install.items, TVS);
assert(!('install' in poll('C2', '')));                                                    // old BC Cloud, does not need it: waits for the update
assert(!('install' in poll('C2', 'periservices~o~1~2,' + TVS + '~o~1.2~1.3.0')));            // … nor when PeriServices would come along
const p2 = poll('C2', '', { pick: 1 }); assert.equal(p2.only, TVS); assert(p2.install);
const p3 = poll('C3', `${TVS}~o~1.2~1.3.0`); assert(p3.install);                            // it needs just that: also with 25.9.48
assert.equal(ask(['C3'], pick), 0); assert.equal(ask(['C3'], { items: ['ch341'] }), 1);       // another one joins, with a new number
assert.equal(poll('C3', '', { pick: 1 }).only, TVS + ',ch341'); assert.notEqual(poll('C3', '', { pick: 1 }).install, p3.install);
assert.equal(ask(['C3']), 0); say('C3', poll('C3', '', { pick: 1 }).install, 'installing'); assert.equal(ask(['C3'], { items: ['l1rd'] }), 0);
assert(!s.api({ action: 'adminInstallNow', token: 't', ids: ['C2'], items: ['<b>'] }).ok);
console.log('install now tests: OK');
