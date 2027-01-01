import pytest

from django.db import models
from django.utils.translation import gettext_lazy

from django_ilangs.extractors import (
    extract_model_metadata,
    extract_python_texts,
)


def test_extract_form_label():
    content = '''
field = forms.CharField(
    label="Nom d'utilisateur",
)
'''

    assert extract_python_texts(content) == {
        "Nom d'utilisateur",
    }


def test_extract_placeholder():
    content = '''
widget = forms.TextInput(
    attrs={
        "placeholder": "Votre nom",
        "class": "text-sm",
        "id": "username",
    }
)
'''

    assert extract_python_texts(content) == {
        "Votre nom",
    }


def test_extract_form_labels_mapping():
    content = '''
class Meta:
    labels = {
        "title": "Titre",
        "description": "Description",
    }
'''

    assert extract_python_texts(content) == {
        "Titre",
        "Description",
    }


def test_extract_help_texts():
    content = '''
class Meta:
    help_texts = {
        "title": "Donnez un titre à votre projet.",
    }
'''

    assert extract_python_texts(content) == {
        "Donnez un titre à votre projet.",
    }


def test_extract_nested_error_messages():
    content = '''
class Meta:
    error_messages = {
        "email": {
            "required": "Adresse obligatoire.",
            "unique": "Adresse déjà utilisée.",
        },
    }
'''

    assert extract_python_texts(content) == {
        "Adresse obligatoire.",
        "Adresse déjà utilisée.",
    }


def test_extract_assigned_label():
    content = '''
self.fields["username"].label = "Identifiant"
'''

    assert extract_python_texts(content) == {
        "Identifiant",
    }


def test_extract_empty_label():
    content = '''
self.fields["category"].empty_label = "Choisir une catégorie"
'''

    assert extract_python_texts(content) == {
        "Choisir une catégorie",
    }


def test_extract_assigned_placeholder():
    content = '''
self.fields["username"].widget.attrs["placeholder"] = "Votre nom"
'''

    assert extract_python_texts(content) == {
        "Votre nom",
    }


@pytest.mark.parametrize(
    "method",
    ["success", "error", "warning", "info", "debug"],
)
def test_extract_django_messages(method):
    content = (
        f'messages.{method}(request, "Votre projet est prêt.")'
    )

    assert extract_python_texts(content) == {
        "Votre projet est prêt.",
    }


def test_extract_add_message():
    content = '''
messages.add_message(
    request,
    messages.SUCCESS,
    "Compte créé.",
)
'''

    assert extract_python_texts(content) == {
        "Compte créé.",
    }


def test_extract_message_keyword():
    content = '''
messages.success(
    request,
    message="Projet publié.",
)
'''

    assert extract_python_texts(content) == {
        "Projet publié.",
    }


def test_extract_validation_error():
    content = '''
raise ValidationError("Image trop volumineuse.")
'''

    assert extract_python_texts(content) == {
        "Image trop volumineuse.",
    }


def test_extract_form_add_error():
    content = '''
self.add_error(
    "email",
    "Adresse déjà utilisée.",
)
'''

    assert extract_python_texts(content) == {
        "Adresse déjà utilisée.",
    }


def test_extract_lazy_translation():
    content = '''
field = forms.CharField(
    label=gettext_lazy("Votre prénom"),
)
'''

    assert extract_python_texts(content) == {
        "Votre prénom",
    }


def test_ignore_technical_values():
    content = '''
API_KEY = "secret-value"
password = "my-password"
url = "https://example.com"
status = "published"
'''

    assert extract_python_texts(content) == set()


def test_ignore_comments():
    content = '''
# messages.success(request, "Bonjour")
'''

    assert extract_python_texts(content) == set()


def test_ignore_dynamic_fstrings():
    content = '''
messages.success(
    request,
    f"Bienvenue {user.username}",
)
'''

    assert extract_python_texts(content) == set()


def test_ignore_arbitrary_variables():
    content = '''
messages.success(request, success_text)
'''

    assert extract_python_texts(content) == set()


def test_deduplicate_python_texts():
    content = '''
messages.success(request, "Bonjour")
messages.info(request, "Bonjour")
'''

    assert extract_python_texts(content) == {
        "Bonjour",
    }


def test_invalid_python_syntax():
    with pytest.raises(SyntaxError):
        extract_python_texts("def invalid(")


def test_extract_model_metadata():
    class Project(models.Model):
        title = models.CharField(
            "Titre du projet",
            max_length=200,
            help_text="Donnez un titre.",
        )

        status = models.CharField(
            max_length=20,
            choices=[
                ("draft", "Brouillon"),
                ("published", "Publié"),
            ],
        )

        class Meta:
            app_label = "tests"
            verbose_name = "Projet"
            verbose_name_plural = "Projets"

    texts = extract_model_metadata(Project)

    assert {
        "Titre du projet",
        "Donnez un titre.",
        "Brouillon",
        "Publié",
        "Projet",
        "Projets",
    }.issubset(texts)

    assert "draft" not in texts
    assert "published" not in texts


def test_extract_lazy_model_metadata():
    class Article(models.Model):
        title = models.CharField(
            gettext_lazy("Titre de l'article"),
            max_length=200,
        )

        class Meta:
            app_label = "tests"

    texts = extract_model_metadata(Article)

    assert "Titre de l'article" in texts


def test_extract_grouped_choices():
    class Product(models.Model):
        category = models.CharField(
            max_length=20,
            choices=[
                (
                    "Technologies",
                    [
                        ("web", "Application web"),
                        ("mobile", "Application mobile"),
                    ],
                ),
            ],
        )

        class Meta:
            app_label = "tests"

    texts = extract_model_metadata(Product)

    assert "Application web" in texts
    assert "Application mobile" in texts

    assert "web" not in texts
    assert "mobile" not in texts