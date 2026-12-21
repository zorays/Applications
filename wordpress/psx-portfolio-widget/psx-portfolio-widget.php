<?php
/**
 * Plugin Name: PSX Portfolio Research Widgets
 * Description: Daily PSX watchlist research, trend widgets and searchable research archive.
 * Version: 1.1.1
 * Requires PHP: 7.4
 * License: GPL-2.0-or-later
 */
defined('ABSPATH') || exit;

function zpsx_register() {
    register_post_type('zpsx_research', array(
        'labels' => array('name' => 'PSX Research', 'singular_name' => 'PSX Research'),
        'public' => true, 'show_in_rest' => true, 'has_archive' => true,
        'rewrite' => array('slug' => 'psx-research'),
        'supports' => array('title','editor','revisions'),
    ));
}
add_action('init', 'zpsx_register');
register_activation_hook(__FILE__, function() { zpsx_register(); flush_rewrite_rules(); });
register_deactivation_hook(__FILE__, function() { flush_rewrite_rules(); });

function zpsx_auth($request) {
    if (strlen($request->get_body()) > 100000) return new WP_Error('too_large', 'Report too large.', array('status'=>413));
    $secret = defined('ZPSX_INGEST_SECRET') ? ZPSX_INGEST_SECRET : '';
    if (!is_string($secret) || strlen($secret) < 32) {
        return new WP_Error('not_configured', 'Ingestion is disabled.', array('status'=>503));
    }
    $ts = $request->get_header('x-zpsx-timestamp');
    $sig = $request->get_header('x-zpsx-signature');
    if (!is_string($ts) || !preg_match('/^\d{10}$/', $ts) || abs(time() - (int)$ts) > 300 ||
        !is_string($sig) || !preg_match('/^[a-f0-9]{64}$/', $sig)) {
        return new WP_Error('unauthorized', 'Invalid authentication.', array('status'=>401));
    }
    $expected = hash_hmac('sha256', $ts . '.' . $request->get_body(), $secret);
    if (!hash_equals($expected, $sig)) {
        return new WP_Error('unauthorized', 'Invalid authentication.', array('status'=>401));
    }
    return true;
}

