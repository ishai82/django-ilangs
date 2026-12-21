import threading
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.db import models
from django.db.models.signals import post_save

from django_ilangs.parser import is_translatable, normalize_text
from django_ilangs.settings import (
    get_target_languages,
    is_auto_collect_enabled,
    is_auto_translate_enabled,
)
from django_ilangs.storage import load_translations, merge_new_keys, save_translations
from django_ilangs.translator import translate_texts

IGNORED_APP_PREFIXES = (
    "django.",
    "django_ilangs",
)

TEXT_FIELD_TYPES = (models.CharField, models.TextField)
EXCLUDED_FIELD_TYPES = (
    models.EmailField,
    models.URLField,
    models.SlugField,
    models.FilePathField,
    models.UUIDField,
)


def _get_model_fields_config() -> dict[str, list[str]] | None:
    """
    Si défini dans settings.py :
        ILANGS_MODEL_FIELDS = {
            "core.Service": ["name", "content"],
        }
    """
    return getattr(settings, "ILANGS_MODEL_FIELDS", None)


def is_local_model(sender: type[models.Model]) -> bool:
    """Vérifie si le modèle doit être collecté/traduit."""
    app_config = sender._meta.app_config
    if not app_config:
        return False

    if app_config.name.startswith(IGNORED_APP_PREFIXES):
        return False

    model_fields_cfg = _get_model_fields_config()
    if model_fields_cfg is not None:
        return sender._meta.label in model_fields_cfg

    tracked_models = getattr(settings, "ILANGS_MODELS", None)
    if tracked_models is not None:
        return sender._meta.label in tracked_models

    base_dir = Path(getattr(settings, "BASE_DIR", "")).resolve()
    app_path = Path(app_config.path).resolve()
    try:
        app_path.relative_to(base_dir)
        return True
    except ValueError:
        return False


def get_tracked_models() -> list[type[models.Model]]:
    """Retourne tous les modèles Django à scanner (utilisé par ilangs_scan)."""
    return [m for m in apps.get_models() if is_local_model(m)]


def extract_model_texts(instance: models.Model) -> set[str]:
    """Extrait les textes traduisibles d'une instance selon ILANGS_MODEL_FIELDS ou tous les champs texte."""
    texts: set[str] = set()
    model_fields_cfg = _get_model_fields_config()
    allowed_fields = (
        set(model_fields_cfg.get(instance._meta.label, []))
        if model_fields_cfg is not None
        else None
    )

    for field in instance._meta.concrete_fields:
        if allowed_fields is not None and field.name not in allowed_fields:
            continue

        if not isinstance(field, TEXT_FIELD_TYPES) or isinstance(
            field, EXCLUDED_FIELD_TYPES
        ):
            continue

        value = getattr(instance, field.name, None)
        if not isinstance(value, str):
            continue

        cleaned = normalize_text(value)
        if cleaned and is_translatable(cleaned):
            texts.add(cleaned)

    return texts


def _auto_translate_in_background(texts: set[str], target_langs: list[str]) -> None:
    for lang in target_langs:
        existing = load_translations(lang, use_cache=False)
        missing = [t for t in texts if not existing.get(t)]
        if not missing:
            continue

        translated_map = translate_texts(missing, lang)
        if not translated_map:
            continue

        current = load_translations(lang, use_cache=False)
        updated = False
        for src, translated in translated_map.items():
            if not current.get(src):
                current[src] = translated
                updated = True

        if updated:
            save_translations(lang, current)


def collect_instance_texts(sender, instance, **kwargs) -> None:
    auto_collect = is_auto_collect_enabled()
    auto_translate = is_auto_translate_enabled()

    if not auto_collect and not auto_translate:
        return

    if not getattr(settings, "ILANGS_AUTO_COLLECT_MODELS", True):
        return

    if not is_local_model(sender):
        return

    extracted = extract_model_texts(instance)
    if not extracted:
        return

    target_langs = list(get_target_languages())
    if not target_langs:
        return

    for lang in target_langs:
        merge_new_keys(lang, extracted)

    if auto_translate:
        thread = threading.Thread(
            target=_auto_translate_in_background,
            args=(set(extracted), target_langs),
            daemon=True,
        )
        thread.start()


def connect_signals() -> None:
    post_save.connect(
        collect_instance_texts,
        dispatch_uid="django_ilangs_collect_instance_texts",
    )