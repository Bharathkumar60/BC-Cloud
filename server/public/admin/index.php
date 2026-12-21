<?php
// BC Cloud admin: agents, User IDs, passwords, PC lock, installer files.
declare(strict_types=1);
define('BCC', 1);
require dirname(__DIR__) . '/lib.php';

session_name('BCCADMIN');
session_set_cookie_params(['lifetime' => 0, 'path' => '/admin/', 'secure' => !empty($_SERVER['HTTPS']),
    'httponly' => true, 'samesite' => 'Strict']);
session_start();
header('X-Frame-Options: DENY');
header('Cache-Control: no-store');

function h($s): string { return htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8'); }
function csrf(): string { return $_SESSION['csrf'] ??= bin2hex(random_bytes(16)); }
function csrf_field(): string { return '<input type="hidden" name="csrf" value="' . csrf() . '">'; }
function flash(string $msg, string $kind = 'ok'): void { $_SESSION['flash'][] = [$kind, $msg]; }
function back(string $qs = ''): never { header('Location: ./' . ($qs !== '' ? "?$qs" : '')); exit; }

$isAdmin = !empty($_SESSION['admin']) && ($_SESSION['admin_until'] ?? 0) > time();
if ($isAdmin) $_SESSION['admin_until'] = time() + 4 * 3600;
$adminHash = setting('admin_pw');
$act = (string)($_POST['act'] ?? '');

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    if (!hash_equals(csrf(), (string)($_POST['csrf'] ?? ''))) { flash('Page expired. Please try again.', 'err'); back(); }

    // ---- first-time setup and login
    if ($act === 'setup' && !$adminHash) {
        $code = cfg('setup_code');
        if ($code === '' || !hash_equals($code, trim((string)($_POST['code'] ?? '')))) { log_event(null, 'admin', 'admin_failed', 'setup'); flash('Wrong setup code', 'err'); back(); }
        $p1 = (string)($_POST['pw1'] ?? ''); $p2 = (string)($_POST['pw2'] ?? '');
        if (strlen($p1) < 8 || $p1 !== $p2) { flash('Password must be 8+ characters and both boxes must match', 'err'); back(); }
        setting('admin_pw', password_hash($p1, PASSWORD_DEFAULT));
        session_regenerate_id(true); $_SESSION['admin'] = 1; $_SESSION['admin_until'] = time() + 4 * 3600;
        log_event(null, 'admin', 'admin_setup'); flash('Admin password saved. Welcome!'); back();
    }
    if ($act === 'login') {
        $s = db()->prepare("SELECT COUNT(*) FROM events WHERE event='admin_failed' AND ts>?");
        $s->execute([date('Y-m-d H:i:s', time() - 900)]);
        if ((int)$s->fetchColumn() >= 10) { flash('Too many wrong tries. Wait 15 minutes.', 'err'); back(); }
        if ($adminHash && password_verify((string)($_POST['pw'] ?? ''), $adminHash)) {
            session_regenerate_id(true); $_SESSION['admin'] = 1; $_SESSION['admin_until'] = time() + 4 * 3600;
            log_event(null, 'admin', 'admin_login'); back();
        }
        log_event(null, 'admin', 'admin_failed'); sleep(1); flash('Wrong password', 'err'); back();
    }
    if (!$isAdmin) back();

    try {
        $id = (int)($_POST['id'] ?? 0);
        switch ($act) {
            case 'logout':
                $_SESSION = []; session_destroy(); header('Location: ./'); exit;
            case 'add':
                $batch = 'add-' . date('YmdHis');
                [$uid, $pw] = create_agent($_POST + ['batch' => $batch]);
                log_event(null, $uid, 'agent_added');
                flash("Agent added. User ID: <b>" . h($uid) . "</b> &nbsp; Password: <b>" . h($pw) . "</b>");
                back();
            case 'import':
                $link = trim((string)($_POST['sheet'] ?? ''));
                if ($link !== '') $rows = read_google_sheet($link);
                elseif (!empty($_FILES['file']['tmp_name']) && is_uploaded_file($_FILES['file']['tmp_name']))
                    $rows = read_table($_FILES['file']['tmp_name'], (string)$_FILES['file']['name']);
                else { flash('Choose an Excel file or paste a Google Sheet link', 'err'); back('page=add'); }
                if (count($rows) < 2) { flash('The file has no agent rows', 'err'); back(); }
                $map = null; $hdr = 0;
                foreach (array_slice($rows, 0, 10) as $hi => $hr) {
                    $mm = header_map($hr);
                    if ($mm['name'] >= 0 || $mm['csp_code'] >= 0) { $map = $mm; $hdr = $hi; break; }
                }
                if (!$map) { flash('Could not find a "Name" or "CSP Code" column heading in the sheet', 'err'); back('page=add'); }
                $batch = 'import-' . date('YmdHis');
                $added = 0; $skipped = [];
                $existsCsp = db()->prepare('SELECT user_id FROM agents WHERE csp_code<>"" AND csp_code=?');
                db()->beginTransaction();
                foreach (array_slice($rows, $hdr + 1) as $n => $r) {
                    $get = fn($k) => $map[$k] >= 0 ? trim((string)($r[$map[$k]] ?? '')) : '';
                    $a = ['name' => $get('name'), 'csp_code' => $get('csp_code'), 'mobile' => $get('mobile'),
                          'bank' => $get('bank') ?: 'SBI', 'user_id' => $get('user_id'), 'password' => $get('password'), 'batch' => $batch];
                    if ($a['name'] === '' && $a['csp_code'] === '') continue;
                    if ($a['csp_code'] !== '') {
                        $existsCsp->execute([$a['csp_code']]);
                        if ($u = $existsCsp->fetchColumn()) { $skipped[] = 'row ' . ($n + $hdr + 2) . ": CSP code already has ID $u"; continue; }
                    }
                    try { create_agent($a); $added++; }
                    catch (Throwable $e) { $skipped[] = 'row ' . ($n + $hdr + 2) . ': ' . (str_contains($e->getMessage(), 'UNIQUE') ? 'User ID already used' : $e->getMessage()); }
                }
                db()->commit();
                log_event(null, 'admin', 'import', "$added added");
                $msg = "<b>$added agents added.</b> <a href=\"?export=xlsx&batch=" . h($batch) . "\">Download their IDs and passwords (Excel)</a>";
                if ($skipped) $msg .= '<br>Skipped ' . count($skipped) . ': ' . h(implode('; ', array_slice($skipped, 0, 15))) . (count($skipped) > 15 ? ' …' : '');
                flash($msg);
                back();
            case 'block': case 'unblock':
                db()->prepare('UPDATE agents SET status=? WHERE id=?')->execute([$act === 'block' ? 'blocked' : 'active', $id]);
                if ($act === 'block') db()->prepare('DELETE FROM tokens WHERE agent_id=?')->execute([$id]);
                log_event($id, '', "agent_$act"); flash($act === 'block' ? 'Agent blocked. BC Cloud stops working on their PC.' : 'Agent unblocked.');
                back(http_build_query(['q' => $_POST['q'] ?? '']));
            case 'reset_pc':
                db()->prepare('UPDATE agents SET machine_id=NULL, pc_name=NULL, bound_at=NULL WHERE id=?')->execute([$id]);
                db()->prepare('DELETE FROM tokens WHERE agent_id=?')->execute([$id]);
                log_event($id, '', 'pc_reset'); flash('PC lock reset. The agent can now log in on their new PC.');
                back(http_build_query(['q' => $_POST['q'] ?? '']));
            case 'new_pw':
                $pw = new_password();
                db()->prepare('UPDATE agents SET pw_hash=?, pw_enc=? WHERE id=?')->execute([password_hash($pw, PASSWORD_DEFAULT), pw_encrypt($pw), $id]);
                db()->prepare('DELETE FROM tokens WHERE agent_id=?')->execute([$id]);
                log_event($id, '', 'pw_reset'); flash('New password: <b>' . h($pw) . '</b>');
                back(http_build_query(['q' => $_POST['q'] ?? '']));
            case 'edit':
                db()->prepare('UPDATE agents SET name=?, csp_code=?, mobile=?, bank=? WHERE id=?')
                    ->execute([trim((string)$_POST['name']), trim((string)$_POST['csp_code']), trim((string)$_POST['mobile']), strtoupper(trim((string)$_POST['bank'])), $id]);
                flash('Saved.'); back(http_build_query(['q' => $_POST['q'] ?? '']));
            case 'delete':
                db()->prepare('DELETE FROM tokens WHERE agent_id=?')->execute([$id]);
                db()->prepare('DELETE FROM agents WHERE id=?')->execute([$id]);
                log_event($id, '', 'agent_deleted'); flash('Agent deleted.'); back();
            case 'admin_pw':
                if (!password_verify((string)($_POST['old'] ?? ''), (string)$adminHash)) { flash('Current password is wrong', 'err'); back('page=settings'); }
                $p1 = (string)($_POST['pw1'] ?? '');
                if (strlen($p1) < 8 || $p1 !== ($_POST['pw2'] ?? '')) { flash('New password must be 8+ characters and both boxes must match', 'err'); back('page=settings'); }
                setting('admin_pw', password_hash($p1, PASSWORD_DEFAULT)); flash('Admin password changed.'); back('page=settings');
            case 'sync_one':
                $want = wanted_files(manifest());
                $name = (string)($_POST['name'] ?? '');
                if (!isset($want[$name])) json_out(['ok' => false, 'message' => 'Unknown file']);
                $r = sync_one($name, $want[$name][0], $want[$name][1]);
                json_out(['ok' => $r === 'ok', 'message' => $r]);
        }
    } catch (Throwable $e) {
        if (db()->inTransaction()) db()->rollBack();
        flash('Error: ' . h($e->getMessage()), 'err'); back();
    }
    back();
}

