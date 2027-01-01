import json
import logging
from collections.abc import Iterable, Iterator
from threading import BoundedSemaphore, local

from django_ilangs.settings import (
    get_deepl_api_key, get_source_language,
    normalize_lang, get_base_language,
)


logger = logging.getLogger(__name__)

MAX_BATCH_SIZE = 50
MAX_BATCH_BYTES = 120 * 1024
MAX_CONCURRENT_REQUESTS = 2

_request_semaphore = BoundedSemaphore(MAX_CONCURRENT_REQUESTS)
_client_context = local()

DEEPL_TARGET_MAP: dict[str, str] = {
    "en": "EN-US",
    "en-us": "EN-US",
    "en-gb": "EN-GB",
    "pt": "PT-BR",
    "pt-br": "PT-BR",
    "pt-pt": "PT-PT",
    "zh": "ZH-HANS",
    "zh-cn": "ZH-HANS",
    "zh-sg": "ZH-HANS",
    "zh-hans": "ZH-HANS",
    "zh-tw": "ZH-HANT",
    "zh-hk": "ZH-HANT",
    "zh-mo": "ZH-HANT",
    "zh-hant": "ZH-HANT",
}

DEEPL_SOURCE_MAP: dict[str, str] = {
    "en": "EN",
    "pt": "PT",
    "zh": "ZH",
}


def _to_deepl_source(lang: str) -> str:
    base = get_base_language(lang)
    return DEEPL_SOURCE_MAP.get(base, base.upper())


def _to_deepl_target(lang: str) -> str:
    normalized = normalize_lang(lang)
    base = get_base_language(normalized)
    return DEEPL_TARGET_MAP.get(
        normalized, DEEPL_TARGET_MAP.get(base, base.upper())
    )


def _resolve_source_language(source_lang: str | None) -> str | None:
    normalized = normalize_lang(source_lang or get_source_language())
    return None if normalized == "auto" else _to_deepl_source(normalized)


def _get_translator():
    api_key = get_deepl_api_key()

    if not api_key:
        logger.warning("django-ilangs: ILANGS_DEEPL_API_KEY non configurée.")
        return None

    cached_client = getattr(_client_context, "client", None)
    cached_key = getattr(_client_context, "api_key", None)

    if cached_client is not None and cached_key == api_key:
        return cached_client

    try:
        import deepl
    except ImportError:
        logger.warning(
            "django-ilangs: le package 'deepl' n'est pas installé "
            "(pip install django-ilangs[deepl])."
        )
        return None

    client_cls = (
        getattr(deepl, "DeepLClient", None)
        or getattr(deepl, "Translator", None)
    )

    if client_cls is None:
        logger.warning("django-ilangs: aucune classe client DeepL trouvée.")
        return None

    try:
        client = client_cls(api_key)
    except Exception as exc:
        logger.warning(
            "django-ilangs: impossible d'initialiser DeepL (%s).",
            type(exc).__name__,
        )
        return None

    _client_context.client = client
    _client_context.api_key = api_key
    return client


def clear_client_cache() -> None:
    _client_context.__dict__.clear()


def _prepare_texts(texts: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(
        text for text in texts if isinstance(text, str) and text.strip()
    ))


def _estimate_text_size(text: str) -> int:
    return len(json.dumps(text, ensure_ascii=True).encode("utf-8")) + 1


def _iter_batches(texts: Iterable[str]) -> Iterator[list[str]]:
    batch: list[str] = []
    batch_size = 0

    for text in texts:
        text_size = _estimate_text_size(text)

        if text_size > MAX_BATCH_BYTES:
            logger.warning(
                "django-ilangs: texte trop volumineux ignoré (%d octets estimés).",
                text_size,
            )
            continue

        if batch and (
            len(batch) >= MAX_BATCH_SIZE
            or batch_size + text_size > MAX_BATCH_BYTES
        ):
            yield batch
            batch = []
            batch_size = 0

        batch.append(text)
        batch_size += text_size

    if batch:
        yield batch


def _translate_batch(
    translator, batch: list[str], source: str | None, target: str,
) -> dict[str, str]:
    options = {
        "target_lang": target,
        "preserve_formatting": True,
    }

    if source is not None:
        options["source_lang"] = source

    with _request_semaphore:
        results = translator.translate_text(batch, **options)

    if not isinstance(results, list):
        results = [results]

    if len(results) != len(batch):
        logger.warning(
            "django-ilangs: réponse DeepL incomplète "
            "(%d textes envoyés, %d résultats reçus).",
            len(batch), len(results),
        )
        return {}

    translations: dict[str, str] = {}

    for original, result in zip(batch, results):
        translated = getattr(result, "text", None)

        if isinstance(translated, str) and translated.strip():
            translations[original] = translated

    return translations


def _is_fatal_error(exc: Exception) -> bool:
    return type(exc).__name__ in {
        "AuthorizationException",
        "QuotaExceededException",
        "ValueError",
    }


def translate_texts(
    texts: Iterable[str],
    target_lang: str,
    source_lang: str | None = None,
) -> dict[str, str]:
    unique_texts = _prepare_texts(texts)

    if not unique_texts:
        return {}

    normalized_target = normalize_lang(target_lang)

    if not normalized_target or normalized_target == "auto":
        logger.warning("django-ilangs: langue cible invalide.")
        return {}

    normalized_source = normalize_lang(
        source_lang or get_source_language()
    )
    source = _resolve_source_language(normalized_source)
    target = _to_deepl_target(normalized_target)

    if normalized_source != "auto":
        if get_base_language(normalized_source) == get_base_language(normalized_target):
            return {text: text for text in unique_texts}

    translator = _get_translator()

    if translator is None:
        return {}

    translations: dict[str, str] = {}

    for batch in _iter_batches(unique_texts):
        try:
            translations.update(
                _translate_batch(translator, batch, source, target)
            )
        except Exception as exc:
            logger.warning(
                "django-ilangs: échec de traduction DeepL "
                "(%s -> %s, %d textes): %s",
                source or "AUTO", target, len(batch), type(exc).__name__,
            )

            if _is_fatal_error(exc):
                break

    return translations


def translate_text(
    text: str,
    target_lang: str,
    source_lang: str | None = None,
) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return None

    return translate_texts(
        [text], target_lang, source_lang=source_lang,
    ).get(text)