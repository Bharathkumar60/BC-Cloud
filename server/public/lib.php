<?php
// BC Cloud login server: shared code. Not a page.
declare(strict_types=1);
if (!defined('BCC')) { http_response_code(404); exit; }

const BCC_PRIVATE = __DIR__ . '/../../bccloud_private';   // outside public_html
const MANIFEST_SRC = 'https://raw.githubusercontent.com/Bharathkumar60/BC-Cloud/main/config/manifest-v2.json';
const TOKEN_DAYS = 120;

date_default_timezone_set('Asia/Kolkata');

function cfg(string $k): string {
    static $c = null;
    if ($c === null) {
        $f = BCC_PRIVATE . '/config.php';
        $c = is_file($f) ? (require $f) : [];
    }
    return (string)($c[$k] ?? '');
}

function db(): PDO {
    static $pdo = null;
    if ($pdo) return $pdo;
    @mkdir(BCC_PRIVATE . '/files', 0700, true);
    $pdo = new PDO('sqlite:' . BCC_PRIVATE . '/bccloud.sqlite', null, null,
        [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION, PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC]);
    $pdo->exec('PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;');
    $pdo->exec('CREATE TABLE IF NOT EXISTS agents (
        id INTEGER PRIMARY KEY, user_id TEXT UNIQUE NOT NULL COLLATE NOCASE, name TEXT, csp_code TEXT,
        mobile TEXT, bank TEXT, batch TEXT, pw_hash TEXT NOT NULL, pw_enc TEXT, status TEXT NOT NULL DEFAULT "active",
        machine_id TEXT, pc_name TEXT, bound_at TEXT, last_seen TEXT, app_version TEXT, last_ip TEXT,
        created_at TEXT NOT NULL)');
    $pdo->exec('CREATE TABLE IF NOT EXISTS tokens (token_hash TEXT PRIMARY KEY, agent_id INTEGER NOT NULL,
        machine_id TEXT NOT NULL, created_at TEXT NOT NULL, expires_at INTEGER NOT NULL)');
    $pdo->exec('CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts TEXT, agent_id INTEGER,
        user_id TEXT, event TEXT, detail TEXT, ip TEXT)');
    $pdo->exec('CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT)');
    return $pdo;
}

function now(): string { return date('Y-m-d H:i:s'); }
function ip(): string { return substr((string)($_SERVER['REMOTE_ADDR'] ?? ''), 0, 64); }

function setting(string $k, ?string $v = null): ?string {
    if ($v !== null) {
        db()->prepare('INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v')->execute([$k, $v]);
        return $v;
    }
    $s = db()->prepare('SELECT v FROM settings WHERE k=?'); $s->execute([$k]);
    $r = $s->fetchColumn();
    return $r === false ? null : (string)$r;
}

function log_event(?int $agentId, string $userId, string $event, string $detail = ''): void {
    db()->prepare('INSERT INTO events(ts,agent_id,user_id,event,detail,ip) VALUES(?,?,?,?,?,?)')
        ->execute([now(), $agentId, $userId, $event, mb_substr($detail, 0, 300), ip()]);
}

// Passwords: a hash to check logins, plus an encrypted copy so the admin can see / download them.
function enc_key(): string { return hash('sha256', 'bcc-pw|' . cfg('secret'), true); }
function pw_encrypt(string $pw): string {
    $iv = random_bytes(12); $tag = '';
    $ct = openssl_encrypt($pw, 'aes-256-gcm', enc_key(), OPENSSL_RAW_DATA, $iv, $tag);
    return base64_encode($iv . $tag . $ct);
}
function pw_decrypt(?string $b): string {
    if (!$b) return '';
    $raw = base64_decode($b, true);
    if ($raw === false || strlen($raw) < 29) return '';
    $pt = openssl_decrypt(substr($raw, 28), 'aes-256-gcm', enc_key(), OPENSSL_RAW_DATA, substr($raw, 0, 12), substr($raw, 12, 16));
    return $pt === false ? '' : $pt;
}
function new_password(): string {
    $a = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789';
    $p = '';
    for ($i = 0; $i < 8; $i++) $p .= $a[random_int(0, strlen($a) - 1)];
    return $p;
}
function next_user_id(): string {
    $max = (int)db()->query("SELECT MAX(CAST(SUBSTR(user_id,3) AS INTEGER)) FROM agents WHERE user_id GLOB 'BC[0-9]*'")->fetchColumn();
    return 'BC' . max(10001, $max + 1);
}

