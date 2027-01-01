import pytest

from django_ilangs.parser import (
    extract_texts,
    is_translatable,
    normalize_text,
)


def test_extract_visible_text():
    html = "<h1>Bienvenue sur 27devs</h1>"

    assert extract_texts(html) == {
        "Bienvenue sur 27devs"
    }


def test_extract_nested_elements():
    html = """
        <div>
            <h1>Bienvenue</h1>
            <p>Découvrez nos projets</p>
        </div>
    """

    assert extract_texts(html) == {
        "Bienvenue",
        "Découvrez nos projets",
    }


def test_extract_form_labels():
    html = """
        <label>Nom d'utilisateur</label>
        <input type="text" name="username">
        <label>Mot de passe</label>
        <input type="password" name="password">
    """

    assert extract_texts(html) == {
        "Nom d'utilisateur",
        "Mot de passe",
    }


def test_extract_placeholders():
    html = """
        <input placeholder="Votre nom d'utilisateur">
        <input placeholder="Votre mot de passe">
    """

    assert extract_texts(html) == {
        "Votre nom d'utilisateur",
        "Votre mot de passe",
    }


def test_extract_translatable_attributes():
    html = """
        <img src="cover.png" alt="Image de couverture">
        <button title="Enregistrer" aria-label="Publier le projet">
            Publier
        </button>
    """

    assert extract_texts(html) == {
        "Image de couverture",
        "Enregistrer",
        "Publier le projet",
        "Publier",
    }


def test_ignore_translate_no():
    html = """
        <div translate="no">
            ishai
        </div>

        <p>Bienvenue</p>
    """

    assert extract_texts(html) == {
        "Bienvenue"
    }


def test_ignore_nested_elements():
    html = """
        <div translate="no">
            <span>django-ilangs</span>
            <strong>Python</strong>
        </div>

        <p>Découvrez le projet</p>
    """

    assert extract_texts(html) == {
        "Découvrez le projet"
    }


def test_void_element_inside_ignored_parent():
    html = """
        <div translate="no">
            <img src="avatar.png" alt="Avatar">
            ishai
        </div>

        <p>Bienvenue sur 27devs</p>

        <input placeholder="Votre nom">
    """

    assert extract_texts(html) == {
        "Bienvenue sur 27devs",
        "Votre nom",
    }


def test_self_closing_element():
    html = """
        <div translate="no">
            <img src="avatar.png" />
        </div>

        <p>Bienvenue</p>
    """

    assert extract_texts(html) == {
        "Bienvenue"
    }


def test_ignored_void_element():
    html = """
        <img translate="no" alt="django-ilangs">

        <p>Découvrez nos projets</p>
    """

    assert extract_texts(html) == {
        "Découvrez nos projets"
    }


def test_unmatched_closing_tag():
    html = """
        <div translate="no">
            </span>
            Texte ignoré
        </div>

        <p>Texte visible</p>
    """

    assert extract_texts(html) == {
        "Texte visible"
    }


@pytest.mark.parametrize(
    "tag",
    ["script", "style", "code", "pre", "noscript", "svg"],
)
def test_ignore_technical_tags(tag):
    html = f"""
        <{tag}>Contenu technique</{tag}>
        <p>Contenu visible</p>
    """

    assert extract_texts(html) == {
        "Contenu visible"
    }


def test_extract_status_labels():
    html = """
        <select name="status">
            <option value="draft">Brouillon</option>
            <option value="published">Publié</option>
            <option value="archived">Archivé</option>
        </select>
    """

    assert extract_texts(html) == {
        "Brouillon",
        "Publié",
        "Archivé",
    }


def test_extract_flash_message():
    html = """
        <div role="status">
            Votre compte a été créé avec succès.
        </div>
    """

    assert extract_texts(html) == {
        "Votre compte a été créé avec succès."
    }


def test_extract_password_help_text():
    html = """
        <ul>
            <li>Votre mot de passe doit contenir 8 caractères.</li>
            <li>Votre mot de passe ne peut pas être entièrement numérique.</li>
        </ul>
    """

    assert extract_texts(html) == {
        "Votre mot de passe doit contenir 8 caractères.",
        "Votre mot de passe ne peut pas être entièrement numérique.",
    }


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "123",
        "2027",
        "...",
        "—",
        "{{ user.username }}",
        "{% csrf_token %}",
        "{# commentaire #}",
        "https://github.com/ishai82/django-ilangs",
        "contact@example.com",
    ],
)
def test_non_translatable_text(text):
    assert not is_translatable(text)


@pytest.mark.parametrize(
    "text",
    [
        "Bienvenue",
        "Publié",
        "Nom d'utilisateur",
        "Votre compte a été créé avec succès.",
        "Découvrez Django 6",
        "שלום",
    ],
)
def test_translatable_text(text):
    assert is_translatable(text)


def test_normalize_text():
    assert normalize_text("  Bonjour   le monde  ") == "Bonjour le monde"


def test_normalize_multiline_text():
    assert normalize_text(
        "Premier paragraphe.\n\nDeuxième paragraphe."
    ) == "Premier paragraphe. Deuxième paragraphe."


def test_remove_duplicate_texts():
    html = """
        <p>Bienvenue</p>
        <p>Bienvenue</p>
        <h1>Bienvenue</h1>
    """

    assert extract_texts(html) == {
        "Bienvenue"
    }