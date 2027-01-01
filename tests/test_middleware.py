from unittest.mock import Mock

import pytest

from django.http import (
    HttpResponse,
    JsonResponse,
    StreamingHttpResponse,
)
from django.test import RequestFactory

from django_ilangs import middleware
from django_ilangs.storage import TranslationStorageError


@pytest.fixture
def factory():
    return RequestFactory()


@pytest.fixture
def environment(monkeypatch, settings):
    settings.LANGUAGES = [
        ("fr", "Français"),
        ("en", "English"),
        ("de", "Deutsch"),
        ("he", "עברית"),
    ]

    settings.LANGUAGE_CODE = "fr"
    settings.LANGUAGE_COOKIE_NAME = "django_language"
    settings.ILANGS_PREFER_LANGUAGE_COOKIE = True
    settings.ILANGS_AUTO_COLLECT_RESPONSES = False

    settings.ILANGS_EXCLUDED_PATHS = (
        "/admin/",
        "/api/",
        "/__debug__/",
    )

    monkeypatch.setattr(
        middleware,
        "get_language",
        lambda: "en",
    )

    monkeypatch.setattr(
        middleware,
        "get_source_language",
        lambda: "fr",
    )

    monkeypatch.setattr(
        middleware,
        "is_auto_collect_enabled",
        lambda: False,
    )

    load = Mock(
        return_value={
            "Bonjour": "Hello",
        },
    )

    merge = Mock()

    monkeypatch.setattr(
        middleware,
        "load_translations",
        load,
    )

    monkeypatch.setattr(
        middleware,
        "merge_new_keys",
        merge,
    )

    return load, merge


def apply_middleware(request, response):
    handler = middleware.ILangsMiddleware(
        lambda request: response
    )

    return handler(request)


