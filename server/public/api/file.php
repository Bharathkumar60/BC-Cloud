<?php
// Installer download for logged-in PCs. Supports Range requests (parallel + resumed downloads).
define('BCC', 1); require dirname(__DIR__) . '/lib.php';
require_agent();
$name = basename((string)($_GET['name'] ?? ''));
$path = BCC_PRIVATE . '/files/' . $name;
if ($name === '' || str_ends_with($name, '.sha256') || str_ends_with($name, '.part') || !is_file($path))
    json_out(['ok' => false, 'message' => 'File not found'], 404);
$size = filesize($path);
$start = 0; $end = $size - 1; $code = 200;
if (preg_match('/^bytes=(\d*)-(\d*)$/', (string)($_SERVER['HTTP_RANGE'] ?? ''), $r)) {
    if ($r[1] === '' && $r[2] !== '') { $start = max(0, $size - (int)$r[2]); }
    else { $start = (int)$r[1]; if ($r[2] !== '') $end = min($end, (int)$r[2]); }
    if ($start > $end || $start >= $size) { header("Content-Range: bytes */$size"); http_response_code(416); exit; }
    $code = 206;
}
@set_time_limit(0);
while (ob_get_level()) ob_end_clean();
http_response_code($code);
header('Content-Type: application/octet-stream');
header('Content-Disposition: attachment; filename="' . $name . '"');
header('Accept-Ranges: bytes');
header('Cache-Control: private, no-store');
header('X-Accel-Buffering: no');
header('Content-Length: ' . ($end - $start + 1));
if ($code === 206) header("Content-Range: bytes $start-$end/$size");
if ($_SERVER['REQUEST_METHOD'] === 'HEAD') exit;
$fh = fopen($path, 'rb'); fseek($fh, $start);
$left = $end - $start + 1;
while ($left > 0 && !feof($fh) && !connection_aborted()) {
    $buf = fread($fh, (int)min(1048576, $left)); echo $buf; flush(); $left -= strlen($buf);
}
fclose($fh);
