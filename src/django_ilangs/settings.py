from pathlib import Path
from django.conf import settings


def is_auto_translate_enabled() -> bool:
    """Active la traduction automatique (ex: au post_save ou via commande)."""
    return bool(getattr(settings, "ILANGS_AUTO_TRANSLATE", False))


def get_deepl_api_key() -> str:
    """Clé API DeepL configurée dans settings.ILANGS_DEEPL_API_KEY."""
    return getattr(settings, "ILANGS_DEEPL_API_KEY", "") or ""

def normalize_lang(lang_code: str | None) -> str:
    """Normalise un code langue Django (ex: 'en-us' -> 'en', 'fr_FR' -> 'fr')."""
    if not lang_code:
        return ""
    return lang_code.lower().replace("_", "-").split("-", 1)[0]


def get_source_language() -> str:
    """Retourne la langue par défaut normalisée définie dans Django (ex: 'fr', 'en')."""
    raw = getattr(settings, "LANGUAGE_CODE", "en")
    return normalize_lang(raw)


def get_target_languages() -> list[str]:
    """
    Retourne les codes des langues cibles définies dans settings.LANGUAGES,
    en excluant la langue source.
    """
    source = get_source_language()
    languages = getattr(settings, "LANGUAGES", [])
    return [code for code, _ in languages if normalize_lang(code) != source]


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


def is_auto_collect_enabled() -> bool:
    """
    Indique si les nouvelles chaînes rencontrées à l'affichage doivent être
    ajoutées automatiquement aux fichiers JSON (actif uniquement si DEBUG=True).
    """
    if not getattr(settings, "DEBUG", False):
        return False
    return bool(getattr(settings, "ILANGS_AUTO_COLLECT", False))