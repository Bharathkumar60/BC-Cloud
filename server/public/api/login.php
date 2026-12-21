<?php
define('BCC', 1); require dirname(__DIR__) . '/lib.php';
if ($_SERVER['REQUEST_METHOD'] !== 'POST') json_out(['ok' => false, 'message' => 'POST only'], 405);
$in = json_in();
$uid = trim((string)($in['user_id'] ?? ''));
$pw = (string)($in['password'] ?? '');
$mid = trim((string)($in['machine_id'] ?? ''));
$pc = mb_substr(trim((string)($in['pc_name'] ?? '')), 0, 60);
$ver = substr((string)($in['app_version'] ?? ''), 0, 20);
if ($uid === '' || $pw === '' || !preg_match('/^[a-f0-9]{64}$/', $mid))
    json_out(['ok' => false, 'message' => 'Enter User ID and password'], 400);

// Slow down guessing: at most 15 wrong tries per IP or per User ID in 15 minutes.
$since = date('Y-m-d H:i:s', time() - 900);
$s = db()->prepare("SELECT COUNT(*) FROM events WHERE event='login_failed' AND ts>? AND (ip=? OR user_id=?)");
$s->execute([$since, ip(), $uid]);
if ((int)$s->fetchColumn() >= 15) json_out(['ok' => false, 'message' => 'Too many wrong tries. Wait 15 minutes.'], 429);

$s = db()->prepare('SELECT * FROM agents WHERE user_id=?'); $s->execute([$uid]);
$a = $s->fetch();
if (!$a || !password_verify($pw, $a['pw_hash'])) {
    log_event($a ? (int)$a['id'] : null, $uid, 'login_failed', $pc);
    json_out(['ok' => false, 'message' => 'Wrong User ID or password'], 401);
}
if ($a['status'] !== 'active') {
    log_event((int)$a['id'], $uid, 'login_blocked', $pc);
    json_out(['ok' => false, 'message' => 'This User ID is blocked. Contact BC Cloud support.'], 403);
}
if ($a['machine_id'] && !hash_equals($a['machine_id'], $mid)) {
    log_event((int)$a['id'], $uid, 'login_other_pc', $pc);
    json_out(['ok' => false, 'message' => 'This User ID is locked to another PC (' . ($a['pc_name'] ?: 'unknown') .
        '). Ask BC Cloud support to reset the PC.'], 409);
}
if (!$a['machine_id']) {
    db()->prepare('UPDATE agents SET machine_id=?, pc_name=?, bound_at=? WHERE id=?')->execute([$mid, $pc, now(), $a['id']]);
    log_event((int)$a['id'], $uid, 'pc_locked', $pc);
}
$tok = bin2hex(random_bytes(32));
db()->prepare('DELETE FROM tokens WHERE agent_id=?')->execute([$a['id']]);
db()->prepare('INSERT INTO tokens(token_hash,agent_id,machine_id,created_at,expires_at) VALUES(?,?,?,?,?)')
    ->execute([hash('sha256', $tok), $a['id'], $mid, now(), time() + TOKEN_DAYS * 86400]);
db()->prepare('UPDATE agents SET last_seen=?, last_ip=?, app_version=?, pc_name=? WHERE id=?')
    ->execute([now(), ip(), $ver, $pc, $a['id']]);
log_event((int)$a['id'], $uid, 'login', $pc);
json_out(['ok' => true, 'token' => $tok, 'user_id' => $a['user_id'], 'name' => $a['name'], 'bank' => $a['bank']]);
