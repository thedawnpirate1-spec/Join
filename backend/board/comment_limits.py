"""Rolling budgets for one author's new comments across all boards."""
from collections.abc import Iterable
from datetime import datetime, timedelta
from math import ceil

WINDOW = timedelta(seconds=60)
POST_LIMIT = 20
DELIVERY_LIMIT = 200
MENTION_LIMIT = 100


def retry_seconds(history: Iterable[tuple[datetime, int]], recipients: int, now: datetime) -> int:
    """Return zero if a validated new post fits, otherwise seconds until it fits."""
    if not 0 <= recipients <= MENTION_LIMIT:
        raise ValueError("Invalid recipient count")
    active = sorted((at, count) for at, count in history if at > now - WINDOW)
    deliveries = sum(count for _, count in active) + recipients
    wait = 0
    for index, (at, count) in enumerate(active):
        if len(active) - index < POST_LIMIT and deliveries <= DELIVERY_LIMIT:
            break
        deliveries -= count
        wait = ceil((at + WINDOW - now).total_seconds())
    return wait
