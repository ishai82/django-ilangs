import logging
from collections.abc import Iterable

from django_ilangs.settings import get_deepl_api_key, get_source_language, normalize_lang

logger = logging.getLogger(__name__)

# Mapping entre codes ISO Django et codes cibles attendus par l'API DeepL
DEEPL_TARGET_MAP: dict[str, str] = {
    "en": "EN-US",
    "pt": "PT-BR",
    "zh": "ZH-HANS",
}

DEEPL_SOURCE_MAP: dict[str, str] = {
    "en": "EN",
    "pt": "PT",
    "zh": "ZH",
}


def _to_deepl_source(lang_code: str) -> str:
    code = normalize_lang(lang_code)
    return DEEPL_SOURCE_MAP.get(code, code.upper())


def _to_deepl_target(lang_code: str) -> str:
    code = normalize_lang(lang_code)
    return DEEPL_TARGET_MAP.get(code, code.upper())


def _get_translator():
    """Retourne une instance deepl.DeepLClient (ou deepl.Translator) si installé et configuré, sinon None."""
    api_key = get_deepl_api_key()
    if not api_key:
        logger.warning("django-ilangs: ILANGS_DEEPL_API_KEY non configurée.")
        return None

    try:
        import deepl
    except ImportError:
        logger.warning(
            "django-ilangs: le package 'deepl' n'est pas installé "
            "(pip install django-ilangs[deepl])."
        )
        return None

    client_cls = getattr(deepl, "DeepLClient", None) or getattr(deepl, "Translator", None)
    if client_cls is None:
        logger.warning("django-ilangs: aucune classe client DeepL trouvée dans 'deepl'.")
        return None

    return client_cls(api_key)


def translate_texts(
    texts: Iterable[str],
    target_lang: str,
    source_lang: str | None = None,
) -> dict[str, str]:
    """
    Traduit une liste de textes vers target_lang via DeepL en un seul appel batch.
    Retourne un dict {texte_source: texte_traduit}.
    Retourne un dict vide en cas d'erreur ou de langue non supportée.
    """
    unique_texts = [t for t in dict.fromkeys(texts) if isinstance(t, str) and t.strip()]
    if not unique_texts:
        return {}

    source = _to_deepl_source(source_lang or get_source_language())
    target = _to_deepl_target(target_lang)

    if source.split("-")[0] == target.split("-")[0]:
        return {}

    translator = _get_translator()
    if translator is None:
        return {}

    try:
        results = translator.translate_text(
            unique_texts,
            source_lang=source,
            target_lang=target,
        )
        # DeepL retourne un seul objet si un seul texte est passé, sinon une liste
        if not isinstance(results, list):
            results = [results]

        return {
            src: res.text
            for src, res in zip(unique_texts, results)
            if getattr(res, "text", None)
        }
    except Exception as exc:
        logger.warning(
            "django-ilangs: échec de traduction DeepL (%s -> %s): %s",
            source,
            target,
            exc,
        )
        return {}


def translate_text(
    text: str,
    target_lang: str,
    source_lang: str | None = None,
) -> str | None:
    """Raccourci pour traduire une seule chaîne."""
    if not text or not text.strip():
        return None
    translated = translate_texts([text], target_lang, source_lang=source_lang)
    return translated.get(text)