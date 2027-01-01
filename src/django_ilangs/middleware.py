import logging

from django.conf import settings
from django.utils.cache import patch_vary_headers
from django.utils.translation import get_language
from filelock import Timeout

from django_ilangs.loader import translate_template
from django_ilangs.settings import (
    get_source_language,
    is_auto_collect_enabled,
    normalize_lang,
)
from django_ilangs.storage import (
    TranslationStorageError,
    load_translations,
    merge_new_keys,
)


logger = logging.getLogger(__name__)


DEFAULT_EXCLUDED_PATHS = (
    "/admin/",
    "/api/",
    "/__debug__/",
    "/__reload__/",
    "/i18n/",
)


def _get_supported_languages() -> set[str]:
    return {
        normalize_lang(code)
        for code, _ in settings.LANGUAGES
    }


def _get_active_language(request) -> str:
    supported = _get_supported_languages()

    prefer_cookie = getattr(
        settings,
        "ILANGS_PREFER_LANGUAGE_COOKIE",
        True,
    )

    cookie_lang = normalize_lang(
        request.COOKIES.get(
            settings.LANGUAGE_COOKIE_NAME
        )
    )

    django_lang = normalize_lang(
        get_language()
    )

    if prefer_cookie:
        candidates = (cookie_lang, django_lang)
    else:
        candidates = (django_lang, cookie_lang)

    for lang in candidates:
        if lang and lang in supported:
            return lang

    return normalize_lang(
        get_source_language()
    )


def _is_excluded_path(request) -> bool:
    excluded_paths = getattr(
        settings,
        "ILANGS_EXCLUDED_PATHS",
        DEFAULT_EXCLUDED_PATHS,
    )

    path = request.path_info

    for prefix in excluded_paths:
        normalized = prefix.rstrip("/")

        if (
            path == normalized
            or path.startswith(f"{normalized}/")
        ):
            return True

    return False


def _is_html_response(response) -> bool:
    content_type = response.get(
        "Content-Type",
        "",
    )

    media_type = (
        content_type
        .split(";", 1)[0]
        .strip()
        .lower()
    )

    return media_type == "text/html"


def _should_translate(request, response) -> bool:
    if request.method == "HEAD":
        return False

    if getattr(response, "streaming", False):
        return False

    if response.status_code != 200:
        return False

    if not _is_html_response(response):
        return False

    if _is_excluded_path(request):
        return False

    content_encoding = (
        response.get("Content-Encoding", "")
        .strip()
        .lower()
    )

    if content_encoding not in ("", "identity"):
        return False

    disposition = (
        response.get("Content-Disposition", "")
        .split(";", 1)[0]
        .strip()
        .lower()
    )

    if disposition == "attachment":
        return False

    if response.has_header("Content-Range"):
        return False

    if not response.content:
        return False

    return True


def _is_response_collection_enabled(request) -> bool:
    if not is_auto_collect_enabled():
        return False

    if not getattr(
        settings,
        "ILANGS_AUTO_COLLECT_RESPONSES",
        False,
    ):
        return False

    if request.method != "GET":
        return False

    user = getattr(request, "user", None)

    if user is not None and user.is_authenticated:
        return False

    return True


def _collect_missing_texts(
    lang: str,
    texts: set[str],
) -> None:
    if not texts:
        return

    try:
        merge_new_keys(lang, texts)

    except (
        TranslationStorageError,
        Timeout,
        OSError,
    ) as exc:
        logger.warning(
            "django-ilangs: impossible de collecter "
            "les textes pour %s (%s).",
            lang,
            type(exc).__name__,
        )


def _update_response(
    response,
    content: bytes,
    active_lang: str,
) -> None:
    response.content = content

    response["Content-Language"] = active_lang

    if response.has_header("Content-Length"):
        response["Content-Length"] = str(
            len(content)
        )

    for header in (
        "ETag",
        "Content-MD5",
        "Digest",
        "Content-Digest",
        "Repr-Digest",
        "Last-Modified",
    ):
        if response.has_header(header):
            del response[header]


class ILangsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        return self.process_response(
            request,
            response,
        )

    def process_response(self, request, response):
        if not _should_translate(request, response):
            return response

        patch_vary_headers(
            response,
            ("Accept-Language", "Cookie"),
        )

        active_lang = _get_active_language(request)

        source_lang = normalize_lang(
            get_source_language()
        )

        if not active_lang or active_lang == source_lang:
            return response

        try:
            translations = load_translations(
                active_lang
            )

        except (
            TranslationStorageError,
            Timeout,
            OSError,
        ) as exc:
            logger.warning(
                "django-ilangs: impossible de charger "
                "les traductions pour %s (%s).",
                active_lang,
                type(exc).__name__,
            )

            return response

        auto_collect = _is_response_collection_enabled(
            request
        )

        if not translations and not auto_collect:
            return response

        collected: set[str] | None = (
            set() if auto_collect else None
        )

        charset = response.charset or "utf-8"

        try:
            html_content = response.content.decode(
                charset
            )

            translated_html = translate_template(
                html_content,
                translations,
                collected=collected,
            )

            translated_content = translated_html.encode(
                charset
            )

        except Exception as exc:
            logger.warning(
                "django-ilangs: impossible de traduire "
                "la réponse HTML pour %s (%s).",
                active_lang,
                type(exc).__name__,
            )

            return response

        if collected:
            _collect_missing_texts(
                active_lang,
                collected,
            )

        if translated_content != response.content:
            _update_response(
                response,
                translated_content,
                active_lang,
            )

        return response