from datetime import datetime, timezone
from uuid import UUID

from psycopg_pool import ConnectionPool


class DailyLimitReached(Exception):
    """Raised when a visitor, or all visitors together, used up today's free allowance."""


class UsageRepository:
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def count(self, visitor_id: UUID, kind: str, visitor_limit: int, total_limit: int) -> None:
        """Add one use for today, or raise DailyLimitReached."""
        day = datetime.now(timezone.utc).date()
        with self._pool.connection() as connection:
            row = connection.execute(
                """
                SELECT COALESCE(SUM(count), 0) AS total,
                       COALESCE(SUM(count) FILTER (WHERE visitor_id = %s), 0) AS mine
                FROM daily_usage WHERE day = %s AND kind = %s
                """,
                (visitor_id, day, kind),
            ).fetchone()
            if row["mine"] >= visitor_limit:
                raise DailyLimitReached(f"You have used today's free limit of {visitor_limit} {kind}. Please come back tomorrow.")
            if row["total"] >= total_limit:
                raise DailyLimitReached("This free demo has reached its limit for today. Please come back tomorrow.")
            connection.execute(
                """
                INSERT INTO daily_usage (day, visitor_id, kind, count) VALUES (%s, %s, %s, 1)
                ON CONFLICT (day, kind, visitor_id) DO UPDATE SET count = daily_usage.count + 1
                """,
                (day, visitor_id, kind),
            )
