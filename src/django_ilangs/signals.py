import logging
from concurrent.futures import ThreadPoolExecutor

from django.apps import apps
from django.db import models, transaction
from django.db.models.signals import post_save

from django_ilangs.parser import is_translatable
from django_ilangs.settings import (
    get_target_languages, is_auto_collect_enabled,
    is_auto_translate_enabled, get_model_fields,
    get_configured_models, get_model_source_language,
    is_model_collection_enabled,
)
from django_ilangs.storage import (
    load_translations, merge_new_keys, merge_translations,
)
from django_ilangs.translator import translate_texts


logger = logging.getLogger(__name__)

IGNORED_APP_PREFIXES = ("django.", "django_ilangs")

TEXT_FIELD_TYPES = (models.CharField, models.TextField)

EXCLUDED_FIELD_TYPES = (
    models.EmailField, models.URLField, models.SlugField,
    models.FilePathField, models.UUIDField,
)

SENSITIVE_FIELD_NAMES = frozenset({
    "password", "username", "email", "phone", "phone_number",
    "contact", "token", "access_token", "refresh_token",
    "api_key", "secret", "secret_key", "private_key",
    "first_name", "last_name", "address", "pin", "otp",
})

MAX_TRANSLATION_WORKERS = 2

_executor = ThreadPoolExecutor(
    max_workers=MAX_TRANSLATION_WORKERS,
    thread_name_prefix="django-ilangs",
)


def is_local_model(sender: type[models.Model]) -> bool:
    app_config = sender._meta.app_config

    if not app_config or app_config.name.startswith(IGNORED_APP_PREFIXES):
        return False

    if sender._meta.swapped:
        return False

    model_fields_cfg = get_model_fields()

    if model_fields_cfg is not None:
        return sender._meta.label in model_fields_cfg

    tracked_models = get_configured_models()

    if tracked_models is not None:
        return sender._meta.label in tracked_models

    return False


def get_tracked_models() -> list[type[models.Model]]:
    return [model for model in apps.get_models() if is_local_model(model)]


def _is_sensitive_field(field: models.Field) -> bool:
    return field.name.lower() in SENSITIVE_FIELD_NAMES


def _is_translatable_field(field: models.Field) -> bool:
    return (
        isinstance(field, TEXT_FIELD_TYPES)
        and not isinstance(field, EXCLUDED_FIELD_TYPES)
        and not _is_sensitive_field(field)
        and not field.primary_key
        and not field.choices
    )


def extract_model_texts(
    instance: models.Model,
    update_fields: set[str] | frozenset[str] | None = None,
) -> set[str]:
    texts: set[str] = set()

    if not is_local_model(type(instance)):
        return texts

    model_fields_cfg = get_model_fields()
    allowed_fields = (
        set(model_fields_cfg.get(instance._meta.label, []))
        if model_fields_cfg is not None else None
    )
    deferred_fields = instance.get_deferred_fields()

    for field in instance._meta.concrete_fields:
        if allowed_fields is not None and field.name not in allowed_fields:
            continue

        if update_fields is not None:
            if field.name not in update_fields and field.attname not in update_fields:
                continue

        if field.attname in deferred_fields or not _is_translatable_field(field):
            continue

        value = getattr(instance, field.attname, None)

        if isinstance(value, str) and value.strip() and is_translatable(value):
            texts.add(value)

    return texts


def _auto_translate_in_background(
    texts: set[str],
    target_langs: list[str],
    source_lang: str | None = None,
) -> None:
    for lang in target_langs:
        try:
            existing = load_translations(lang, use_cache=False)
            missing = sorted(
                text for text in texts if not existing.get(text, "").strip()
            )

            if not missing:
                continue

            translated_map = translate_texts(
                missing, target_lang=lang, source_lang=source_lang,
            )

            if not translated_map:
                continue

            _, updated = merge_translations(
                lang, translated_map, overwrite=False,
            )

            if updated:
                logger.debug(
                    "django-ilangs: %d traduction(s) enregistrée(s) pour %s.",
                    updated, lang,
                )

        except Exception as exc:
            logger.error(
                "django-ilangs: échec du traitement des traductions pour %s (%s).",
                lang, type(exc).__name__,
            )


def _submit_translation_task(
    texts: set[str],
    target_langs: list[str],
    source_lang: str | None,
) -> None:
    try:
        _executor.submit(
            _auto_translate_in_background, texts, target_langs, source_lang,
        )
    except RuntimeError as exc:
        logger.warning(
            "django-ilangs: impossible de soumettre la tâche de traduction (%s).",
            type(exc).__name__,
        )


def _process_instance_texts(
    texts: set[str],
    target_langs: list[str],
    auto_translate: bool,
    source_lang: str | None,
) -> None:
    collected_languages: list[str] = []

    for lang in target_langs:
        try:
            merge_new_keys(lang, texts)
            collected_languages.append(lang)
        except Exception as exc:
            logger.error(
                "django-ilangs: échec de la collecte pour %s (%s).",
                lang, type(exc).__name__,
            )

    if auto_translate and collected_languages:
        _submit_translation_task(texts, collected_languages, source_lang)


def collect_instance_texts(sender, instance, **kwargs) -> None:
    if kwargs.get("raw", False):
        return

    auto_collect = is_auto_collect_enabled()
    auto_translate = is_auto_translate_enabled()

    if not auto_collect and not auto_translate:
        return

    if not is_model_collection_enabled() or not is_local_model(sender):
        return

    extracted = extract_model_texts(
        instance, update_fields=kwargs.get("update_fields"),
    )

    if not extracted:
        return

    target_langs = list(dict.fromkeys(get_target_languages()))

    if not target_langs:
        return

    source_lang = get_model_source_language()
    using = kwargs.get("using") or instance._state.db

    transaction.on_commit(
        lambda: _process_instance_texts(
            extracted, target_langs, auto_translate, source_lang,
        ),
        using=using,
    )


def connect_signals() -> None:
    post_save.connect(
        collect_instance_texts,
        dispatch_uid="django_ilangs_collect_instance_texts",
        weak=False,
    )