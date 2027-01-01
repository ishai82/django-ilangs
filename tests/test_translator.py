import pytest
from django_ilangs import translator
from unittest.mock import patch


@pytest.mark.parametrize("language, expected", [
    ("en-us", "EN"),
    ("en-gb", "EN"),
    ("fr-ca", "FR"),
    ("pt-br", "PT"),
    ("pt-pt", "PT"),
    ("zh-hans", "ZH"),
    ("zh-hant", "ZH"),
    ("he", "HE"),
])
def test_deepl_regional_source_codes(language, expected):
    assert translator._to_deepl_source(language) == expected


@pytest.mark.parametrize("language, expected", [
    ("en", "EN-US"),
    ("en-US", "EN-US"),
    ("en_GB", "EN-GB"),
    ("fr-ca", "FR"),
    ("pt-br", "PT-BR"),
    ("pt-pt", "PT-PT"),
    ("zh-hans", "ZH-HANS"),
    ("zh-hant", "ZH-HANT"),
    ("zh-hk", "ZH-HANT"),
    ("zh-sg", "ZH-HANS"),
    ("de-at", "DE"),
    ("es-mx", "ES"),
    ("he", "HE"),
])
def test_deepl_regional_target_codes(language, expected):
    assert translator._to_deepl_target(language) == expected


@pytest.mark.parametrize("source, target", [
    ("fr", "fr"),
    ("en-us", "en-gb"),
    ("pt-br", "pt-pt"),
    ("fr-fr", "fr-ca"),
])
def test_same_base_language_preserves_text(source, target):
    with patch.object(translator, "_get_translator") as mock_client:
        result = translator.translate_texts(
            ["Hello world"], target, source_lang=source,
        )

    assert result == {"Hello world": "Hello world"}
    mock_client.assert_not_called()


@pytest.mark.parametrize("target", ["", " ", "auto", None])
def test_invalid_target_language(target):
    with patch.object(translator, "_get_translator") as mock_client:
        result = translator.translate_texts(
            ["Bonjour"], target, source_lang="fr",
        )

    assert result == {}
    mock_client.assert_not_called()


def test_automatic_source_detection():
    assert translator._resolve_source_language("auto") is None
    assert translator._resolve_source_language("AUTO") is None
    assert translator._resolve_source_language(" auto ") is None


def test_default_regional_source_language(settings):
    settings.LANGUAGE_CODE = "en-gb"
    assert translator._resolve_source_language(None) == "EN"


def test_single_text_same_language():
    with patch.object(translator, "_get_translator") as mock_client:
        result = translator.translate_text(
            "Bonjour", "fr", source_lang="fr",
        )

    assert result == "Bonjour"
    mock_client.assert_not_called()