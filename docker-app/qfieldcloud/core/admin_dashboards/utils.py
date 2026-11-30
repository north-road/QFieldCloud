from datetime import timedelta
from typing import Any, TypedDict

from django.http import QueryDict
from django.utils.translation import gettext_lazy as _
from django_stubs_ext import StrOrPromise


class DashboardPeriod(TypedDict):
    """A period of the dashboard period picker.

    Attributes:
        title: the name shown in the period picker, e.g. "Last 30 days"
        duration: how far back from now the period goes
    """

    title: StrOrPromise
    duration: timedelta


# The periods an admin can pick for the dashboard, each counted back from now.
# The key is used in the `period` parameter and in the cache keys of the cards.
DASHBOARD_PERIODS: dict[str, DashboardPeriod] = {
    "24h": {"title": _("Last 24 hours"), "duration": timedelta(hours=24)},
    "7d": {"title": _("Last 7 days"), "duration": timedelta(days=7)},
    "30d": {"title": _("Last 30 days"), "duration": timedelta(days=30)},
    "90d": {"title": _("Last 90 days"), "duration": timedelta(days=90)},
    "1y": {"title": _("Last year"), "duration": timedelta(days=365)},
}
DEFAULT_DASHBOARD_PERIOD = "30d"


def get_period(query_dict: QueryDict) -> str:
    """Returns the period of the `period` parameter, such as `30d`, or the default period when it is missing or unknown."""
    period = query_dict.get("period", "")

    if period in DASHBOARD_PERIODS:
        return period

    return DEFAULT_DASHBOARD_PERIOD


def get_period_context(period: str) -> dict[str, Any]:
    """Returns the template context of the period picker."""
    return {
        "dashboard_period": period,
        "dashboard_period_title": DASHBOARD_PERIODS[period]["title"],
        "dashboard_periods": DASHBOARD_PERIODS,
    }
