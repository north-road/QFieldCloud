from django.apps import AppConfig
from django.utils.module_loading import autodiscover_modules


class CoreConfig(AppConfig):
    name = "qfieldcloud.core"

    def ready(self):
        from qfieldcloud.core import signals  # noqa

        # register the admin dashboard cards of every app, see `QfcAdminSite.register_card`
        autodiscover_modules("admin_dashboards.cards")