function zpsx_validate($data) {
    if (!is_array($data) || ($data['schema_version'] ?? null) !== 1 ||
        !isset($data['as_of'], $data['generated_at'], $data['rows']) ||
        !is_string($data['as_of']) || !preg_match('/^\d{4}-\d{2}-\d{2}$/', $data['as_of']) ||
        !is_string($data['generated_at']) || strlen($data['generated_at']) > 40 ||
        !is_array($data['rows']) || count($data['rows']) < 1 || count($data['rows']) > 100) {
        return new WP_Error('invalid_payload', 'Invalid report.', array('status'=>400));
    }
    $day = DateTimeImmutable::createFromFormat('!Y-m-d', $data['as_of'], new DateTimeZone('Asia/Karachi'));
    $today = new DateTimeImmutable('today', new DateTimeZone('Asia/Karachi'));
    if (!$day || $day->format('Y-m-d') !== $data['as_of'] || $day > $today ||
        $day < $today->modify('-7 days') || strtotime($data['generated_at']) === false) {
        return new WP_Error('invalid_date', 'Report date is invalid or stale.', array('status'=>400));
    }
    $rows = array(); $seen = array();
    $setups = array('WATCH','B_TREND_RECOVERING','C_DISCOUNT_STILL_FALLING','D_OVERHEATED');
    foreach ($data['rows'] as $row) {
        if (!is_array($row) || !isset($row['symbol'], $row['last_bar'], $row['close_pkr'], $row['setup'], $row['technical_score']) ||
            !is_string($row['symbol']) || !preg_match('/^[A-Z][A-Z0-9]{1,11}$/', $row['symbol']) ||
            isset($seen[$row['symbol']]) || !is_string($row['last_bar']) ||
            !preg_match('/^\d{4}-\d{2}-\d{2}$/', $row['last_bar']) ||
            !in_array($row['setup'], $setups, true) ||
            !is_numeric($row['close_pkr']) || !is_finite((float)$row['close_pkr']) || $row['close_pkr'] <= 0 ||
            !is_int($row['technical_score']) || $row['technical_score'] < 0 || $row['technical_score'] > 15) {
            return new WP_Error('invalid_row', 'Invalid research row.', array('status'=>400));
        }
        $bar = DateTimeImmutable::createFromFormat('!Y-m-d', $row['last_bar'], new DateTimeZone('Asia/Karachi'));
        if (!$bar || $bar->format('Y-m-d') !== $row['last_bar'] || $bar > $day || $bar < $day->modify('-7 days')) {
            return new WP_Error('invalid_bar', 'Stale or invalid bar.', array('status'=>400));
        }
        $momentum_keys = array('close_above_sma20','ema10_above_ema21','supertrend_green','rsi_above_50','volume_above_prior_20d_mean');
        $reversion_keys = array('sma50_discount_10_to_20_pct','rsi_recovery_from_oversold','up_close_vs_prior_session','volume_at_least_prior_20d_mean','close_above_sma10');
        $momentum_checks = $row['momentum_checks'] ?? array();
        $reversion_checks = $row['mean_reversion_checks'] ?? array();
        if (!is_array($momentum_checks) || !is_array($reversion_checks)) {
            return new WP_Error('invalid_checks', 'Invalid calculation checks.', array('status'=>400));
        }
        $clean_momentum = array(); $clean_reversion = array();
        foreach ($momentum_keys as $key) {
            if (isset($momentum_checks[$key]) && !is_bool($momentum_checks[$key])) {
                return new WP_Error('invalid_checks', 'Invalid momentum check.', array('status'=>400));
            }
            $clean_momentum[$key] = isset($momentum_checks[$key]) ? $momentum_checks[$key] : false;
        }
        foreach ($reversion_keys as $key) {
            if (isset($reversion_checks[$key]) && !is_bool($reversion_checks[$key])) {
                return new WP_Error('invalid_checks', 'Invalid mean-reversion check.', array('status'=>400));
            }
            $clean_reversion[$key] = isset($reversion_checks[$key]) ? $reversion_checks[$key] : false;
        }
        if ($momentum_checks && 3 * count(array_filter($clean_momentum)) !== $row['technical_score']) {
            return new WP_Error('invalid_score', 'Technical score does not match its calculation checks.', array('status'=>400));
        }
        $reversion_score = $row['mean_reversion_score'] ?? null;
        if ($reversion_score !== null && (!is_int($reversion_score) || $reversion_score < 0 || $reversion_score > 20 ||
            5 * (int)$clean_reversion['sma50_discount_10_to_20_pct'] +
            6 * (int)$clean_reversion['rsi_recovery_from_oversold'] +
            3 * (int)$clean_reversion['up_close_vs_prior_session'] +
            3 * (int)$clean_reversion['volume_at_least_prior_20d_mean'] +
            3 * (int)$clean_reversion['close_above_sma10'] !== $reversion_score)) {
            return new WP_Error('invalid_score', 'Invalid mean-reversion score.', array('status'=>400));
        }
        $reversion_state = $row['mean_reversion_state'] ?? 'INSUFFICIENT_SMA50_HISTORY';
        $reversion_states = array('INSUFFICIENT_SMA50_HISTORY','EXTREME_OVERSOLD_CAUTION',
            'POTENTIAL_RECOVERY_RESEARCH_ONLY','DEEP_DISCOUNT_NO_REVERSAL','NO_CONFIRMED_REVERSAL');
        if (!is_string($reversion_state) || !in_array($reversion_state, $reversion_states, true)) {
            return new WP_Error('invalid_state', 'Invalid mean-reversion state.', array('status'=>400));
        }
        $clean = array('symbol'=>$row['symbol'], 'last_bar'=>$row['last_bar'],
            'close_pkr'=>(float)$row['close_pkr'], 'setup'=>$row['setup'], 'technical_score'=>$row['technical_score'],
            'momentum_checks'=>$clean_momentum, 'mean_reversion_checks'=>$clean_reversion,
            'mean_reversion_score'=>$reversion_score, 'mean_reversion_state'=>$reversion_state);
        foreach (array('rsi14','sma20','ema10','ema21','return_5d_pct','return_20d_pct') as $key) {
            $v = $row[$key] ?? null;
            if ($v !== null && (!is_numeric($v) || !is_finite((float)$v) || abs((float)$v) > 10000000 ||
                ($key === 'rsi14' && ($v < 0 || $v > 100)))) {
                return new WP_Error('invalid_indicator', 'Invalid indicator.', array('status'=>400));
            }
            $clean[$key] = $v === null ? null : (float)$v;
        }
        $clean['history_bars'] = isset($row['history_bars']) && is_int($row['history_bars']) ? max(0,min(300,$row['history_bars'])) : 0;
        $seen[$row['symbol']] = true; $rows[] = $clean;
    }
    return array('schema_version'=>1, 'as_of'=>$data['as_of'], 'generated_at'=>sanitize_text_field($data['generated_at']), 'rows'=>$rows);
}

