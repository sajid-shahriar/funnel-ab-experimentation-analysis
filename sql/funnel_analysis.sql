-- Cross-dialect SQL funnel analysis compatible with PostgreSQL and SQLite (3.25+).
-- Aggregates session-level progression using conditional aggregation (COUNT(DISTINCT CASE WHEN ...))
-- and window functions (LAG, FIRST_VALUE).

-- QUERY: overall_funnel
WITH step_counts AS (
    SELECT
        'overall' AS segment_value,
        COUNT(DISTINCT CASE WHEN event_name = 'page_view' THEN session_id END) AS page_view_sessions,
        COUNT(DISTINCT CASE WHEN event_name = 'add_to_cart' THEN session_id END) AS add_to_cart_sessions,
        COUNT(DISTINCT CASE WHEN event_name = 'checkout' THEN session_id END) AS checkout_sessions,
        COUNT(DISTINCT CASE WHEN event_name = 'purchase' THEN session_id END) AS purchase_sessions
    FROM events
),
unpivoted AS (
    SELECT segment_value, 1 AS step_order, 'page_view' AS step_name, page_view_sessions AS users FROM step_counts
    UNION ALL
    SELECT segment_value, 2 AS step_order, 'add_to_cart' AS step_name, add_to_cart_sessions AS users FROM step_counts
    UNION ALL
    SELECT segment_value, 3 AS step_order, 'checkout' AS step_name, checkout_sessions AS users FROM step_counts
    UNION ALL
    SELECT segment_value, 4 AS step_order, 'purchase' AS step_name, purchase_sessions AS users FROM step_counts
),
windowed AS (
    SELECT
        segment_value,
        step_order,
        step_name,
        users,
        LAG(step_name) OVER (PARTITION BY segment_value ORDER BY step_order) AS prev_step_name,
        LAG(users) OVER (PARTITION BY segment_value ORDER BY step_order) AS prev_step_users,
        FIRST_VALUE(users) OVER (PARTITION BY segment_value ORDER BY step_order) AS first_step_users
    FROM unpivoted
)
SELECT
    'overall' AS segment_type,
    segment_value,
    step_order,
    step_name,
    prev_step_name,
    users,
    prev_step_users,
    first_step_users,
    CASE
        WHEN prev_step_users IS NULL THEN 1.0
        ELSE COALESCE(1.0 * users / NULLIF(prev_step_users, 0), 0.0)
    END AS step_conversion_rate,
    CASE
        WHEN prev_step_users IS NULL OR prev_step_users = 0 THEN 0.0
        ELSE 1.0 - (1.0 * users / NULLIF(prev_step_users, 0))
    END AS dropoff_rate,
    COALESCE(1.0 * users / NULLIF(first_step_users, 0), 0.0) AS overall_conversion_rate
FROM windowed
ORDER BY segment_value, step_order;

