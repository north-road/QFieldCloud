from typing import Any

from django.http import HttpRequest

from qfieldcloud.core.admin_dashboards import active_users
from qfieldcloud.core.admin_dashboards.utils import get_period, get_period_context


def admin_dashboard_callback(
    request: HttpRequest, context: dict[str, Any]
) -> dict[str, Any]:
    """Adds the dashboard sections to the admin index context. Unfold calls this callback through `UNFOLD["DASHBOARD_CALLBACK"]`.

    A section lists its `cards` in display order. A card is a dict whose `template` key names the template that renders it.
    To add a card, call its function in a section below. If the card is cached, also add its cache key to `CARD_CACHE_KEYS` in `admin_dashboards/__init__.py`.
    """
    period = get_period(request.GET)

    context.update(get_period_context(period))
    context.update(
        {
            "dashboard_sections": [
                {
                    "cards": [
                        active_users.get_active_users_card(period),
                    ],
                },
            ],
        }
    )

    return context