function zpsx_valid_symbol($symbol) {
    return is_string($symbol) && preg_match('/^[A-Z][A-Z0-9]{1,11}$/', $symbol);
}
function zpsx_approved_symbols() {
    $items = get_option('zpsx_approved_symbols', array());
    if (!is_array($items)) return array();
    $clean = array();
    foreach ($items as $item) {
        $symbol = strtoupper((string)$item);
        if (zpsx_valid_symbol($symbol) && !in_array($symbol, $clean, true)) $clean[] = $symbol;
    }
    return array_slice($clean, 0, 57);
}
function zpsx_watchlist_endpoint() {
    return rest_ensure_response(array('status'=>'success', 'symbols'=>zpsx_approved_symbols()));
}
function zpsx_manage_symbol_requests_endpoint($request) {
    $data = $request->get_json_params();
    if (!is_array($data)) $data = $request->get_body_params();
    $raw_symbol = $data['symbol'] ?? '';
    $raw_note = $data['note'] ?? '';
    $symbol = is_string($raw_symbol) || is_numeric($raw_symbol)
        ? strtoupper(trim(sanitize_text_field((string)$raw_symbol))) : '';
    $note = is_string($raw_note) ? sanitize_textarea_field($raw_note) : '';
    $ip = isset($_SERVER['REMOTE_ADDR']) ? (string)$_SERVER['REMOTE_ADDR'] : 'unknown';
    $limit_key = 'zpsx_rest_req_' . substr(hash_hmac('sha256', $ip, wp_salt('nonce')), 0, 32);
    $limit_count = (int)get_transient($limit_key);
    if ($limit_count >= 3) return new WP_Error('rate_limited','Please wait before submitting another request.',array('status'=>429));
    set_transient($limit_key, $limit_count + 1, HOUR_IN_SECONDS);
    if (strlen($note) > 200) $note = substr($note, 0, 200);
    if (!zpsx_valid_symbol($symbol)) return new WP_Error('invalid_symbol','Enter a valid PSX ticker.',array('status'=>400));
    $latest = get_option('zpsx_latest', array());
    $current = isset($latest['rows']) && is_array($latest['rows']) ? array_column($latest['rows'], 'symbol') : array();
    if (in_array($symbol, zpsx_approved_symbols(), true) || in_array($symbol, $current, true)) {
        return rest_ensure_response(array('ok'=>true, 'status'=>'already_listed'));
    }
    $requests = get_option('zpsx_symbol_requests', array());
    if (!is_array($requests)) $requests = array();
    foreach ($requests as $item) {
        if (is_array($item) && ($item['symbol'] ?? '') === $symbol && ($item['status'] ?? '') === 'pending') {
            return rest_ensure_response(array('ok'=>true, 'status'=>'already_requested'));
        }
    }
    if (count(array_filter($requests, function($item) { return is_array($item) && ($item['status'] ?? '') === 'pending'; })) >= 100) {
        return new WP_Error('queue_full','The symbol request queue is full. Please try again later.',array('status'=>429));
    }
    $requests[] = array('id'=>wp_generate_uuid4(), 'symbol'=>$symbol, 'note'=>$note,
        'requested_at'=>current_time('mysql', true), 'status'=>'pending');
    update_option('zpsx_symbol_requests', array_slice($requests, -200), false);
    return rest_ensure_response(array('ok'=>true, 'status'=>'submitted'));
}
add_action('rest_api_init', function() {
    register_rest_route('zpsx/v1', '/watchlist', array('methods'=>'GET',
        'permission_callback'=>'__return_true', 'callback'=>'zpsx_watchlist_endpoint'));
    register_rest_route('zpsx/v1', '/requests', array('methods'=>'POST',
        'permission_callback'=>'__return_true', 'callback'=>'zpsx_manage_symbol_requests_endpoint'));
});

