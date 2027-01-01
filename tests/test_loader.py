from unittest.mock import Mock

import pytest

from django_ilangs.loader import translate_template


def test_translate_simple_text():
    result = translate_template(
        "<p>Bonjour</p>",
        {"Bonjour": "Hello"},
    )

    assert result == "<p>Hello</p>"


def test_translate_nested_elements():
    result = translate_template(
        "<div><p>Bonjour</p></div>",
        {"Bonjour": "Hello"},
    )

    assert result == "<div><p>Hello</p></div>"


def test_preserve_unknown_text():
    original = "<p>Bienvenue</p>"

    assert translate_template(
        original,
        {"Bonjour": "Hello"},
    ) == original


def test_preserve_empty_translations():
    original = "<p>Bonjour</p>"

    assert translate_template(
        original,
        {},
    ) == original


def test_preserve_outer_whitespace():
    result = translate_template(
        "<p>\n    Bonjour\n</p>",
        {"Bonjour": "Hello"},
    )

    assert result == "<p>\n    Hello\n</p>"


def test_translate_multiline_text():
    original = "Introduction\n\nDeuxième paragraphe."
    translated = "Introduction\n\nSecond paragraph."

    result = translate_template(
        f"<div>{original}</div>",
        {original: translated},
    )

    assert result == f"<div>{translated}</div>"


def test_exact_key_has_priority():
    result = translate_template(
        "<p>Bonjour\nle monde</p>",
        {
            "Bonjour\nle monde": "Hello\nworld",
            "Bonjour le monde": "Hello world",
        },
    )

    assert result == "<p>Hello\nworld</p>"


def test_normalized_key_fallback():
    result = translate_template(
        "<p>Bonjour   le monde</p>",
        {
            "Bonjour le monde": "Hello world",
        },
    )

    assert result == "<p>Hello world</p>"


def test_translate_html_entities():
    result = translate_template(
        "<p>Recherche &amp; développement</p>",
        {
            "Recherche & développement":
                "Research & development",
        },
    )

    assert result == (
        "<p>Research &amp; development</p>"
    )


def test_translate_numeric_entities():
    result = translate_template(
        "<p>Caf&#233;</p>",
        {"Café": "Coffee"},
    )

    assert result == "<p>Coffee</p>"


def test_translate_placeholder():
    result = translate_template(
        '<input placeholder="Votre nom">',
        {"Votre nom": "Your name"},
    )

    assert result == (
        '<input placeholder="Your name">'
    )


@pytest.mark.parametrize(
    "attribute",
    [
        "placeholder",
        "title",
        "alt",
        "aria-label",
    ],
)
def test_translatable_attributes(attribute):
    result = translate_template(
        f'<input {attribute}="Bonjour">',
        {"Bonjour": "Hello"},
    )

    assert result == (
        f'<input {attribute}="Hello">'
    )


def test_single_quoted_attribute():
    result = translate_template(
        "<input placeholder='Bonjour'>",
        {"Bonjour": "Hello"},
    )

    assert result == (
        "<input placeholder='Hello'>"
    )


def test_unquoted_attribute():
    result = translate_template(
        "<input placeholder=Bonjour>",
        {"Bonjour": "Hello world"},
    )

    assert result == (
        '<input placeholder="Hello world">'
    )


def test_attribute_with_entities():
    result = translate_template(
        '<input placeholder="Recherche &amp; développement">',
        {
            "Recherche & développement":
                "Research & development",
        },
    )

    assert result == (
        '<input placeholder="Research &amp; development">'
    )


def test_preserve_technical_attributes():
    original = (
        '<input name="Bonjour" '
        'id="Bonjour" '
        'value="Bonjour" '
        'class="Bonjour">'
    )

    assert translate_template(
        original,
        {"Bonjour": "Hello"},
    ) == original


def test_data_title_is_not_translated():
    result = translate_template(
        '<div data-title="Bonjour" title="Bonjour"></div>',
        {"Bonjour": "Hello"},
    )

    assert result == (
        '<div data-title="Bonjour" title="Hello"></div>'
    )


def test_translate_no():
    original = '<p translate="no">Bonjour</p>'

    assert translate_template(
        original,
        {"Bonjour": "Hello"},
    ) == original


def test_nested_translate_no():
    original = (
        '<div translate="no">'
        '<span>Bonjour</span>'
        '</div>'
    )

    assert translate_template(
        original,
        {"Bonjour": "Hello"},
    ) == original


def test_void_tag_inside_ignored_element():
    result = translate_template(
        '<div translate="no">'
        '<img src="avatar.png">'
        'Bonjour'
        '</div>'
        '<p>Bonjour</p>',
        {"Bonjour": "Hello"},
    )

    assert result == (
        '<div translate="no">'
        '<img src="avatar.png">'
        'Bonjour'
        '</div>'
        '<p>Hello</p>'
    )


