from django.apps import AppConfig


class DjangoILangsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "django_ilangs"

    def ready(self) -> None:
        from django_ilangs.signals import connect_signals

        connect_signals()