add_action('admin_menu', function() {
    add_submenu_page('edit.php?post_type=zpsx_research', 'Watchlist dashboard',
        'Watchlist dashboard', 'manage_options', 'zpsx-dashboard', 'zpsx_render_dashboard');
});
function zpsx_dashboard_action() {
    if (!current_user_can('manage_options')) wp_die('You do not have permission to manage the PSX watchlist.');
    check_admin_referer('zpsx_manage_watchlist');
    $operation = isset($_POST['operation']) ? sanitize_key(wp_unslash($_POST['operation'])) : '';
    $symbol = isset($_POST['symbol']) ? strtoupper(trim(sanitize_text_field(wp_unslash($_POST['symbol'])))) : '';
    $approved = zpsx_approved_symbols();
    $requests = get_option('zpsx_symbol_requests', array());
    if (!is_array($requests)) $requests = array();

    if ($operation === 'add' && zpsx_valid_symbol($symbol)) {
        $latest = get_option('zpsx_latest', array());
        $current = isset($latest['rows']) && is_array($latest['rows']) ? array_column($latest['rows'], 'symbol') : array();
        if (!in_array($symbol, $approved, true) && !in_array($symbol, $current, true) && count($approved) < 57) $approved[] = $symbol;
        update_option('zpsx_approved_symbols', array_values($approved), false);
    } elseif ($operation === 'remove' && zpsx_valid_symbol($symbol)) {
        $approved = array_values(array_filter($approved, function($item) use ($symbol) { return $item !== $symbol; }));
        update_option('zpsx_approved_symbols', $approved, false);
    } elseif (in_array($operation, array('approve','reject'), true) && isset($_POST['request_id'])) {
        $id = sanitize_text_field(wp_unslash($_POST['request_id']));
        foreach ($requests as &$item) {
            if (is_array($item) && ($item['id'] ?? '') === $id && ($item['status'] ?? '') === 'pending') {
                if ($operation === 'approve') {
                    $requested_symbol = strtoupper((string)($item['symbol'] ?? ''));
                    $latest = get_option('zpsx_latest', array());
                    $current = isset($latest['rows']) && is_array($latest['rows']) ? array_column($latest['rows'], 'symbol') : array();
                    if (zpsx_valid_symbol($requested_symbol) && !in_array($requested_symbol, $current, true)
                        && !in_array($requested_symbol, $approved, true)) {
                        if (count($approved) >= 57) {
                            $item['status'] = 'pending';
                            continue;
                        }
                        $approved[] = $requested_symbol;
                        update_option('zpsx_approved_symbols', array_values($approved), false);
                    }
                    $item['status'] = 'approved';
                } else {
                    $item['status'] = 'rejected';
                }
                break;
            }
        }
        unset($item);
        update_option('zpsx_symbol_requests', $requests, false);
    }
    wp_safe_redirect(add_query_arg('updated', '1', admin_url('edit.php?post_type=zpsx_research&page=zpsx-dashboard')));
    exit;
}
add_action('admin_post_zpsx_dashboard_action', 'zpsx_dashboard_action');

