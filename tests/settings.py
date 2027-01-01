from pathlib import Path

import django
from django.conf import settings

if not settings.configured:
    settings.configure(
        INSTALLED_APPS=["django_ilangs"],
        LANGUAGES=[("fr", "Français"), ("en", "English")],
        LANGUAGE_CODE="fr",
        ILANGS_DEEPL_API_KEY="",
    )
    django.setup()


BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "django-ilangs-test-secret-key"

DEBUG = True

ALLOWED_HOSTS = ["testserver", "localhost"]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django_ilangs",
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    },
}

LANGUAGE_CODE = "fr"

LANGUAGES = [
    ("fr", "Français"),
    ("en", "English"),
    ("de", "Deutsch"),
    ("es", "Español"),
    ("he", "עברית"),
]

LANGUAGE_COOKIE_NAME = "django_language"

TIME_ZONE = "Africa/Abidjan"

USE_I18N = True

USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

ILANGS_LOCALE_DIR = BASE_DIR / "tests" / "locale"

ILANGS_DEEPL_API_KEY = ""

ILANGS_AUTO_COLLECT = False

ILANGS_AUTO_TRANSLATE = False

ILANGS_AUTO_COLLECT_MODELS = False

ILANGS_AUTO_COLLECT_RESPONSES = False

ILANGS_MODEL_SOURCE_LANGUAGE = "auto"

ILANGS_PREFER_LANGUAGE_COOKIE = True

ILANGS_MODEL_FIELDS = {}

ILANGS_EXCLUDED_PATHS = (
    "/admin/",
    "/api/",
    "/__debug__/",
    "/__reload__/",
    "/i18n/",
)