<?php
/**
 * Plugin Name: PSX Portfolio Research Widgets
 * Description: Daily PSX watchlist research, trend widgets and searchable research archive.
 * Version: 1.0.0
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
        $clean = array('symbol'=>$row['symbol'], 'last_bar'=>$row['last_bar'],
            'close_pkr'=>(float)$row['close_pkr'], 'setup'=>$row['setup'], 'technical_score'=>$row['technical_score']);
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
    $html = '<section class="zpsx-wrap"><h3>PSX Watchlist Research</h3><p class="zpsx-date">Market date ' . esc_html($data['as_of']) . ' · ' . count($data['rows']) . ' symbols · Independent PSX history</p>';
    if ($atts['view'] === 'cards') {
        $html .= '<div class="zpsx-cards">';
        foreach ($rows as $r) {
            $html .= '<article class="zpsx-card"><strong>' . esc_html($r['symbol']) . '</strong><div>PKR ' . esc_html(zpsx_num($r['close_pkr'])) .
                '</div><small>' . esc_html(zpsx_label($r['setup'])) . ' · ' . (int)$r['technical_score'] . '/15</small></article>';
        }
        $html .= '</div>';
    } else {
        $html .= '<div class="zpsx-scroll"><table><thead><tr><th>Symbol</th><th>PKR</th><th>RSI14</th><th>5d</th><th>20d</th><th>Trend</th><th>Technical</th></tr></thead><tbody>';
        foreach ($rows as $r) {
            $html .= '<tr><th scope="row">' . esc_html($r['symbol']) . '</th><td>' . esc_html(zpsx_num($r['close_pkr'])) .
                '</td><td>' . esc_html(zpsx_num($r['rsi14'])) . '</td><td>' . esc_html(zpsx_num($r['return_5d_pct'],'%')) .
                '</td><td>' . esc_html(zpsx_num($r['return_20d_pct'],'%')) . '</td><td>' . esc_html(zpsx_label($r['setup'])) . '</td><td>' . (int)$r['technical_score'] . '/15</td></tr>';
        }
        $html .= '</tbody></table></div>';
    }
    $html .= '<p class="zpsx-note">Research only. Technical scores are partial, may use limited history, and do not constitute buy approvals. Prices may lag.</p>';
    $archive = get_post_type_archive_link('zpsx_research');
    if ($archive) $html .= '<p><a href="' . esc_url($archive) . '">Daily research archive</a></p>';
    return $html . '</section>';
}
add_shortcode('psx_research', 'zpsx_render');
add_action('wp_enqueue_scripts', function() {
    wp_enqueue_style('zpsx-widget', plugins_url('widget.css', __FILE__), array(), '1.0.0');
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