function zpsx_render_dashboard() {
    if (!current_user_can('manage_options')) return;
    $latest = get_option('zpsx_latest', array());
    $current = isset($latest['rows']) && is_array($latest['rows']) ? array_column($latest['rows'], 'symbol') : array();
    $approved = zpsx_approved_symbols();
    $requests = get_option('zpsx_symbol_requests', array());
    if (!is_array($requests)) $requests = array();
    echo '<div class="wrap"><h1>PSX Watchlist Dashboard</h1>';
    if (isset($_GET['updated'])) echo '<div class="notice notice-success is-dismissible"><p>Watchlist changes saved. Approved symbols are picked up by the next successful research run.</p></div>';
    echo '<p>Manage approved additions and review community ticker requests. The existing core watchlist stays in GitHub. Approved additions are fetched by the next scheduled or master-branch research run.</p>';
    echo '<h2>Manually add a symbol</h2><form method="post" action="' . esc_url(admin_url('admin-post.php')) . '">';
    echo '<input type="hidden" name="action" value="zpsx_dashboard_action"><input type="hidden" name="operation" value="add">';
    wp_nonce_field('zpsx_manage_watchlist');
    echo '<label for="zpsx-symbol">PSX ticker </label><input id="zpsx-symbol" name="symbol" maxlength="12" required pattern="[A-Za-z][A-Za-z0-9]{1,11}" placeholder="NML"> ';
    submit_button('Add to approved watchlist', 'primary', 'submit', false);
    echo '</form><h2>Current published symbols (' . (int)count($current) . ')</h2><p>' . esc_html(implode(', ', $current)) . '</p>';
    echo '<h2>Approved additions (' . (int)count($approved) . ' / 57)</h2>';
    if ($approved) {
        echo '<ul class="zpsx-admin-symbols">';
        foreach ($approved as $item) {
            echo '<li><strong>' . esc_html($item) . '</strong> <form class="zpsx-inline-form" method="post" action="' . esc_url(admin_url('admin-post.php')) . '">';
            echo '<input type="hidden" name="action" value="zpsx_dashboard_action"><input type="hidden" name="operation" value="remove"><input type="hidden" name="symbol" value="' . esc_attr($item) . '">';
            wp_nonce_field('zpsx_manage_watchlist');
            submit_button('Remove addition', 'secondary small', 'submit', false);
            echo '</form></li>';
        }
        echo '</ul>';
    } else {
        echo '<p>No dashboard additions yet.</p>';
    }
    echo '<h2>Symbol requests</h2><table class="widefat striped"><thead><tr><th>Symbol</th><th>Request note</th><th>Submitted (UTC)</th><th>Status / action</th></tr></thead><tbody>';
    if (!$requests) echo '<tr><td colspan="4">No requests yet.</td></tr>';
    foreach (array_reverse($requests) as $item) {
        if (!is_array($item)) continue;
        $status = (string)($item['status'] ?? 'pending');
        echo '<tr><td><strong>' . esc_html((string)($item['symbol'] ?? '')) . '</strong></td><td>' . esc_html((string)($item['note'] ?? '')) . '</td><td>' . esc_html((string)($item['requested_at'] ?? '')) . '</td><td>' . esc_html(ucfirst($status));
        if ($status === 'pending') {
            foreach (array('approve'=>'Approve & add','reject'=>'Reject') as $op=>$label) {
                echo ' <form class="zpsx-inline-form" method="post" action="' . esc_url(admin_url('admin-post.php')) . '">';
                echo '<input type="hidden" name="action" value="zpsx_dashboard_action"><input type="hidden" name="operation" value="' . esc_attr($op) . '"><input type="hidden" name="request_id" value="' . esc_attr((string)($item['id'] ?? '')) . '">';
                wp_nonce_field('zpsx_manage_watchlist');
                submit_button($label, $op === 'approve' ? 'primary small' : 'secondary small', 'submit', false);
                echo '</form>';
            }
        }
        echo '</td></tr>';
    }
    echo '</tbody></table><p class="description">The public request form is available with <code>[psx_symbol_request]</code>.</p></div>';
}

function zpsx_request_redirect($status) {
    $referer = wp_get_referer();
    $target = $referer ? remove_query_arg('zpsx_request', $referer) : home_url('/');
    wp_safe_redirect(add_query_arg('zpsx_request', $status, $target));
    exit;
}
function zpsx_submit_public_request() {
    if (!isset($_POST['zpsx_request_nonce']) || !wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['zpsx_request_nonce'])), 'zpsx_request_symbol')) {
        zpsx_request_redirect('error');
    }
    if (!empty($_POST['company'])) zpsx_request_redirect('submitted');
    $symbol = isset($_POST['symbol']) ? strtoupper(trim(sanitize_text_field(wp_unslash($_POST['symbol'])))) : '';
    $note = isset($_POST['note']) ? sanitize_textarea_field(wp_unslash($_POST['note'])) : '';
    if (!zpsx_valid_symbol($symbol)) zpsx_request_redirect('invalid');
    if (strlen($note) > 200) $note = substr($note, 0, 200);
    $data = array('symbol'=>$symbol, 'note'=>$note);
    $request = new WP_REST_Request('POST', '/zpsx/v1/requests');
    $request->set_body_params($data);
    $result = zpsx_manage_symbol_requests_endpoint($request);
    if (is_wp_error($result)) zpsx_request_redirect('error');
    $status = $result->get_data()['status'] ?? 'submitted';
    zpsx_request_redirect($status === 'already_listed' ? 'listed' : ($status === 'already_requested' ? 'duplicate' : 'submitted'));
}
add_action('admin_post_nopriv_zpsx_submit_request', 'zpsx_submit_public_request');
add_action('admin_post_zpsx_submit_request', 'zpsx_submit_public_request');

