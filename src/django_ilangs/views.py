from django.conf import settings
from django.http import HttpResponseRedirect
from django.urls import translate_url
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST


@require_POST
def set_language(request):
    """
    Remplace django.views.i18n.set_language pour accepter toutes les langues
    déclarées dans settings.LANGUAGES (même si Django ne fournit pas de fichier .mo,
    comme le créole haïtien 'ht').
    """
    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "/"
    if not url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = "/"

    response = HttpResponseRedirect(next_url)
    lang_code = request.POST.get("language")
    supported = {code for code, _ in settings.LANGUAGES}

    if lang_code and lang_code in supported:
        # Met à jour le préfixe d'URL si i18n_patterns est utilisé
        translated = translate_url(next_url, lang_code)
        if translated != next_url:
            response = HttpResponseRedirect(translated)

        response.set_cookie(
            settings.LANGUAGE_COOKIE_NAME,
            lang_code,
            max_age=settings.LANGUAGE_COOKIE_AGE,
            path=settings.LANGUAGE_COOKIE_PATH,
            domain=settings.LANGUAGE_COOKIE_DOMAIN,
            secure=settings.LANGUAGE_COOKIE_SECURE,
            httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
            samesite=settings.LANGUAGE_COOKIE_SAMESITE,
        )

    return response