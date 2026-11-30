from django.core.cache import cache

from qfieldcloud.core.admin_dashboards import active_users
from qfieldcloud.core.admin_dashboards.utils import DASHBOARD_PERIODS

# The cache key of every cached card, cleared together by the dashboard refresh button.
# A `{period}` in a key is filled in with every period label, a key without it is the same for all periods.
CARD_CACHE_KEYS = (active_users.ACTIVE_USERS_STATS_CACHE_KEY,)


def clear_admin_dashboards_cache() -> None:
    """Removes the cached stats of every card and period, so the next dashboard view recomputes them."""
    # a set, as a key without `{period}` is the same for every period
    cache_keys = set()

    for cache_key in CARD_CACHE_KEYS:
        for period in DASHBOARD_PERIODS:
            cache_keys.add(cache_key.format(period=period))

    cache.delete_many(list(cache_keys))