function zpsx_request_shortcode() {
    $status = isset($_GET['zpsx_request']) ? sanitize_key(wp_unslash($_GET['zpsx_request'])) : '';
    $messages = array('submitted'=>'Request received for admin review.', 'listed'=>'That ticker is already on the published watchlist.',
        'duplicate'=>'A request for that ticker is already awaiting review.', 'invalid'=>'Enter a valid PSX ticker.',
        'limited'=>'Please wait before submitting another request.', 'error'=>'The request could not be submitted. Please try again.');
    $html = '<section class="zpsx-request"><h3>Request a PSX symbol</h3><p>An admin reviews every request before a ticker joins the research watchlist.</p>';
    if (isset($messages[$status])) $html .= '<p class="zpsx-request-status" role="status">' . esc_html($messages[$status]) . '</p>';
    $html .= '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '">';
    $html .= '<input type="hidden" name="action" value="zpsx_submit_request">';
    $html .= wp_nonce_field('zpsx_request_symbol', 'zpsx_request_nonce', true, false);
    $html .= '<label for="zpsx-request-symbol">PSX ticker</label><input id="zpsx-request-symbol" name="symbol" maxlength="12" required pattern="[A-Za-z][A-Za-z0-9]{1,11}" placeholder="NML">';
    $html .= '<label for="zpsx-request-note">Why should it be reviewed? (optional)</label><textarea id="zpsx-request-note" name="note" maxlength="200" rows="3"></textarea>';
    $html .= '<div class="zpsx-honeypot" aria-hidden="true"><label>Company<input name="company" tabindex="-1" autocomplete="off"></label></div>';
    $html .= '<button type="submit">Submit symbol request</button></form></section>';
    return $html;
}
add_shortcode('psx_symbol_request', 'zpsx_request_shortcode');

function zpsx_ingest($request) {
    if (strlen($request->get_body()) > 100000) return new WP_Error('too_large','Report too large.',array('status'=>413));
    $data = zpsx_validate(json_decode($request->get_body(), true));
    if (is_wp_error($data)) return $data;
    $latest = get_option('zpsx_latest', array());
    if (!empty($latest['as_of']) && $data['as_of'] < $latest['as_of']) {
        return new WP_Error('older_report','Older report rejected.',array('status'=>409));
    }
    if (!empty($latest['as_of']) && $data['as_of'] === $latest['as_of'] &&
        strtotime($data['generated_at']) < strtotime($latest['generated_at'])) {
        return new WP_Error('older_report','Older report rejected.',array('status'=>409));
    }
    $slug = 'daily-' . $data['as_of'];
    $existing = get_page_by_path($slug, OBJECT, 'zpsx_research');
    $symbols = implode(', ', array_column($data['rows'], 'symbol'));
    $body = '<p>PSX daily technical research. Symbols: ' . esc_html($symbols) . '.</p>' .
        '<!-- wp:shortcode -->[psx_research date="' . esc_attr($data['as_of']) . '"]<!-- /wp:shortcode -->';
    $post = array('post_type'=>'zpsx_research', 'post_status'=>'publish', 'post_name'=>$slug,
        'post_title'=>'PSX Watchlist Research — ' . $data['as_of'], 'post_content'=>$body);
    if ($existing) $post['ID'] = $existing->ID;
    // Store the sanitized daily report before the post so the shortcode can render it.
    update_option('zpsx_day_' . $data['as_of'], $data, false);
    $id = wp_insert_post(wp_slash($post), true);
    if (is_wp_error($id)) return $id;
    update_option('zpsx_latest', $data, false);
    return rest_ensure_response(array('ok'=>true,'date'=>$data['as_of'],'rows'=>count($data['rows']),'post_id'=>$id));
}
add_action('rest_api_init', function() {
    register_rest_route('zpsx/v1', '/reports', array('methods'=>'POST',
        'permission_callback'=>'zpsx_auth', 'callback'=>'zpsx_ingest'));
});

