import json
from abc import ABC, abstractmethod
from collections.abc import Mapping
from datetime import datetime
from functools import cached_property
from operator import attrgetter, itemgetter
from typing import Any, Generic, TypedDict, TypeVar, cast

from constance import config
from django.core.cache import cache
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from django_stubs_ext import StrOrPromise

from qfieldcloud.core.admin_dashboards.utils import (
    DASHBOARD_PERIODS,
    BarKind,
    get_bar_chart_options,
    get_bar_heights,
    get_bar_kind,
    get_bar_labels,
    get_bar_positions,
    get_period,
    get_period_context,
)

StatsT = TypeVar("StatsT", bound=Mapping[str, object])
CardT = TypeVar("CardT", bound="BaseCard[Any]")


class DashboardCardBreakdownRow(TypedDict):
    # The name of the row.
    label: StrOrPromise
    # The number shown at the end of the row.
    count: int
    # How much of the total this row is, from 0 to 100. Also sets how wide its bar is.
    percent: int


class BaseCard(ABC, Generic[StatsT]):
    """Base class for a card on the admin dashboard.

    It handles what every card shares and caches it under the card's `name`.

    Attributes:
        name: identifies the card in the registry and in the cache key of its stats
        template: the template rendering the card
        title: the title at the top of the card
        hint: the text shown when hovering the info icon
        order: the position on the dashboard, lowest first
        columns: how many columns of the dashboard grid the card spans
        rows: how many rows of the dashboard grid the card spans
        uses_period: whether the stats depend on the period, otherwise they are computed and cached once for every period
        version: bump it whenever the shape of the stats changes, so stale cached stats are ignored
        period: the key of the picked period in `DASHBOARD_PERIODS`
        period_duration: how far back from now the picked period goes
    """

    name: str
    template: str
    title: StrOrPromise
    hint: StrOrPromise
    order = 0
    columns = 1
    rows = 1
    uses_period = True
    version = 1

    def __init__(self, period: str) -> None:
        self.period = period
        self.period_duration = DASHBOARD_PERIODS[period]["duration"]

    @classmethod
    def get_cache_key(cls, period: str) -> str:
        """Returns the cache key of the stats of the card for a given `period`."""
        if not cls.uses_period:
            return f"admin:dashboard:{cls.name}:v{cls.version}"

        return f"admin:dashboard:{cls.name}:{period}:v{cls.version}"

    @abstractmethod
    def compute_stats(self) -> StatsT:
        """Computes the stats of the card from the database, ignoring the cache."""

    @cached_property
    def stats(self) -> StatsT:
        """Returns the stats of the card from the cache, or computes them and caches them in `ADMIN_DASHBOARDS_CACHE_TTL_MINUTES`.

        A TTL of 0 disables the cache. If the cache is unreachable, the stats are computed on every call.
        """
        cache_ttl_s = config.ADMIN_DASHBOARDS_CACHE_TTL_MINUTES * 60

        # `get_or_set` returns whatever `compute_stats` returns or what was cached from it
        return cast(
            "StatsT",
            cache.get_or_set(
                self.get_cache_key(self.period), self.compute_stats, cache_ttl_s
            ),
        )


class StatCard(BaseCard[StatsT]):
    """A card showing one total as a big number, rendered by `stat.html`.

    Attributes:
        value: the big number, a property reading `self.stats`
    """

    template = "admin/dashboards/stat.html"

    @property
    @abstractmethod
    def value(self) -> int | str:
        """Returns the big number, a count or an already formatted value such as a file size."""


class StatBreakdownCard(StatCard[StatsT]):
    """A stat card with rows below the big number that split it into parts, each with a bar showing its share.

    Attributes:
        value: the big number, a count the shares of the rows are calculated from
        breakdown: the rows, built from `get_counts_by_label`
    """

    @property
    @abstractmethod
    def value(self) -> int:
        """Returns the big number, the count the shares of the rows are calculated from."""

    @abstractmethod
    def get_counts_by_label(self) -> list[tuple[StrOrPromise, int]]:
        """Returns the label and the count of each row."""

    def get_percent(self, count: int) -> int:
        """Returns the share of the `count` in the `value` in percent."""
        return round(count * 100 / max(self.value, 1))

    @property
    def breakdown(self) -> list[DashboardCardBreakdownRow]:
        """Returns the rows, without the ones with a count of 0 and sorted by count, biggest first."""
        breakdown: list[DashboardCardBreakdownRow] = []

        for label, count in self.get_counts_by_label():
            if count == 0:
                continue

            breakdown.append(
                {
                    "label": label,
                    "count": count,
                    "percent": self.get_percent(count),
                }
            )

        breakdown.sort(key=itemgetter("count"), reverse=True)

        return breakdown


