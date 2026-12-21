<?php
define('BCC', 1); require dirname(__DIR__) . '/lib.php';
require_agent();
$m = manifest();
if (!$m) json_out(['ok' => false, 'message' => 'Update list not available'], 503);
foreach (['packages', 'software', 'drivers'] as $k)
    if (isset($m[$k]) && is_array($m[$k])) foreach ($m[$k] as &$p) { rewrite_url($p); } unset($p);
if (!empty($m['app'])) rewrite_url($m['app']);
json_out($m);
