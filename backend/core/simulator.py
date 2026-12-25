from core.config import setting

async def advance_orders(conn, user_id):
    await conn.execute(
        "UPDATE twiggy.orders o SET status = t.status \
        FROM ( \
            SELECT s.id, CASE \
                WHEN s.minutes >= s.prep_minutes + s.travel_minutes THEN 'DELIVERED' \
                WHEN s.minutes >= s.prep_minutes THEN 'OUT_FOR_DELIVERY' \
                WHEN s.minutes >= 2 THEN 'PREPARING' \
                WHEN s.minutes >= 1 THEN 'ACCEPTED'\
                ELSE 'PLACED' END AS status \
            FROM (\
                SELECT o.id, c.prep_minutes, c.travel_minutes, \
                    extract(epoch FROM now() - o.created_at) / 60 * $2::float8 AS minutes \
                FROM twiggy.orders o\
                JOIN twiggy.confirmation c ON c.id = o.confirmation_id \
                WHERE o.user_id = $1 \
            ) s \
        ) t \
        WHERE o.id = t.id AND o.status <> t.status \
            AND o.status NOT IN ('DELIVERED', 'CANCELLED')",
            user_id, setting.SIM_SPEED
    )
