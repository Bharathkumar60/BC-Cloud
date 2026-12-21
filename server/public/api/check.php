<?php
define('BCC', 1); require dirname(__DIR__) . '/lib.php';
$a = require_agent();
json_out(['ok' => true, 'user_id' => $a['user_id'], 'name' => $a['name'], 'bank' => $a['bank']]);
