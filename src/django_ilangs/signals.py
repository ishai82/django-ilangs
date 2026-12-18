import threading
from pathlib import Path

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

# Apps internes de Django à ne jamais scanner
IGNORED_APP_PREFIXES = (
    "django.",
    "django_ilangs",
)

# Types de champs texte à extraire (on ignore URLField, EmailField, SlugField, etc.)
TEXT_FIELD_TYPES = (models.CharField, models.TextField)
EXCLUDED_FIELD_TYPES = (
    models.EmailField,
    models.URLField,
    models.SlugField,
    models.FilePathField,
    models.UUIDField,
)


def _is_local_model(sender: type[models.Model]) -> bool:
    """Vérifie que le modèle appartient à une app locale du projet (et non à un package tiers)."""
    app_config = sender._meta.app_config
    if not app_config:
        return False

    app_name = app_config.name
    if app_name.startswith(IGNORED_APP_PREFIXES):
        return False

    # Si l'utilisateur définit ILANGS_MODELS = ["main.Blog"], on respecte strictement sa liste
    tracked_models = getattr(settings, "ILANGS_MODELS", None)
    if tracked_models is not None:
        return sender._meta.label in tracked_models

    # Sinon, on vérifie que le dossier de l'app est bien dans BASE_DIR
    base_dir = Path(getattr(settings, "BASE_DIR", "")).resolve()
    app_path = Path(app_config.path).resolve()
    try:
        app_path.relative_to(base_dir)
        return True
    except ValueError:
        return False


def _extract_model_texts(instance: models.Model) -> set[str]:
    """Extrait tous les textes traduisibles des champs CharField / TextField d'une instance."""
    texts: set[str] = set()

    for field in instance._meta.concrete_fields:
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
    """Traduit les clés encore vides via DeepL pour chaque langue cible et met à jour les JSON."""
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
    """
    Signal post_save : dès qu'un objet est créé ou modifié (formulaire, admin, script...),
    extrait ses textes traduisibles, les ajoute dans les JSON des langues cibles et,
    si ILANGS_AUTO_TRANSLATE=True, lance la traduction DeepL en arrière-plan.
    """
    auto_collect = is_auto_collect_enabled()
    auto_translate = is_auto_translate_enabled()

    if not auto_collect and not auto_translate:
        return

    if not getattr(settings, "ILANGS_AUTO_COLLECT_MODELS", True):
        return

    if not _is_local_model(sender):
        return

    extracted = _extract_model_texts(instance)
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
    """Connecte le signal post_save global (sans doublon)."""
    post_save.connect(
        collect_instance_texts,
        dispatch_uid="django_ilangs_collect_instance_texts",
    )