/** Create one agent. Returns [user_id, password]. */
function create_agent(array $a): array {
    $uid = trim((string)($a['user_id'] ?? '')) ?: next_user_id();
    if (!preg_match('/^[A-Za-z0-9_.-]{3,40}$/', $uid)) throw new RuntimeException("Bad User ID: $uid");
    $pw = trim((string)($a['password'] ?? '')) ?: new_password();
    db()->prepare('INSERT INTO agents(user_id,name,csp_code,mobile,bank,batch,pw_hash,pw_enc,status,created_at)
                   VALUES(?,?,?,?,?,?,?,?,"active",?)')
        ->execute([$uid, trim((string)($a['name'] ?? '')), trim((string)($a['csp_code'] ?? '')),
                   trim((string)($a['mobile'] ?? '')), strtoupper(trim((string)($a['bank'] ?? 'SBI'))) ?: 'SBI',
                   (string)($a['batch'] ?? ''), password_hash($pw, PASSWORD_DEFAULT), pw_encrypt($pw), now()]);
    return [$uid, $pw];
}

// ---------------------------------------------------------------- API helpers
function json_out(array $d, int $code = 200): never {
    http_response_code($code);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($d, JSON_UNESCAPED_SLASHES);
    exit;
}
function json_in(): array {
    $d = json_decode((string)file_get_contents('php://input'), true);
    return is_array($d) ? $d : $_POST;
}
function bearer(): string {
    $h = $_SERVER['HTTP_AUTHORIZATION'] ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? '';
    if (preg_match('/^Bearer\s+([a-f0-9]{64})$/i', $h, $m)) return strtolower($m[1]);
    return '';
}

/** Check the PC's token. Returns the agent row or sends 401/403 and stops. */
function require_agent(): array {
    $tok = bearer();
    $mid = (string)($_SERVER['HTTP_X_MACHINE_ID'] ?? '');
    if ($tok === '' || $mid === '') json_out(['ok' => false, 'reason' => 'login', 'message' => 'Please log in'], 401);
    $s = db()->prepare('SELECT a.*, t.machine_id AS t_mid, t.expires_at FROM tokens t JOIN agents a ON a.id=t.agent_id WHERE t.token_hash=?');
    $s->execute([hash('sha256', $tok)]);
    $a = $s->fetch();
    if (!$a || $a['expires_at'] < time())
        json_out(['ok' => false, 'reason' => 'login', 'message' => 'Session expired. Please log in again.'], 401);
    if ($a['status'] !== 'active')
        json_out(['ok' => false, 'reason' => 'blocked', 'message' => 'This User ID is blocked. Contact BC Cloud support.'], 403);
    if (!hash_equals((string)$a['t_mid'], $mid) || !hash_equals((string)$a['machine_id'], $mid))
        json_out(['ok' => false, 'reason' => 'login', 'message' => 'This User ID was moved to another PC. Please log in again.'], 401);
    $ver = substr((string)($_SERVER['HTTP_X_APP_VERSION'] ?? ''), 0, 20);
    db()->prepare('UPDATE agents SET last_seen=?, last_ip=?, app_version=COALESCE(NULLIF(?,""),app_version) WHERE id=?')
        ->execute([now(), ip(), $ver, $a['id']]);
    return $a;
}

function base_url(): string { return 'https://' . ($_SERVER['HTTP_HOST'] ?? 'bccloud.rddzyns.com'); }

/** Manifest from GitHub (cached 2 min), with download links pointing at this server. */
function manifest(): array {
    $cache = BCC_PRIVATE . '/manifest.json';
    if (!is_file($cache) || filemtime($cache) < time() - 120) {
        $ctx = stream_context_create(['http' => ['timeout' => 15, 'header' => "User-Agent: BC-Cloud-Server\r\nCache-Control: no-cache\r\n"]]);
        $raw = @file_get_contents(MANIFEST_SRC . '?t=' . time(), false, $ctx);
        if ($raw !== false && is_array(json_decode($raw, true))) file_put_contents($cache, $raw, LOCK_EX);
        else @touch($cache);
    }
    $m = json_decode((string)@file_get_contents($cache), true) ?: [];
    return $m;
}
function file_name_of(string $url): string { return basename(parse_url($url, PHP_URL_PATH) ?: ''); }
function local_file_ok(string $url, string $sha): bool {
    $n = file_name_of($url);
    $f = BCC_PRIVATE . '/files/' . $n;
    return $n !== '' && is_file($f) && strtolower((string)@file_get_contents("$f.sha256")) === strtolower($sha);
}
function rewrite_url(array &$item): void {
    $url = (string)($item['url'] ?? ''); $sha = (string)($item['sha256'] ?? '');
    if ($url !== '' && $sha !== '' && local_file_ok($url, $sha))
        $item['url'] = base_url() . '/api/file.php?name=' . rawurlencode(file_name_of($url));
}
/** Everything that should be stored here: [name => [url, sha256]]. */
function wanted_files(array $m): array {
    $out = [];
    $items = array_merge($m['packages'] ?? [], $m['software'] ?? [], $m['drivers'] ?? []);
    if (!empty($m['app'])) $items[] = $m['app'];
    foreach ($items as $it) {
        $u = (string)($it['url'] ?? ''); $s = (string)($it['sha256'] ?? '');
        if ($u !== '' && $s !== '') $out[file_name_of($u)] = [$u, strtolower($s)];
    }
    return $out;
}
/** Copy one file from GitHub into private storage and check its SHA-256. */
function sync_one(string $name, string $url, string $sha): string {
    $dir = BCC_PRIVATE . '/files'; @mkdir($dir, 0700, true);
    $dest = "$dir/$name";
    if (is_file($dest) && strtolower((string)@file_get_contents("$dest.sha256")) === $sha) return 'ok';
    @set_time_limit(340);
    $tmp = "$dest.part";
    $fh = fopen($tmp, 'wb');
    $ch = curl_init($url);
    curl_setopt_array($ch, [CURLOPT_FILE => $fh, CURLOPT_FOLLOWLOCATION => true, CURLOPT_TIMEOUT => 330,
        CURLOPT_USERAGENT => 'BC-Cloud-Server', CURLOPT_FAILONERROR => true]);
    $ok = curl_exec($ch); $err = curl_error($ch); curl_close($ch); fclose($fh);
    if (!$ok) { @unlink($tmp); return "download failed: $err"; }
    $got = hash_file('sha256', $tmp);
    if ($got !== $sha) { @unlink($tmp); return 'SHA-256 mismatch'; }
    rename($tmp, $dest);
    file_put_contents("$dest.sha256", $sha);
    return 'ok';
}

// ---------------------------------------------------------------- Excel (.xlsx) without extra libraries
/** Rows (arrays of strings) of the first sheet of an .xlsx, or of a .csv file. */
function read_table(string $path, string $origName): array {
    if (preg_match('/\.csv$/i', $origName)) {
        $rows = []; $fh = fopen($path, 'r');
        $first = fgets($fh); rewind($fh);
        $sep = substr_count((string)$first, ';') > substr_count((string)$first, ',') ? ';' : ',';
        while (($r = fgetcsv($fh, 0, $sep)) !== false) $rows[] = array_map(fn($v) => trim(preg_replace('/^\xEF\xBB\xBF/', '', (string)$v)), $r);
        fclose($fh);
        return $rows;
    }
    $z = new ZipArchive();
    if ($z->open($path) !== true) throw new RuntimeException('Not an Excel (.xlsx) or .csv file');
    $shared = [];
    if (($x = $z->getFromName('xl/sharedStrings.xml')) !== false) {
        $sx = simplexml_load_string($x);
        foreach ($sx->si as $si) {
            $t = isset($si->t) ? (string)$si->t : '';
            if (isset($si->r)) foreach ($si->r as $r) $t .= (string)$r->t;
            $shared[] = $t;
        }
    }
    $sheet = 'xl/worksheets/sheet1.xml';
    if ($z->getFromName($sheet) === false) {
        for ($i = 0; $i < $z->numFiles; $i++) {
            $n = $z->getNameIndex($i);
            if (preg_match('#^xl/worksheets/[^/]+\.xml$#', $n)) { $sheet = $n; break; }
        }
    }
    $sx = simplexml_load_string((string)$z->getFromName($sheet));
    $z->close();
    if (!$sx) throw new RuntimeException('Could not read the Excel sheet');
    $rows = [];
    foreach ($sx->sheetData->row as $row) {
        $cells = [];
        foreach ($row->c as $c) {
            $ref = (string)$c['r']; preg_match('/^([A-Z]+)/', $ref, $m);
            $col = 0; foreach (str_split($m[1] ?? 'A') as $ch) $col = $col * 26 + (ord($ch) - 64);
            $t = (string)$c['t'];
            if ($t === 's') $v = $shared[(int)$c->v] ?? '';
            elseif ($t === 'inlineStr') $v = (string)$c->is->t;
            else {
                $v = (string)$c->v;
                if (is_numeric($v) && preg_match('/^\d+(\.0+)?$|E\+/i', $v)) $v = number_format((float)$v, 0, '', '');
            }
            $cells[$col - 1] = trim($v);
        }
        if ($cells) { $max = max(array_keys($cells)); $r = []; for ($i = 0; $i <= $max; $i++) $r[] = $cells[$i] ?? ''; $rows[] = $r; }
    }
    return $rows;
}

/** Send an .xlsx download built from rows (first row = header). */
function send_xlsx(string $filename, array $rows): never {
    $esc = fn($s) => htmlspecialchars((string)$s, ENT_XML1 | ENT_QUOTES, 'UTF-8');
    $xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>';
    $n = count($rows[0] ?? []);
    for ($i = 1; $i <= $n; $i++) $xml .= "<col min=\"$i\" max=\"$i\" width=\"20\" customWidth=\"1\"/>";
    $xml .= '</cols><sheetData>';
    foreach ($rows as $ri => $r) {
        $xml .= '<row r="' . ($ri + 1) . '">';
        foreach (array_values($r) as $ci => $v) {
            $col = ''; $k = $ci + 1; while ($k > 0) { $m = ($k - 1) % 26; $col = chr(65 + $m) . $col; $k = intdiv($k - 1, 26); }
            $style = $ri === 0 ? ' s="1"' : '';
            $xml .= "<c r=\"$col" . ($ri + 1) . "\" t=\"inlineStr\"$style><is><t xml:space=\"preserve\">" . $esc($v) . '</t></is></c>';
        }
        $xml .= '</row>';
    }
    $xml .= '</sheetData></worksheet>';
    $tmp = tempnam(sys_get_temp_dir(), 'xlsx');
    $z = new ZipArchive(); $z->open($tmp, ZipArchive::OVERWRITE);
    $z->addFromString('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>');
    $z->addFromString('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>');
    $z->addFromString('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Agents" sheetId="1" r:id="rId1"/></sheets></workbook>');
    $z->addFromString('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>');
    $z->addFromString('xl/styles.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF073B82"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/></cellXfs></styleSheet>');
    $z->addFromString('xl/worksheets/sheet1.xml', $xml);
    $z->close();
    header('Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
    header('Content-Disposition: attachment; filename="' . $filename . '"');
    header('Content-Length: ' . filesize($tmp));
    readfile($tmp); unlink($tmp);
    exit;
}

/** Rows of a Google Sheet shared as "Anyone with the link" (the tab in the link, else the first tab). */
function read_google_sheet(string $link): array {
    if (!preg_match('#docs\.google\.com/spreadsheets/d/([A-Za-z0-9_-]{20,})#', $link, $m)) throw new RuntimeException('That is not a Google Sheet link');
    $url = "https://docs.google.com/spreadsheets/d/{$m[1]}/export?format=csv";
    if (preg_match('/[#&?]gid=(\d+)/', $link, $g)) $url .= '&gid=' . $g[1];
    $ch = curl_init($url);
    curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => true, CURLOPT_FOLLOWLOCATION => true, CURLOPT_TIMEOUT => 60, CURLOPT_USERAGENT => 'BC-Cloud-Server']);
    $csv = curl_exec($ch); $code = curl_getinfo($ch, CURLINFO_RESPONSE_CODE); $type = (string)curl_getinfo($ch, CURLINFO_CONTENT_TYPE); curl_close($ch);
    if ($csv === false || $code !== 200 || stripos($type, 'text/csv') === false)
        throw new RuntimeException('Could not read the Google Sheet. In Google Sheets click Share → General access → "Anyone with the link".');
    $tmp = tempnam(sys_get_temp_dir(), 'gs'); file_put_contents($tmp, $csv);
    try { return read_table($tmp, 'sheet.csv'); } finally { unlink($tmp); }
}

