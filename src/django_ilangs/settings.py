from pathlib import Path
from django.conf import settings


DEFAULT_EXCLUDED_PATHS = (
    "/admin/", "/api/", "/__debug__/", "/__reload__/", "/i18n/",
)


def normalize_lang(lang_code: str | None) -> str:
    if not lang_code:
        return ""
    return lang_code.strip().lower().replace("_", "-")


def get_base_language(lang_code: str | None) -> str:
    return normalize_lang(lang_code).split("-", 1)[0]


def get_source_language() -> str:
    return normalize_lang(getattr(settings, "LANGUAGE_CODE", "en"))


def get_supported_languages() -> list[str]:
    languages = getattr(settings, "LANGUAGES", [])
    return list(dict.fromkeys(
        normalize_lang(code) for code, _ in languages if normalize_lang(code)
    ))


def get_target_languages() -> list[str]:
    source = get_source_language()
    return [lang for lang in get_supported_languages() if lang != source]


def get_deepl_api_key() -> str:
    return getattr(settings, "ILANGS_DEEPL_API_KEY", "") or ""


def get_locale_dir() -> Path:
    base_dir = Path(getattr(settings, "BASE_DIR", Path.cwd()))
    custom_dir = getattr(settings, "ILANGS_LOCALE_DIR", None)
    path = Path(custom_dir) if custom_dir else Path("ilangs_locale")
    return path if path.is_absolute() else base_dir / path


def is_auto_translate_enabled() -> bool:
    return bool(getattr(settings, "ILANGS_AUTO_TRANSLATE", False))


def is_auto_collect_enabled() -> bool:
    return bool(
        getattr(settings, "DEBUG", False)
        and getattr(settings, "ILANGS_AUTO_COLLECT", False)
    )


def is_model_collection_enabled() -> bool:
    return bool(getattr(settings, "ILANGS_AUTO_COLLECT_MODELS", True))


def is_response_collection_enabled() -> bool:
    return bool(
        is_auto_collect_enabled()
        and getattr(settings, "ILANGS_AUTO_COLLECT_RESPONSES", False)
    )


def get_model_fields() -> dict[str, list[str]] | None:
    return getattr(settings, "ILANGS_MODEL_FIELDS", None)


def get_configured_models() -> list[str] | None:
    return getattr(settings, "ILANGS_MODELS", None)


def get_model_source_language() -> str:
    return normalize_lang(
        getattr(settings, "ILANGS_MODEL_SOURCE_LANGUAGE", "auto")
    ) or "auto"


def get_excluded_paths() -> tuple[str, ...]:
    return tuple(getattr(settings, "ILANGS_EXCLUDED_PATHS", DEFAULT_EXCLUDED_PATHS))


def get_python_dirs() -> list[Path]:
    base_dir = Path(getattr(settings, "BASE_DIR", Path.cwd()))
    return [
        base_dir / Path(directory)
        for directory in getattr(settings, "ILANGS_PYTHON_DIRS", [])
    ]


def prefer_language_cookie() -> bool:
    return bool(getattr(settings, "ILANGS_PREFER_LANGUAGE_COOKIE", True))