-- QUERY: device_funnel
WITH step_counts AS (
    SELECT
        device_type AS segment_value,
        COUNT(DISTINCT CASE WHEN event_name = 'page_view' THEN session_id END) AS page_view_sessions,
        COUNT(DISTINCT CASE WHEN event_name = 'add_to_cart' THEN session_id END) AS add_to_cart_sessions,
        COUNT(DISTINCT CASE WHEN event_name = 'checkout' THEN session_id END) AS checkout_sessions,
        COUNT(DISTINCT CASE WHEN event_name = 'purchase' THEN session_id END) AS purchase_sessions
    FROM events
    GROUP BY device_type
),
unpivoted AS (
    SELECT segment_value, 1 AS step_order, 'page_view' AS step_name, page_view_sessions AS users FROM step_counts
    UNION ALL
    SELECT segment_value, 2 AS step_order, 'add_to_cart' AS step_name, add_to_cart_sessions AS users FROM step_counts
    UNION ALL
    SELECT segment_value, 3 AS step_order, 'checkout' AS step_name, checkout_sessions AS users FROM step_counts
    UNION ALL
    SELECT segment_value, 4 AS step_order, 'purchase' AS step_name, purchase_sessions AS users FROM step_counts
),
windowed AS (
    SELECT
        segment_value,
        step_order,
        step_name,
        users,
        LAG(step_name) OVER (PARTITION BY segment_value ORDER BY step_order) AS prev_step_name,
        LAG(users) OVER (PARTITION BY segment_value ORDER BY step_order) AS prev_step_users,
        FIRST_VALUE(users) OVER (PARTITION BY segment_value ORDER BY step_order) AS first_step_users
    FROM unpivoted
)
SELECT
    'device_type' AS segment_type,
    segment_value,
    step_order,
    step_name,
    prev_step_name,
    users,
    prev_step_users,
    first_step_users,
    CASE
        WHEN prev_step_users IS NULL THEN 1.0
        ELSE COALESCE(1.0 * users / NULLIF(prev_step_users, 0), 0.0)
    END AS step_conversion_rate,
    CASE
        WHEN prev_step_users IS NULL OR prev_step_users = 0 THEN 0.0
        ELSE 1.0 - (1.0 * users / NULLIF(prev_step_users, 0))
    END AS dropoff_rate,
    COALESCE(1.0 * users / NULLIF(first_step_users, 0), 0.0) AS overall_conversion_rate
FROM windowed
ORDER BY segment_value, step_order;

-- QUERY: channel_funnel
WITH step_counts AS (
    SELECT
        traffic_channel AS segment_value,
        COUNT(DISTINCT CASE WHEN event_name = 'page_view' THEN session_id END) AS page_view_sessions,
        COUNT(DISTINCT CASE WHEN event_name = 'add_to_cart' THEN session_id END) AS add_to_cart_sessions,
        COUNT(DISTINCT CASE WHEN event_name = 'checkout' THEN session_id END) AS checkout_sessions,
        COUNT(DISTINCT CASE WHEN event_name = 'purchase' THEN session_id END) AS purchase_sessions
    FROM events
    GROUP BY traffic_channel
),
unpivoted AS (
    SELECT segment_value, 1 AS step_order, 'page_view' AS step_name, page_view_sessions AS users FROM step_counts
    UNION ALL
    SELECT segment_value, 2 AS step_order, 'add_to_cart' AS step_name, add_to_cart_sessions AS users FROM step_counts
    UNION ALL
    SELECT segment_value, 3 AS step_order, 'checkout' AS step_name, checkout_sessions AS users FROM step_counts
    UNION ALL
    SELECT segment_value, 4 AS step_order, 'purchase' AS step_name, purchase_sessions AS users FROM step_counts
),
windowed AS (
    SELECT
        segment_value,
        step_order,
        step_name,
        users,
        LAG(step_name) OVER (PARTITION BY segment_value ORDER BY step_order) AS prev_step_name,
        LAG(users) OVER (PARTITION BY segment_value ORDER BY step_order) AS prev_step_users,
        FIRST_VALUE(users) OVER (PARTITION BY segment_value ORDER BY step_order) AS first_step_users
    FROM unpivoted
)
SELECT
    'traffic_channel' AS segment_type,
    segment_value,
    step_order,
    step_name,
    prev_step_name,
    users,
    prev_step_users,
    first_step_users,
    CASE
        WHEN prev_step_users IS NULL THEN 1.0
        ELSE COALESCE(1.0 * users / NULLIF(prev_step_users, 0), 0.0)
    END AS step_conversion_rate,
    CASE
        WHEN prev_step_users IS NULL OR prev_step_users = 0 THEN 0.0
        ELSE 1.0 - (1.0 * users / NULLIF(prev_step_users, 0))
    END AS dropoff_rate,
    COALESCE(1.0 * users / NULLIF(first_step_users, 0), 0.0) AS overall_conversion_rate
FROM windowed
ORDER BY segment_value, step_order;
