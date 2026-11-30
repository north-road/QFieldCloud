from datetime import datetime
from typing import TypedDict

from django.db.models import Count, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django_stubs_ext import StrOrPromise

from qfieldcloud.authentication.models import AuthToken
from qfieldcloud.core.admin import qfc_admin_site
from qfieldcloud.core.admin_dashboards.base import StatBreakdownCard, StatCard
from qfieldcloud.core.models import Person, User


class ActiveUsersStats(TypedDict):
    """The stats shared by the active users cards.

    Attributes:
        total_active_users: the distinct active users
        web_login_count: the distinct active users that logged in on the web
        client_type_counts: the distinct active users per token client type, a user may count in several client types
        project_active_count: the distinct active users that also pushed a delta or triggered a job
        computed_at: when the stats were computed
    """

    total_active_users: int
    web_login_count: int
    client_type_counts: dict[str, int]
    project_active_count: int
    computed_at: datetime


@qfc_admin_site.register_card
class ActiveUsersCard(StatCard[ActiveUsersStats]):
    """The number of users who have used a QFieldCloud client in a given period."""

    name = "active_users"
    title = _("Active users")
    hint = _("Users who have used a QFieldCloud client.")

    def compute_stats(self) -> ActiveUsersStats:
        """Counts the active users of a given period, ignoring the cache."""
        now = timezone.now()
        period_start = now - self.period_duration

        active_tokens_qs = AuthToken.objects.filter(
            last_used_at__gte=period_start,
            client_type__in=AuthToken.INTERACTIVE_CLIENT_TYPES,
            user__type=User.Type.PERSON,
            user__is_active=True,
        )

        persons_qs = Person.objects.filter(
            is_active=True,
        )

        signed_in_persons_qs = persons_qs.filter(
            Q(last_login__gte=period_start)
            | Q(pk__in=active_tokens_qs.values("user_id"))
        )
        total_active_users = signed_in_persons_qs.count()

        project_active_count = signed_in_persons_qs.active(period_start, now).count()

        # web logins only set `User.last_login` and never touch an `AuthToken`, so they need to be counted separately
        web_login_count = persons_qs.filter(last_login__gte=period_start).count()

        client_type_counts: dict[str, int] = {}
        for client_type in AuthToken.INTERACTIVE_CLIENT_TYPES:
            client_type_counts[client_type.value] = 0

        client_type_rows = (
            active_tokens_qs.order_by()
            .values("client_type")
            .annotate(users_count=Count("user_id", distinct=True))
        )
        for row in client_type_rows:
            client_type_counts[row["client_type"]] = row["users_count"]

        return {
            "total_active_users": total_active_users,
            "web_login_count": web_login_count,
            "client_type_counts": client_type_counts,
            "project_active_count": project_active_count,
            "computed_at": now,
        }

    @property
    def value(self) -> int:
        return self.stats["total_active_users"]


class ActiveUsersByClientTypeCard(ActiveUsersCard, StatBreakdownCard[ActiveUsersStats]):
    """The active users of a given period, split by different client types."""

    hint = _(
        "Users who have used a QFieldCloud client. "
        "The total counts each user once, and a user using several clients shows up in multiple rows below. "
        "Worked on projects counts the users who also have pushed a delta or triggered a job."
    )

    @property
    def subvalue_count(self) -> int:
        return self.stats["project_active_count"]

    @property
    def subvalue_text(self) -> str:
        return _("worked on projects ({percent}%)").format(
            percent=self.get_percent(self.stats["project_active_count"])
        )

    def get_counts_by_label(self) -> list[tuple[StrOrPromise, int]]:
        # The web logins come first, as they are counted separately.
        counts_by_label: list[tuple[StrOrPromise, int]] = [
            (_("Web login"), self.stats["web_login_count"]),
        ]
        # Then add the counts for each interactive client type.
        for client_type in AuthToken.INTERACTIVE_CLIENT_TYPES:
            count = self.stats["client_type_counts"].get(client_type.value, 0)
            counts_by_label.append((client_type.label, count))

        return counts_by_label
