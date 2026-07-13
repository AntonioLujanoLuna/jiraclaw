from datetime import UTC, datetime

import pytest
from agent_api.watch_routes import _next_run, _updates_query


def test_next_run_uses_requested_weekday_and_local_time() -> None:
    now = datetime(2026, 7, 13, 8, 30, tzinfo=UTC)  # Monday, 10:30 in Madrid.

    assert _next_run(now, "Europe/Madrid", weekday=0, hour=9, minute=0) == datetime(
        2026, 7, 20, 7, 0, tzinfo=UTC
    )


def test_next_run_rejects_unknown_timezone() -> None:
    with pytest.raises(ValueError, match="Invalid IANA timezone"):
        _next_run(datetime.now(UTC), "not/a-timezone", weekday=0, hour=9, minute=0)


def test_updates_query_keeps_order_by_at_the_end() -> None:
    since = datetime(2026, 7, 6, 7, 0, tzinfo=UTC)

    assert _updates_query("project = DEMO ORDER BY updated DESC", since) == (
        '(project = DEMO) AND updated >= "2026/07/06 07:00" ORDER BY updated DESC'
    )
