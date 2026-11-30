from django.utils.translation import gettext_lazy as _

from qfieldcloud.core.admin import qfc_admin_site
from qfieldcloud.core.admin_dashboards.base import BarChartCard, BarChartSeries
from qfieldcloud.project.models import Project


@qfc_admin_site.register_card
class NewProjectsCard(BarChartCard):
    """The projects created in the period, deleted projects are not counted."""

    name = "new_projects"
    title = _("New projects")
    hint = _(
        "Projects created in a given period of time. Deleted projects are not counted."
    )
    order = 1
    columns = 2
    rows = 2

    def get_series(self) -> list[BarChartSeries]:
        return [
            {
                "key": "new_projects",
                "label": _("New projects"),
                "queryset": Project.objects.all(),
                "color": "var(--color-primary-600)",
            },
        ]
