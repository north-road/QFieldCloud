from django.utils.translation import gettext_lazy as _

from qfieldcloud.core.admin import qfc_admin_site
from qfieldcloud.core.admin_dashboards.base import BarChartCard, BarChartSeries
from qfieldcloud.core.models import Job

# Pre assign color for each job type, the colors are defined in `qfc_admin.css`
JOB_TYPE_COLORS = (
    (Job.Type.PACKAGE, "var(--qfc-chart-series-1)"),
    (Job.Type.DELTA_APPLY, "var(--qfc-chart-series-2)"),
    (Job.Type.PROCESS_PROJECTFILE, "var(--qfc-chart-series-3)"),
    (Job.Type.CREATE_PROJECT, "var(--qfc-chart-series-4)"),
)


@qfc_admin_site.register_card
class NewJobsCard(BarChartCard):
    """The jobs created in the period, stacked per job type."""

    name = "new_jobs"
    title = _("Jobs")
    hint = _("Jobs created in a given period of time, per job type.")
    order = 2
    columns = 2
    rows = 2

    def get_series(self) -> list[BarChartSeries]:
        series: list[BarChartSeries] = []

        for job_type, color in JOB_TYPE_COLORS:
            series.append(
                {
                    "key": job_type.value,
                    "label": job_type.label,
                    "queryset": Job.objects.filter(type=job_type),
                    "color": color,
                }
            )

        return series
