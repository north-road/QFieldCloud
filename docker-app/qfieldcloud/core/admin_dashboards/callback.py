from typing import Any

from django.http import HttpRequest

from qfieldcloud.core.admin import qfc_admin_site
from qfieldcloud.core.admin_dashboards.utils import get_period, get_period_context


def admin_dashboard_callback(
    request: HttpRequest, context: dict[str, Any]
) -> dict[str, Any]:
    """Adds the period picker and the registered cards to the admin index context.

    Unfold calls this callback through `UNFOLD["DASHBOARD_CALLBACK"]`.
    """
    period = get_period(request.GET)

    context.update(get_period_context(period))
    context["dashboard_cards"] = qfc_admin_site.card_registry.get_cards(period)

    return context