function zpsx_render_checks($row) {
    $labels = array(
        'close_above_sma20'=>'Close above 20-day SMA',
        'ema10_above_ema21'=>'EMA10 above EMA21',
        'supertrend_green'=>'Supertrend is green',
        'rsi_above_50'=>'RSI14 at least 50',
        'volume_above_prior_20d_mean'=>'Volume at least prior 20-day mean',
    );
    $checks = isset($row['momentum_checks']) && is_array($row['momentum_checks']) ? $row['momentum_checks'] : array();
    if (count($checks) < count($labels)) {
        return '<p class="zpsx-limited">Detailed calculation ticks will appear after the next research refresh.</p>';
    }
    $html = '<details class="zpsx-checks" open><summary>Calculation ticks</summary><p><strong>Momentum score</strong> · ' . (int)($row['technical_score'] ?? 0) . '/15</p><ul>';
    foreach ($labels as $key=>$label) {
        $passed = !empty($checks[$key]);
        $html .= '<li><span class="' . ($passed ? 'zpsx-pass' : 'zpsx-fail') . '" aria-label="' . ($passed ? 'Pass' : 'Not passed') . '">' . ($passed ? '&#10003;' : '&#10007;') . '</span> ' . esc_html($label) . ' <small>' . ($passed ? '+3' : '0') . '</small></li>';
    }
    $html .= '</ul>';
    if (isset($row['mean_reversion_score']) && $row['mean_reversion_score'] !== null) {
        $reversion_labels = array(
            'sma50_discount_10_to_20_pct'=>array('Close 10–20% below 50-day SMA',5),
            'rsi_recovery_from_oversold'=>array('RSI recovering from below 35',6),
            'up_close_vs_prior_session'=>array('Close above prior session',3),
            'volume_at_least_prior_20d_mean'=>array('Volume at least prior 20-day mean',3),
            'close_above_sma10'=>array('Close above 10-day SMA',3),
        );
        $reversion_checks = isset($row['mean_reversion_checks']) && is_array($row['mean_reversion_checks']) ? $row['mean_reversion_checks'] : array();
        $html .= '<p><strong>Separate mean-reversion component</strong> · ' . (int)$row['mean_reversion_score'] . '/20</p><ul>';
        foreach ($reversion_labels as $key=>$definition) {
            $passed = !empty($reversion_checks[$key]);
            $html .= '<li><span class="' . ($passed ? 'zpsx-pass' : 'zpsx-fail') . '" aria-label="' . ($passed ? 'Pass' : 'Not passed') . '">' . ($passed ? '&#10003;' : '&#10007;') . '</span> ' . esc_html($definition[0]) . ' <small>' . ($passed ? '+' . (int)$definition[1] : '0') . '</small></li>';
        }
        $html .= '</ul>';
    } else {
        $html .= '<p class="zpsx-limited">Mean-reversion score unavailable: at least 50 bars are needed for the SMA50 check. Current history: ' . (int)($row['history_bars'] ?? 0) . ' bars.</p>';
    }
    return $html . '</details>';
}