class BarChartSeries(TypedDict):
    # Identifies the series in the cached stats, e.g. a job type.
    key: str
    # The name of the series in the legend and the tooltip, e.g. "Package".
    label: StrOrPromise
    # The items counted in the bars, by their `created_at`.
    queryset: QuerySet[Any]
    # The color of the bars, a CSS color or a `var(--...)` of the admin theme.
    color: str


class BarChartStats(TypedDict):
    # When each bar starts, oldest first.
    bars: list[datetime]
    # What each bar covers, an hour, a calendar day or a week.
    bar_kind: BarKind
    # The height of each bar, per series `key`.
    counts_by_series: dict[str, list[int]]
    # The sum of all bars of all series.
    total: int
    computed_at: datetime


class BarChartCard(BaseCard[BarChartStats]):
    """A card with a bar chart of the items created in the period, rendered by `bar_chart.html`.

    A bar covers an hour, a calendar day or a week, depending on how long the period is, see `get_bar_kind`.
    Several series are stacked in the same bars.

    Attributes:
        value: the total of all bars, shown as the big number
        chart_data: the `Chart.js` data as `JSON`, with the labels of the bars and a dataset per series
        chart_options: the `Chart.js` options as `JSON`, see `get_bar_chart_options`
    """

    template = "admin/dashboards/bar_chart.html"

    @abstractmethod
    def get_series(self) -> list[BarChartSeries]:
        """Returns the series of the chart, each counted in its own bars."""

    def compute_stats(self) -> BarChartStats:
        bar_kind = get_bar_kind(self.period_duration)
        bars = get_bar_positions(self.period_duration)
        counts_by_series: dict[str, list[int]] = {}
        total = 0

        for series in self.get_series():
            counts = get_bar_heights(series["queryset"], bars, bar_kind)
            counts_by_series[series["key"]] = counts
            total += sum(counts)

        return {
            "bars": bars,
            "bar_kind": bar_kind,
            "counts_by_series": counts_by_series,
            "total": total,
            "computed_at": timezone.now(),
        }

    @property
    def value(self) -> int:
        return self.stats["total"]

    @property
    def chart_data(self) -> str:
        datasets = []
        for series in self.get_series():
            datasets.append(
                {
                    "label": str(series["label"]),
                    "data": self.stats["counts_by_series"][series["key"]],
                    "backgroundColor": series["color"],
                }
            )

        # the labels are made on every view and not cached, so "Today" or "This hour" follows the current time
        labels = get_bar_labels(self.stats["bars"], self.stats["bar_kind"])

        return json.dumps({"labels": labels, "datasets": datasets})

    @property
    def chart_options(self) -> str:
        multiple_series = len(self.get_series()) > 1

        return json.dumps(get_bar_chart_options(multiple_series))


class CardRegistry:
    """The cards shown on the admin dashboard, see `QfcAdminSite.register_card`."""

    def __init__(self) -> None:
        self._card_classes: dict[str, type[BaseCard[Any]]] = {}

    def register(self, card_class: type[CardT]) -> type[CardT]:
        """Adds the card to the dashboard.

        Args:
            card_class: the card class to show on the dashboard

        Returns:
            The same `card_class`, so `register` can be used as a class decorator.
        """
        self._card_classes[card_class.name] = card_class

        return card_class

    def get_cards(self, period: str) -> list[BaseCard[Any]]:
        """Returns the cards of the dashboard for the `period`, in the order they are shown."""
        cards = []

        for card_class in sorted(self._card_classes.values(), key=attrgetter("order")):
            cards.append(card_class(period))

        return cards

    def clear_cache(self) -> None:
        """Removes the cached stats of every card and period, so the next dashboard view recomputes them."""
        # a set, as a card that does not use the period has the same key for every period
        cache_keys = set()

        for card_class in self._card_classes.values():
            for period in DASHBOARD_PERIODS:
                cache_keys.add(card_class.get_cache_key(period))

        cache.delete_many(list(cache_keys))


def get_dashboard_card_context(
    request: HttpRequest, card_class: type[BaseCard[Any]]
) -> dict[str, Any]:
    """Returns the template context of a single card and its period picker, for an admin page other than the dashboard.

    Args:
        request: the request, its `period` parameter picks the period
        card_class: the card to show.
    """
    period = get_period(request.GET)
    context = get_period_context(period)
    context["dashboard_card"] = card_class(period)

    return context