// ---------------------------------------------------------------- downloads (GET)
if ($isAdmin && isset($_GET['export'])) {
    $where = '1=1'; $args = [];
    if (!empty($_GET['batch'])) { $where = 'batch=?'; $args[] = (string)$_GET['batch']; }
    $s = db()->prepare("SELECT * FROM agents WHERE $where ORDER BY id"); $s->execute($args);
    $rows = [['User ID', 'Password', 'Name', 'CSP Code', 'Mobile', 'Bank', 'Status', 'PC', 'Last seen', 'BC Cloud version']];
    foreach ($s as $a) $rows[] = [$a['user_id'], pw_decrypt($a['pw_enc']), $a['name'], $a['csp_code'], $a['mobile'], $a['bank'],
        $a['status'], $a['pc_name'] ?: ($a['machine_id'] ? 'locked' : 'not yet'), $a['last_seen'], $a['app_version']];
    log_event(null, 'admin', 'export', (string)(count($rows) - 1));
    send_xlsx('BC-Cloud-agents-' . date('Y-m-d') . '.xlsx', $rows);
}
if ($isAdmin && isset($_GET['template'])) {
    send_xlsx('BC-Cloud-agents-template.xlsx', [['Name', 'CSP Code', 'Mobile', 'Bank'], ['Ravi Kumar', 'SBI123456', '9876543210', 'SBI']]);
}

