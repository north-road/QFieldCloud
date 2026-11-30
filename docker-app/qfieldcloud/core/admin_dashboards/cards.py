# Imports every card module, so their `@qfc_admin_site.register_card` decorators run.
# `CoreConfig.ready` imports this module with `autodiscover_modules("admin_dashboards.cards")`.
from qfieldcloud.core.admin_dashboards import active_users  # noqa: F401