def test_translate_html(factory, environment):
    response = apply_middleware(
        factory.get("/"),
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response.content == b"<p>Hello</p>"


def test_source_language(
    factory,
    environment,
    monkeypatch,
):
    monkeypatch.setattr(
        middleware,
        "get_language",
        lambda: "fr",
    )

    response = apply_middleware(
        factory.get("/"),
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response.content == b"<p>Bonjour</p>"

    environment[0].assert_not_called()


def test_cookie_language(factory, environment):
    request = factory.get("/")
    request.COOKIES["django_language"] = "de"

    assert middleware._get_active_language(
        request
    ) == "de"


def test_invalid_cookie(factory, environment):
    request = factory.get("/")
    request.COOKIES["django_language"] = "invalid"

    assert middleware._get_active_language(
        request
    ) == "en"


def test_prefer_django_language(
    factory,
    environment,
    settings,
):
    settings.ILANGS_PREFER_LANGUAGE_COOKIE = False

    request = factory.get("/")
    request.COOKIES["django_language"] = "de"

    assert middleware._get_active_language(
        request
    ) == "en"


def test_fallback_to_source_language(
    factory,
    environment,
    monkeypatch,
):
    monkeypatch.setattr(
        middleware,
        "get_language",
        lambda: None,
    )

    assert middleware._get_active_language(
        factory.get("/")
    ) == "fr"


def test_ignore_json(factory, environment):
    response = JsonResponse({
        "message": "Bonjour",
    })

    original = response.content

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    assert result.content == original
    environment[0].assert_not_called()


def test_ignore_streaming_response(
    factory,
    environment,
):
    response = StreamingHttpResponse(
        iter([b"<p>Bonjour</p>"]),
        content_type="text/html",
    )

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    assert result is response
    environment[0].assert_not_called()


@pytest.mark.parametrize(
    "status",
    [201, 204, 301, 302, 304, 400, 403, 404, 500],
)
def test_ignore_non_200_responses(
    factory,
    environment,
    status,
):
    response = HttpResponse(
        "<p>Bonjour</p>",
        status=status,
    )

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    assert result.content == b"<p>Bonjour</p>"
    environment[0].assert_not_called()


@pytest.mark.parametrize(
    "path",
    [
        "/admin/",
        "/admin/users/",
        "/api/",
        "/api/projects/",
        "/__debug__/render/",
    ],
)
def test_excluded_paths(
    factory,
    environment,
    path,
):
    response = apply_middleware(
        factory.get(path),
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response.content == b"<p>Bonjour</p>"
    environment[0].assert_not_called()


def test_excluded_path_boundary(
    factory,
    environment,
):
    response = apply_middleware(
        factory.get("/api-documentation/"),
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response.content == b"<p>Hello</p>"


def test_custom_excluded_paths(
    factory,
    environment,
    settings,
):
    settings.ILANGS_EXCLUDED_PATHS = (
        "/payments/",
    )

    response = apply_middleware(
        factory.get("/payments/"),
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response.content == b"<p>Bonjour</p>"


def test_ignore_compressed_response(
    factory,
    environment,
):
    response = HttpResponse("<p>Bonjour</p>")
    response["Content-Encoding"] = "gzip"

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    assert result.content == b"<p>Bonjour</p>"
    environment[0].assert_not_called()


def test_ignore_attachment(factory, environment):
    response = HttpResponse("<p>Bonjour</p>")

    response["Content-Disposition"] = (
        'attachment; filename="page.html"'
    )

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    assert result.content == b"<p>Bonjour</p>"


def test_ignore_head_request(
    factory,
    environment,
):
    response = apply_middleware(
        factory.head("/"),
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response.content == b"<p>Bonjour</p>"
    environment[0].assert_not_called()


def test_ignore_empty_response(
    factory,
    environment,
):
    response = apply_middleware(
        factory.get("/"),
        HttpResponse(""),
    )

    assert response.content == b""
    environment[0].assert_not_called()


def test_update_content_length(
    factory,
    environment,
):
    response = HttpResponse("<p>Bonjour</p>")
    response["Content-Length"] = str(
        len(response.content)
    )

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    assert int(result["Content-Length"]) == len(
        result.content
    )


def test_content_language(factory, environment):
    response = apply_middleware(
        factory.get("/"),
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response["Content-Language"] == "en"


def test_vary_headers(factory, environment):
    response = HttpResponse("<p>Bonjour</p>")
    response["Vary"] = "Accept-Encoding"

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    vary = {
        value.strip().lower()
        for value in result["Vary"].split(",")
    }

    assert {
        "accept-encoding",
        "accept-language",
        "cookie",
    }.issubset(vary)


@pytest.mark.parametrize(
    "header",
    [
        "ETag",
        "Content-MD5",
        "Digest",
        "Content-Digest",
        "Repr-Digest",
        "Last-Modified",
    ],
)
def test_remove_stale_headers(
    factory,
    environment,
    header,
):
    response = HttpResponse("<p>Bonjour</p>")
    response[header] = "old-value"

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    assert not result.has_header(header)


def test_preserve_headers_when_unchanged(
    factory,
    environment,
):
    response = HttpResponse("<p>Bienvenue</p>")
    response["ETag"] = '"original"'

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    assert result["ETag"] == '"original"'


def test_storage_failure(factory, environment):
    load, _ = environment

    load.side_effect = TranslationStorageError(
        "Invalid JSON"
    )

    response = apply_middleware(
        factory.get("/"),
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response.status_code == 200
    assert response.content == b"<p>Bonjour</p>"


def test_translation_failure(
    factory,
    environment,
    monkeypatch,
):
    monkeypatch.setattr(
        middleware,
        "translate_template",
        Mock(side_effect=RuntimeError()),
    )

    response = apply_middleware(
        factory.get("/"),
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response.content == b"<p>Bonjour</p>"


def test_invalid_encoding(factory, environment):
    response = HttpResponse(
        b"\xff\xfe",
        content_type="text/html; charset=utf-8",
    )

    result = apply_middleware(
        factory.get("/"),
        response,
    )

    assert result.content == b"\xff\xfe"


def test_unicode_translation(
    factory,
    environment,
):
    load, _ = environment

    load.return_value = {
        "Bonjour": "שלום",
    }

    request = factory.get("/")
    request.COOKIES["django_language"] = "he"

    response = apply_middleware(
        request,
        HttpResponse("<p>Bonjour</p>"),
    )

    assert response.content.decode("utf-8") == (
        "<p>שלום</p>"
    )


def test_collection_disabled_by_default(
    factory,
    environment,
    monkeypatch,
):
    monkeypatch.setattr(
        middleware,
        "is_auto_collect_enabled",
        lambda: True,
    )

    apply_middleware(
        factory.get("/"),
        HttpResponse("<p>Bienvenue</p>"),
    )

    environment[1].assert_not_called()


def test_collect_missing_text(
    factory,
    environment,
    monkeypatch,
    settings,
):
    settings.ILANGS_AUTO_COLLECT_RESPONSES = True

    monkeypatch.setattr(
        middleware,
        "is_auto_collect_enabled",
        lambda: True,
    )

    apply_middleware(
        factory.get("/"),
        HttpResponse("<p>Bienvenue</p>"),
    )

    environment[1].assert_called_once_with(
        "en",
        {"Bienvenue"},
    )


def test_no_collection_authenticated_user(
    factory,
    environment,
    monkeypatch,
    settings,
):
    settings.ILANGS_AUTO_COLLECT_RESPONSES = True

    monkeypatch.setattr(
        middleware,
        "is_auto_collect_enabled",
        lambda: True,
    )

    request = factory.get("/")
    request.user = Mock(is_authenticated=True)

    apply_middleware(
        request,
        HttpResponse("<p>Bienvenue</p>"),
    )

    environment[1].assert_not_called()


def test_no_collection_post_request(
    factory,
    environment,
    monkeypatch,
    settings,
):
    settings.ILANGS_AUTO_COLLECT_RESPONSES = True

    monkeypatch.setattr(
        middleware,
        "is_auto_collect_enabled",
        lambda: True,
    )

    apply_middleware(
        factory.post("/"),
        HttpResponse("<p>Bienvenue</p>"),
    )

    environment[1].assert_not_called()


def test_collection_failure(
    factory,
    environment,
    monkeypatch,
    settings,
):
    settings.ILANGS_AUTO_COLLECT_RESPONSES = True

    monkeypatch.setattr(
        middleware,
        "is_auto_collect_enabled",
        lambda: True,
    )

    environment[1].side_effect = (
        TranslationStorageError("Write failure")
    )

    response = apply_middleware(
        factory.get("/"),
        HttpResponse(
            "<p>Bonjour</p><p>Bienvenue</p>"
        ),
    )

    assert response.content == (
        b"<p>Hello</p><p>Bienvenue</p>"
    )


def test_translate_form_fields(
    factory,
    environment,
):
    environment[0].return_value = {
        "Nom d'utilisateur": "Username",
        "Votre identifiant": "Your username",
        "Mot de passe": "Password",
        "Se connecter": "Sign in",
    }

    response = apply_middleware(
        factory.get("/login/"),
        HttpResponse(
            '<label>Nom d\'utilisateur</label>'
            '<input placeholder="Votre identifiant">'
            '<label>Mot de passe</label>'
            '<button>Se connecter</button>'
        ),
    )

    content = response.content.decode()

    assert "<label>Username</label>" in content
    assert 'placeholder="Your username"' in content
    assert "<label>Password</label>" in content
    assert "<button>Sign in</button>" in content


def test_translate_status(factory, environment):
    environment[0].return_value = {
        "Publié": "Published",
    }

    response = apply_middleware(
        factory.get("/projects/"),
        HttpResponse("<span>Publié</span>"),
    )

    assert response.content == (
        b"<span>Published</span>"
    )


def test_translate_flash_message(
    factory,
    environment,
):
    environment[0].return_value = {
        "Votre compte a été créé.":
            "Your account has been created.",
    }

    response = apply_middleware(
        factory.get("/"),
        HttpResponse(
            '<div role="status">'
            'Votre compte a été créé.'
            '</div>'
        ),
    )

    assert response.content == (
        b'<div role="status">'
        b'Your account has been created.'
        b'</div>'
    )