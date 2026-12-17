from pathlib import Path
from django.conf import settings


def get_source_language() -> str:
    """Retourne la langue par defaut definie dans Django (ex: 'fr')."""
    return getattr(settings, "LANGUAGE_CODE", "en")


def get_target_languages() -> list[str]:
    """
    Retourne les codes des langues cibles définies dans settings.LANGUAGES,
    en excluant la langue source.
    """
    source = get_source_language()
    languages = getattr(settings, "LANGUAGES", [])
    return [code for code, _ in languages if code != source]


def get_locale_dir() -> Path:
    """
    Retourne le dossier où sont stockés les fichiers JSON de traduction.
    Par défaut : <BASE_DIR>/ilangs_locale
    """
    custom_dir = getattr(settings, "ILANGS_LOCALE_DIR", None)
    if custom_dir:
        return Path(custom_dir)

    base_dir = getattr(settings, "BASE_DIR", Path.cwd())
    return Path(base_dir) / "ilangs_locale"