// ---------------------------------------------------------------- pages
$flashes = $_SESSION['flash'] ?? []; unset($_SESSION['flash']);
$page = (string)($_GET['page'] ?? 'agents');
?><!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BC Cloud Admin</title>
<style>
:root{--navy:#073B82;--blue:#087BEF;--bg:#F3F7FC;--text:#142F4B;--muted:#718096;--line:#DCE6F0;--green:#18A66C;--red:#E74C55;--orange:#E99A16}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 "Segoe UI",system-ui,sans-serif;background:var(--bg);color:var(--text)}
header{background:#fff;border-bottom:1px solid var(--line);padding:10px 20px;display:flex;align-items:center;gap:16px}
header .brand{font-weight:700;font-size:20px;color:var(--navy)}header .brand span{color:var(--blue)}
header nav{display:flex;gap:4px;flex-wrap:wrap}header nav a{padding:6px 12px;border-radius:6px;color:var(--text);text-decoration:none}
header nav a.on{background:var(--navy);color:#fff}header form{margin-left:auto}
main{max-width:1250px;margin:0 auto;padding:18px}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px;margin-bottom:16px}
h2{margin:0 0 10px;font-size:17px;color:var(--navy)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:16px}
.stat{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px}.stat b{display:block;font-size:24px}
.stat small{color:var(--muted)}
input,select{font:inherit;padding:7px 9px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--text)}
button,.btn{font:inherit;padding:7px 14px;border:0;border-radius:6px;background:var(--blue);color:#fff;cursor:pointer;text-decoration:none;display:inline-block}
.btn.out{background:#fff;color:var(--blue);border:1px solid var(--blue)}button.sm{padding:3px 8px;font-size:12px}
button.red{background:var(--red)}button.gray{background:#8795a8}button.green{background:var(--green)}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:middle}
th{background:#f7fafd;color:var(--muted);font-weight:600;position:sticky;top:0}
.pill{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px}.pill.active{background:#e3f6ee;color:var(--green)}.pill.blocked{background:#fde8ea;color:var(--red)}
.flash{padding:10px 14px;border-radius:8px;margin-bottom:12px;background:#e3f6ee;border:1px solid #bfe9d5}.flash.err{background:#fde8ea;border-color:#f6c5ca}
.muted{color:var(--muted)}.pw{font-family:Consolas,monospace;cursor:pointer}.pw.hide{filter:blur(4px)}
td form{display:inline}.login{max-width:360px;margin:80px auto}
.login input{width:100%;margin-bottom:10px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:800px){.grid2{grid-template-columns:1fr}}
</style></head><body>
<?php if (!$isAdmin): ?>
<div class="login card">
  <div style="text-align:center;margin-bottom:14px"><div style="font-size:26px;font-weight:700;color:var(--navy)">BC <span style="color:var(--blue)">Cloud</span></div><div class="muted">Admin</div></div>
  <?php foreach ($flashes as [$k, $m]) echo "<div class=\"flash $k\">$m</div>"; ?>
  <?php if (!$adminHash): ?>
    <form method="post"><?= csrf_field() ?><input type="hidden" name="act" value="setup">
      <p class="muted">First time: enter the setup code, then choose your admin password.</p>
      <input name="code" placeholder="Setup code" autocomplete="off" required>
      <input name="pw1" type="password" placeholder="New admin password (8+ characters)" required>
      <input name="pw2" type="password" placeholder="Type it again" required>
      <button style="width:100%">Save and open admin</button></form>
  <?php else: ?>
    <form method="post"><?= csrf_field() ?><input type="hidden" name="act" value="login">
      <input name="pw" type="password" placeholder="Admin password" autofocus required>
      <button style="width:100%">Log in</button></form>
  <?php endif ?>
</div>
<?php else:
$tot = (int)db()->query('SELECT COUNT(*) FROM agents')->fetchColumn();
$blocked = (int)db()->query("SELECT COUNT(*) FROM agents WHERE status='blocked'")->fetchColumn();
$locked = (int)db()->query('SELECT COUNT(*) FROM agents WHERE machine_id IS NOT NULL')->fetchColumn();
$today = (int)db()->query("SELECT COUNT(*) FROM agents WHERE last_seen >= '" . date('Y-m-d 00:00:00') . "'")->fetchColumn();
?>
<header><div class="brand">BC <span>Cloud</span> Admin</div>
<nav><a href="./" class="<?= $page === 'agents' ? 'on' : '' ?>">Agents</a><a href="?page=add" class="<?= $page === 'add' ? 'on' : '' ?>">Add / Import</a>
<a href="?page=files" class="<?= $page === 'files' ? 'on' : '' ?>">Installer files</a><a href="?page=log" class="<?= $page === 'log' ? 'on' : '' ?>">Activity</a>
<a href="?page=settings" class="<?= $page === 'settings' ? 'on' : '' ?>">Settings</a></nav>
<form method="post"><?= csrf_field() ?><input type="hidden" name="act" value="logout"><button class="gray sm">Log out</button></form></header>
<main>
<?php foreach ($flashes as [$k, $m]) echo "<div class=\"flash $k\">$m</div>"; ?>

<?php if ($page === 'agents'):
$q = trim((string)($_GET['q'] ?? '')); $st = (string)($_GET['st'] ?? '');
$where = []; $args = [];
if ($q !== '') { $where[] = '(user_id LIKE ? OR name LIKE ? OR csp_code LIKE ? OR mobile LIKE ? OR pc_name LIKE ?)'; array_push($args, ...array_fill(0, 5, "%$q%")); }
if ($st === 'blocked') $where[] = "status='blocked'"; elseif ($st === 'notyet') $where[] = 'machine_id IS NULL'; elseif ($st === 'today') $where[] = "last_seen >= '" . date('Y-m-d 00:00:00') . "'";
$pg = max(1, (int)($_GET['p'] ?? 1)); $per = 100;
$sql = 'FROM agents' . ($where ? ' WHERE ' . implode(' AND ', $where) : '');
$cnt = db()->prepare("SELECT COUNT(*) $sql"); $cnt->execute($args); $found = (int)$cnt->fetchColumn();
$s = db()->prepare("SELECT * $sql ORDER BY id DESC LIMIT $per OFFSET " . (($pg - 1) * $per)); $s->execute($args);
?>
<div class="stats">
  <div class="stat"><b><?= $tot ?></b><small>Agents</small></div>
  <div class="stat"><b style="color:var(--green)"><?= $locked ?></b><small>Logged in (PC locked)</small></div>
  <div class="stat"><b style="color:var(--orange)"><?= $tot - $locked ?></b><small>Not logged in yet</small></div>
  <div class="stat"><b style="color:var(--blue)"><?= $today ?></b><small>Used BC Cloud today</small></div>
  <div class="stat"><b style="color:var(--red)"><?= $blocked ?></b><small>Blocked</small></div>
</div>
<div class="card">
  <form class="row" method="get">
    <input name="q" value="<?= h($q) ?>" placeholder="Search ID, name, CSP code, mobile, PC" style="flex:1;min-width:220px">
    <select name="st"><option value="">All</option><option value="today" <?= $st === 'today' ? 'selected' : '' ?>>Used today</option>
      <option value="notyet" <?= $st === 'notyet' ? 'selected' : '' ?>>Not logged in yet</option><option value="blocked" <?= $st === 'blocked' ? 'selected' : '' ?>>Blocked</option></select>
    <button>Search</button><a class="btn out" href="?export=xlsx">Download all (Excel)</a><a class="btn" href="?page=add">+ Add agent</a>
  </form>
</div>
<div class="card" style="padding:0;overflow:auto">
<table><tr><th>User ID</th><th>Password</th><th>Name</th><th>CSP Code</th><th>Mobile</th><th>Bank</th><th>Status</th><th>PC</th><th>Last seen</th><th>Ver</th><th></th></tr>
<?php foreach ($s as $a): $qq = h($q); ?>
<tr><td><b><?= h($a['user_id']) ?></b></td>
<td><span class="pw hide" title="Click to show" onclick="this.classList.toggle('hide')"><?= h(pw_decrypt($a['pw_enc'])) ?></span></td>
<td><?= h($a['name']) ?></td><td><?= h($a['csp_code']) ?></td><td><?= h($a['mobile']) ?></td><td><?= h($a['bank']) ?></td>
<td><span class="pill <?= h($a['status']) ?>"><?= h($a['status']) ?></span></td>
<td><?= $a['machine_id'] ? h($a['pc_name'] ?: 'locked') . '<br><small class="muted">' . h($a['bound_at']) . '</small>' : '<span class="muted">not yet</span>' ?></td>
<td><?= h($a['last_seen']) ?></td><td><?= h($a['app_version']) ?></td>
<td style="white-space:nowrap">
  <?php $f = fn($act, $label, $cls, $confirm) => '<form method="post" onsubmit="return confirm(\'' . h($confirm) . '\')">' . csrf_field() .
      '<input type="hidden" name="act" value="' . $act . '"><input type="hidden" name="id" value="' . (int)$a['id'] . '"><input type="hidden" name="q" value="' . $qq . '"><button class="sm ' . $cls . '">' . $label . '</button></form> '; ?>
  <?= $a['status'] === 'active' ? $f('block', 'Block', 'red', 'Block ' . $a['user_id'] . '? BC Cloud will stop working on their PC.') : $f('unblock', 'Unblock', 'green', 'Unblock ' . $a['user_id'] . '?') ?>
  <?= $a['machine_id'] ? $f('reset_pc', 'Reset PC', '', 'Reset the PC lock for ' . $a['user_id'] . '? They can then log in on another PC.') : '' ?>
  <?= $f('new_pw', 'New password', 'gray', 'Make a new password for ' . $a['user_id'] . '? The old one stops working.') ?>
  <a class="btn sm out" style="padding:2px 8px;font-size:12px" href="?page=edit&id=<?= (int)$a['id'] ?>">Edit</a>
</td></tr>
<?php endforeach ?>
</table>
<?php if (!$found): ?><p class="muted" style="padding:14px">No agents yet. Go to <a href="?page=add">Add / Import</a>.</p><?php endif ?>
</div>
<?php if ($found > $per): ?><div class="row"><?php for ($i = 1; $i <= ceil($found / $per); $i++): ?>
  <a class="btn sm <?= $i === $pg ? '' : 'out' ?>" style="padding:3px 9px" href="?<?= h(http_build_query(['q' => $q, 'st' => $st, 'p' => $i])) ?>"><?= $i ?></a><?php endfor ?></div><?php endif ?>

<?php elseif ($page === 'edit'):
$s = db()->prepare('SELECT * FROM agents WHERE id=?'); $s->execute([(int)($_GET['id'] ?? 0)]); $a = $s->fetch();
if (!$a) { echo '<p>Not found</p>'; } else { ?>
<div class="card" style="max-width:520px"><h2>Edit <?= h($a['user_id']) ?></h2>
<form method="post"><?= csrf_field() ?><input type="hidden" name="act" value="edit"><input type="hidden" name="id" value="<?= (int)$a['id'] ?>">
<p><input name="name" value="<?= h($a['name']) ?>" placeholder="Name" style="width:100%"></p>
<p><input name="csp_code" value="<?= h($a['csp_code']) ?>" placeholder="CSP Code" style="width:100%"></p>
<p><input name="mobile" value="<?= h($a['mobile']) ?>" placeholder="Mobile" style="width:100%"></p>
<p><input name="bank" value="<?= h($a['bank']) ?>" placeholder="Bank" style="width:100%"></p>
<button>Save</button></form>
<hr style="border:0;border-top:1px solid var(--line);margin:16px 0">
<form method="post" onsubmit="return confirm('Delete <?= h($a['user_id']) ?> for ever?')"><?= csrf_field() ?><input type="hidden" name="act" value="delete"><input type="hidden" name="id" value="<?= (int)$a['id'] ?>"><button class="red">Delete agent</button></form>
</div>
<?php } ?>

<?php elseif ($page === 'add'): ?>
<div class="grid2">
<div class="card"><h2>Import many agents from Excel</h2>
  <p class="muted">Excel (.xlsx) or .csv with a header row. Columns: <b>Name</b>, <b>CSP Code</b>, <b>Mobile</b>, <b>Bank</b>. A User ID (BC10001, BC10002 …) and password are made for every row.
  Optional columns <b>User ID</b> and <b>Password</b> are used if you fill them. Rows whose CSP code already has an ID are skipped.</p>
  <p><a href="?template=1">Download sample Excel</a></p>
  <form method="post" enctype="multipart/form-data" class="row"><?= csrf_field() ?><input type="hidden" name="act" value="import">
    <input type="file" name="file" accept=".xlsx,.csv" required><button>Upload and create IDs</button></form>
  <p class="muted" style="margin-top:16px">Or paste a Google Sheet link (sharing must be "Anyone with the link"):</p>
  <form method="post" class="row"><?= csrf_field() ?><input type="hidden" name="act" value="import">
    <input name="sheet" placeholder="https://docs.google.com/spreadsheets/d/…" style="flex:1;min-width:240px" required><button>Import from Google Sheet</button></form>
</div>
<div class="card"><h2>Add one agent</h2>
  <form method="post"><?= csrf_field() ?><input type="hidden" name="act" value="add">
  <p><input name="name" placeholder="Name" required style="width:100%"></p>
  <p><input name="csp_code" placeholder="CSP Code" style="width:100%"></p>
  <p><input name="mobile" placeholder="Mobile" style="width:100%"></p>
  <p><select name="bank" style="width:100%"><option>SBI</option><option>BOB</option><option>BOI</option><option>PNB</option><option>IDBI</option></select></p>
  <p><input name="user_id" placeholder="User ID (leave empty to make one)" style="width:100%"></p>
  <button>Create ID and password</button></form>
</div></div>

<?php elseif ($page === 'files'):
$want = wanted_files(manifest()); ?>
<div class="card"><h2>Installer files on this server</h2>
<p class="muted">Agents' PCs download installers from here only after login. Click <b>Copy missing files</b> after you publish a new version.</p>
<table id="ft"><tr><th>File</th><th>Status</th></tr>
<?php foreach ($want as $n => [$u, $sha]): $ok = local_file_ok($u, $sha); ?>
<tr data-name="<?= h($n) ?>" data-ok="<?= $ok ? 1 : 0 ?>"><td><?= h($n) ?></td><td class="st"><?= $ok ? '<span class="pill active">ready</span>' : '<span class="pill blocked">missing</span>' ?></td></tr>
<?php endforeach ?></table>
<p><button onclick="syncAll(this)">Copy missing files</button></p></div>
<script>
async function syncAll(b){b.disabled=true;for(const tr of document.querySelectorAll('#ft tr[data-name]')){if(tr.dataset.ok==='1')continue;
const st=tr.querySelector('.st');st.textContent='copying…';const fd=new FormData();fd.append('act','sync_one');fd.append('name',tr.dataset.name);fd.append('csrf','<?= csrf() ?>');
try{const r=await (await fetch('./',{method:'POST',body:fd})).json();st.innerHTML=r.ok?'<span class="pill active">ready</span>':'<span class="pill blocked">'+r.message+'</span>';if(r.ok)tr.dataset.ok='1';}catch(e){st.textContent='failed: '+e}}b.disabled=false;}
</script>

<?php elseif ($page === 'log'):
$s = db()->query('SELECT * FROM events ORDER BY id DESC LIMIT 300'); ?>
<div class="card" style="padding:0;overflow:auto"><table><tr><th>Time</th><th>User ID</th><th>Event</th><th>Detail</th><th>IP</th></tr>
<?php foreach ($s as $e): ?><tr><td><?= h($e['ts']) ?></td><td><?= h($e['user_id']) ?></td><td><?= h(str_replace('_', ' ', $e['event'])) ?></td><td><?= h($e['detail']) ?></td><td><?= h($e['ip']) ?></td></tr><?php endforeach ?>
</table></div>

<?php elseif ($page === 'settings'): ?>
<div class="card" style="max-width:480px"><h2>Change admin password</h2>
<form method="post"><?= csrf_field() ?><input type="hidden" name="act" value="admin_pw">
<p><input type="password" name="old" placeholder="Current password" required style="width:100%"></p>
<p><input type="password" name="pw1" placeholder="New password (8+ characters)" required style="width:100%"></p>
<p><input type="password" name="pw2" placeholder="Type it again" required style="width:100%"></p>
<button>Change</button></form></div>
<?php endif ?>
</main>
<?php endif ?>
</body></html>
