from abc import ABC, abstractmethod
from collections.abc import Mapping
from functools import cached_property
from operator import attrgetter
from typing import Any, Generic, TypeVar

from django.core.cache import cache
from django.http import HttpRequest
from django_stubs_ext import StrOrPromise

from qfieldcloud.core.admin_dashboards.utils import (
    DASHBOARD_PERIODS,
    get_or_compute_cached,
    get_period,
    get_period_context,
)

StatsT = TypeVar("StatsT", bound=Mapping[str, object])
CardT = TypeVar("CardT", bound="BaseCard[Any]")


class BaseCard(ABC, Generic[StatsT]):
    """Base class for a card on the admin dashboard.

    It handles what every card shares and caches it under the card's `name`.

    Attributes:
        name: identifies the card in the registry and in the cache key of its stats
        template: the template rendering the card
        title: the title at the top of the card
        hint: the text shown when hovering the info icon
        order: the position on the dashboard, lowest first
        cache_version: bump it whenever the shape of the stats changes, so stale cached stats are ignored
        period: the key of the picked period in `DASHBOARD_PERIODS`
        period_duration: how far back from now the picked period goes
    """

    name: str
    template: str
    title: StrOrPromise
    hint: StrOrPromise
    order = 0
    cache_version = 1

    def __init__(self, period: str) -> None:
        self.period = period
        self.period_duration = DASHBOARD_PERIODS[period]["duration"]

    @classmethod
    def get_cache_key(cls, period: str) -> str:
        """Returns the cache key of the stats of the card for a given `period`."""
        return f"admin:dashboard:{cls.name}:{period}:v{cls.cache_version}"

    @abstractmethod
    def compute_stats(self) -> StatsT:
        """Computes the stats of the card from the database, ignoring the cache."""

    @cached_property
    def stats(self) -> StatsT:
        """Returns the stats of the card, from the cache, or computes them if not cached."""
        return get_or_compute_cached(
            self.get_cache_key(self.period), self.compute_stats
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
        cache_keys = []

        for card_class in self._card_classes.values():
            for period in DASHBOARD_PERIODS:
                cache_keys.append(card_class.get_cache_key(period))

        cache.delete_many(cache_keys)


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