function zpsx_label($setup) {
    $labels = array('WATCH'=>'Watch', 'B_TREND_RECOVERING'=>'Trend recovering',
        'C_DISCOUNT_STILL_FALLING'=>'Downtrend / discount', 'D_OVERHEATED'=>'Overheated');
    return $labels[$setup] ?? 'Watch';
}
function zpsx_num($value, $suffix='') {
    return $value === null ? '—' : number_format((float)$value, 2) . $suffix;
}
function zpsx_render($atts = array()) {
    $atts = shortcode_atts(array('date'=>'','limit'=>12,'view'=>'table'), $atts, 'psx_research');
    $day = (string)$atts['date'];
    if ($day !== '' && !preg_match('/^\d{4}-\d{2}-\d{2}$/', $day)) return '';
    $data = $day ? get_option('zpsx_day_' . $day, array()) : get_option('zpsx_latest', array());
    if (empty($data['rows'])) return '<p class="zpsx-empty">No verified daily research available yet.</p>';
    $limit = max(1,min(100,(int)$atts['limit']));
    $rows = array_slice($data['rows'], 0, $limit);
    $html = '<section class="zpsx-wrap"><h3>PSX Watchlist Research</h3><p class="zpsx-date">Market date ' . esc_html($data['as_of']) . ' · ' . count($data['rows']) . ' symbols · 30-bar StockHub history where available</p>';
    if ($atts['view'] === 'cards') {
        $html .= '<div class="zpsx-cards">';
        foreach ($rows as $r) {
            $html .= '<article class="zpsx-card"><strong>' . esc_html($r['symbol']) . '</strong><div>PKR ' . esc_html(zpsx_num($r['close_pkr'])) .
                '</div><small>' . esc_html(zpsx_label($r['setup'])) . ' · ' . (int)$r['technical_score'] . '/15</small>' . zpsx_render_checks($r) . '</article>';
        }
        $html .= '</div>';
    } else {
        $html .= '<div class="zpsx-scroll"><table><thead><tr><th>Symbol</th><th>PKR</th><th>RSI14</th><th>5d</th><th>20d</th><th>Trend</th><th>Technical</th><th>Calculation ticks</th></tr></thead><tbody>';
        foreach ($rows as $r) {
            $html .= '<tr><th scope="row">' . esc_html($r['symbol']) . '</th><td>' . esc_html(zpsx_num($r['close_pkr'])) .
                '</td><td>' . esc_html(zpsx_num($r['rsi14'])) . '</td><td>' . esc_html(zpsx_num($r['return_5d_pct'],'%')) .
                '</td><td>' . esc_html(zpsx_num($r['return_20d_pct'],'%')) . '</td><td>' . esc_html(zpsx_label($r['setup'])) . '</td><td>' . (int)$r['technical_score'] . '/15</td><td>' . zpsx_render_checks($r) . '</td></tr>';
        }
        $html .= '</tbody></table></div>';
    }
    $html .= '<details class="zpsx-method"><summary>How the calculation works</summary><p>The technical momentum component is 5 checks worth 3 points each: close above SMA20, EMA10 above EMA21, green Supertrend, RSI14 at least 50, and volume at least the previous 20-session mean.</p><p>A separate mean-reversion research component is out of 20: 5 points for a 10–20% discount to SMA50, 6 for RSI recovery from below 35, and 3 each for an up-close, volume confirmation, and close above SMA10. It is not added to the 15-point momentum component. With fewer than 50 bars, the SMA50-based component is unavailable.</p><p>This is partial technical research, not a complete 100-point investment verdict. Fundamentals, valuation, current Shariah status, spreads and portfolio exposure are not scored here. No buy is approved.</p></details><p class="zpsx-note">Research only. Technical scores are partial, may use limited history, and do not constitute buy approvals. Prices may lag.</p>';
    $archive = get_post_type_archive_link('zpsx_research');
    if ($archive) $html .= '<p><a href="' . esc_url($archive) . '">Daily research archive</a></p>';
    return $html . '</section>';
}
add_shortcode('psx_research', 'zpsx_render');
add_action('wp_enqueue_scripts', function() {
    wp_enqueue_style('zpsx-widget', plugins_url('widget.css', __FILE__), array(), '1.1.1');
});
class ZPSX_Widget extends WP_Widget {
    public function __construct() { parent::__construct('zpsx_widget', 'PSX Research', array('description'=>'Latest PSX watchlist trends.')); }
    public function widget($args, $instance) {
        echo $args['before_widget'];
        if (!empty($instance['title'])) echo $args['before_title'] . esc_html($instance['title']) . $args['after_title'];
        echo zpsx_render(array('limit'=>isset($instance['limit']) ? (int)$instance['limit'] : 5, 'view'=>'cards'));
        echo $args['after_widget'];
    }
    public function form($instance) {
        $title = $instance['title'] ?? ''; $limit = $instance['limit'] ?? 5;
        echo '<p><label for="' . esc_attr($this->get_field_id('title')) . '">Title</label><input class="widefat" id="' . esc_attr($this->get_field_id('title')) . '" name="' . esc_attr($this->get_field_name('title')) . '" value="' . esc_attr($title) . '"></p>';
        echo '<p><label for="' . esc_attr($this->get_field_id('limit')) . '">Rows</label><input type="number" min="1" max="100" id="' . esc_attr($this->get_field_id('limit')) . '" name="' . esc_attr($this->get_field_name('limit')) . '" value="' . esc_attr($limit) . '"></p>';
    }
    public function update($new, $old) { return array('title'=>sanitize_text_field($new['title'] ?? ''), 'limit'=>max(1,min(100,(int)($new['limit'] ?? 5)))); }
}
add_action('widgets_init', function() { register_widget('ZPSX_Widget'); });
