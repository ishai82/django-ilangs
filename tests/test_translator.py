import sys
from io import StringIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import django
from django.conf import settings

if not settings.configured:
    settings.configure(
        INSTALLED_APPS=["django_ilangs"],
        LANGUAGES=[("fr", "Français"), ("en", "English")],
        LANGUAGE_CODE="fr",
        ILANGS_DEEPL_API_KEY="",
    )
    django.setup()

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from django_ilangs import translator


class GetTranslatorTests(SimpleTestCase):
    @override_settings(ILANGS_DEEPL_API_KEY="")
    def test_returns_none_without_api_key(self):
        self.assertIsNone(translator._get_translator())

    @override_settings(ILANGS_DEEPL_API_KEY="fake-key:fx")
    def test_uses_deepl_client_when_available(self):
        fake_client = MagicMock()
        fake_deepl = SimpleNamespace(DeepLClient=MagicMock(return_value=fake_client))

        with patch.dict(sys.modules, {"deepl": fake_deepl}):
            client = translator._get_translator()

        self.assertIs(client, fake_client)
        fake_deepl.DeepLClient.assert_called_once_with("fake-key:fx")

    @override_settings(ILANGS_DEEPL_API_KEY="fake-key:fx")
    def test_falls_back_to_translator_for_older_sdk(self):
        fake_client = MagicMock()
        fake_deepl = SimpleNamespace(Translator=MagicMock(return_value=fake_client))

        with patch.dict(sys.modules, {"deepl": fake_deepl}):
            client = translator._get_translator()

        self.assertIs(client, fake_client)
        fake_deepl.Translator.assert_called_once_with("fake-key:fx")


class IlangsTranslateCommandTests(SimpleTestCase):
    @override_settings(
        ILANGS_DEEPL_API_KEY="fake-key:fx",
        LANGUAGES=[("fr", "Français"), ("en", "English")],
        LANGUAGE_CODE="fr",
    )
    @patch("django_ilangs.management.commands.ilangs_translate.translate_texts")
    @patch("django_ilangs.management.commands.ilangs_translate.load_translations")
    def test_dry_run_does_not_call_api(self, mock_load, mock_translate):
        mock_load.return_value = {"Bonjour": "", "Merci": "Thank you"}
        out = StringIO()

        call_command("ilangs_translate", "--dry-run", "--lang", "en", stdout=out)

        output = out.getvalue()
        self.assertIn("(dry-run)", output)
        self.assertIn("1 clé(s)", output)
        mock_translate.assert_not_called()

    @override_settings(
        ILANGS_DEEPL_API_KEY="",
        LANGUAGES=[("fr", "Français"), ("en", "English")],
        LANGUAGE_CODE="fr",
    )
    def test_missing_api_key_stops_command(self):
        out = StringIO()
        err = StringIO()

        call_command("ilangs_translate", "--dry-run", stdout=out, stderr=err)

        self.assertIn("ILANGS_DEEPL_API_KEY", err.getvalue() + out.getvalue())