def test_ignored_void_tag():
    result = translate_template(
        '<input translate="no" placeholder="Bonjour">'
        '<p>Bonjour</p>',
        {"Bonjour": "Hello"},
    )

    assert result == (
        '<input translate="no" placeholder="Bonjour">'
        '<p>Hello</p>'
    )


def test_self_closing_tag():
    result = translate_template(
        '<img alt="Bonjour" />',
        {"Bonjour": "Hello"},
    )

    assert result == '<img alt="Hello" />'


def test_ignored_self_closing_tag():
    original = (
        '<img translate="no" alt="Bonjour" />'
    )

    assert translate_template(
        original,
        {"Bonjour": "Hello"},
    ) == original


@pytest.mark.parametrize(
    "tag",
    [
        "script",
        "style",
        "code",
        "pre",
        "noscript",
        "svg",
    ],
)
def test_ignored_tags(tag):
    original = f"<{tag}>Bonjour</{tag}>"

    assert translate_template(
        original,
        {"Bonjour": "Hello"},
    ) == original


def test_collect_missing_text():
    collected = set()

    result = translate_template(
        "<p>Bienvenue</p>",
        {},
        collected=collected,
    )

    assert result == "<p>Bienvenue</p>"
    assert collected == {"Bienvenue"}


def test_collect_missing_attribute():
    collected = set()

    translate_template(
        '<input placeholder="Votre nom">',
        {},
        collected=collected,
    )

    assert collected == {"Votre nom"}


def test_do_not_collect_existing_translation():
    collected = set()

    translate_template(
        "<p>Bonjour</p>",
        {"Bonjour": "Hello"},
        collected=collected,
    )

    assert collected == set()


def test_do_not_collect_translated_value():
    collected = set()

    translate_template(
        "<p>Hello</p>",
        {"Bonjour": "Hello"},
        collected=collected,
    )

    assert collected == set()


def test_do_not_collect_ignored_text():
    collected = set()

    translate_template(
        '<p translate="no">Bonjour</p>',
        {},
        collected=collected,
    )

    assert collected == set()


def test_escape_html_translation():
    result = translate_template(
        "<p>Bonjour</p>",
        {"Bonjour": "<script>alert(1)</script>"},
    )

    assert result == (
        "<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>"
    )


def test_escape_attribute_translation():
    result = translate_template(
        '<input placeholder="Bonjour">',
        {"Bonjour": 'Hello" onclick="alert(1)'},
    )

    assert result == (
        '<input placeholder="Hello&quot; '
        'onclick=&quot;alert(1)">'
    )


def test_preserve_backslashes():
    result = translate_template(
        '<input title="Dossier">',
        {"Dossier": r"C:\users\documents"},
    )

    assert result == (
        r'<input title="C:\users\documents">'
    )


def test_escape_django_syntax():
    result = translate_template(
        "<p>Bonjour</p>",
        {"Bonjour": "{{ secret }}"},
    )

    assert result == (
        "<p>&#123;&#123; secret &#125;&#125;</p>"
    )


def test_preserve_django_variables():
    original = "<p>Bonjour {{ user.username }}</p>"

    assert translate_template(
        original,
        {"Bonjour": "Hello"},
    ) == original


def test_preserve_django_attributes():
    original = (
        '<input placeholder="{{ field.label }}">'
    )

    assert translate_template(
        original,
        {"Bonjour": "Hello"},
    ) == original


def test_preserve_html_comments():
    original = "<!-- Bonjour -->"

    assert translate_template(
        original,
        {"Bonjour": "Hello"},
    ) == original


def test_preserve_doctype():
    result = translate_template(
        "<!DOCTYPE html><p>Bonjour</p>",
        {"Bonjour": "Hello"},
    )

    assert result == (
        "<!DOCTYPE html><p>Hello</p>"
    )


def test_translate_form_label():
    result = translate_template(
        '<label for="username">'
        'Nom d’utilisateur <span>*</span>'
        '</label>',
        {"Nom d’utilisateur": "Username"},
    )

    assert result == (
        '<label for="username">'
        'Username <span>*</span>'
        '</label>'
    )


def test_translate_status_label():
    result = translate_template(
        '<span class="badge">Publié</span>',
        {"Publié": "Published"},
    )

    assert result == (
        '<span class="badge">Published</span>'
    )


def test_translate_success_message():
    result = translate_template(
        '<div role="status">'
        'Votre projet a été publié.'
        '</div>',
        {
            "Votre projet a été publié.":
                "Your project has been published.",
        },
    )

    assert result == (
        '<div role="status">'
        'Your project has been published.'
        '</div>'
    )