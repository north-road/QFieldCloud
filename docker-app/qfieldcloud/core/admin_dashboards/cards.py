# Imports every card module, so their `@qfc_admin_site.register_card` decorators run.
# `CoreConfig.ready` imports this module with `autodiscover_modules("admin_dashboards.cards")`.
from qfieldcloud.core.admin_dashboards import (  # noqa: F401
    active_users,
    new_jobs,
    new_projects,
    storage_sizes,
)