/** Which column holds what, from a heading row. -1 = not found. */
function header_map(array $row): array {
    $map = ['name' => -1, 'csp_code' => -1, 'mobile' => -1, 'bank' => -1, 'user_id' => -1, 'password' => -1];
    foreach ($row as $i => $hd) {
        $k = strtolower(preg_replace('/[^a-z]/i', '', (string)$hd));
        if ($k === '') continue;
        $pick = null;
        if (in_array($k, ['userid', 'loginid', 'username', 'bccloudid'], true)) $pick = 'user_id';
        elseif (in_array($k, ['password', 'pw', 'pass'], true)) $pick = 'password';
        elseif (str_contains($k, 'mobile') || str_contains($k, 'phone') || str_contains($k, 'contact') || $k === 'cell') $pick = 'mobile';
        elseif (str_contains($k, 'bank')) $pick = 'bank';
        elseif (str_contains($k, 'name') && !str_contains($k, 'branch') && !str_contains($k, 'village') && !str_contains($k, 'district')) $pick = 'name';
        elseif (str_contains($k, 'csp') || str_contains($k, 'kiosk') || in_array($k, ['code', 'bccode', 'agentcode', 'agentid', 'bcid', 'id'], true)) $pick = 'csp_code';
        if ($pick && $map[$pick] < 0) $map[$pick] = $i;
    }
    return $map;
}
