from django.conf import settings
from django.utils.translation import get_language

from django_ilangs.loader import translate_template
from django_ilangs.settings import (
    get_source_language,
    is_auto_collect_enabled,
    normalize_lang,
)
from django_ilangs.storage import load_translations, merge_new_keys


def _get_active_language(request) -> str:
    supported = {normalize_lang(code) for code, _ in settings.LANGUAGES}

    # 1. Cookie de langue en priorité (accepte 'ht' même sans fichier .mo Django)
    cookie_lang = normalize_lang(request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME))
    if cookie_lang and cookie_lang in supported:
        return cookie_lang

    # 2. Fallback sur la langue active de Django
    django_lang = normalize_lang(get_language())
    if django_lang and django_lang in supported:
        return django_lang

    return get_source_language()


class ILangsMiddleware:
    """
    Middleware Django qui traduit automatiquement le HTML final de la réponse HTTP.
    Couvre les templates, les formulaires (forms.py) et les données venant de la BDD.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Ignore les réponses non-HTML (JSON, fichiers, redirections, streaming...)
        content_type = response.get("Content-Type", "")
        if "text/html" not in content_type or getattr(response, "streaming", False):
            return response

        active_lang = _get_active_language(request)
        if not active_lang or active_lang == get_source_language():
            return response

        translations = load_translations(active_lang)
        auto_collect = is_auto_collect_enabled()

        # Si aucune traduction n'existe et que l'auto-collecte est désactivée, on ne parse pas
        if not translations and not auto_collect:
            return response

        collected: set[str] | None = set() if auto_collect else None
        charset = response.charset or "utf-8"

        html_content = response.content.decode(charset, errors="replace")
        translated_html = translate_template(
            html_content,
            translations,
            collected=collected,
        )

        # En DEBUG=True avec ILANGS_AUTO_COLLECT=True, enregistre les nouvelles clés trouvées
        if collected:
            merge_new_keys(active_lang, collected)

        response.content = translated_html.encode(charset)
        if "Content-Length" in response:
            response["Content-Length"] = len(response.content)

        return response