from datetime import datetime
from typing import TypedDict

from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from qfieldcloud.core.admin import qfc_admin_site
from qfieldcloud.core.admin_dashboards.base import StatCard
from qfieldcloud.core.templatetags.filters import filesizeformat10
from qfieldcloud.project.models import Project


class StorageStats(TypedDict):
    # Size in bytes of every version of the project files, the sum of `Project.file_storage_bytes`.
    project_files_bytes: int
    computed_at: datetime


@qfc_admin_site.register_card
class StorageCard(StatCard[StorageStats]):
    """The size of every version of the project files, the same for every period."""

    name = "storage"
    title = _("Total project storage")
    hint = _(
        "The size of every version of the project files. The period does not change it."
    )
    order = 3
    uses_period = False

    def compute_stats(self) -> StorageStats:
        project_files_bytes = Project.objects.aggregate(
            total=Sum("file_storage_bytes", default=0)
        )["total"]

        return {
            "project_files_bytes": project_files_bytes,
            "computed_at": timezone.now(),
        }

    @property
    def value(self) -> str:
        return filesizeformat10(self.stats["project_files_bytes"])
