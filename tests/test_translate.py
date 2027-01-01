from io import StringIO
from unittest.mock import Mock

import pytest

from django.core.management import call_command
from django.core.management.base import CommandError

from django_ilangs.management.commands import ilangs_translate
from django_ilangs.storage import TranslationStorageError


@pytest.fixture
def environment(monkeypatch):
    data = {
        "Bonjour": "Hello",
        "Bienvenue": "",
        "Merci": "   ",
    }

    def merge(lang, translations, overwrite=False):
        updated = 0
        for key, value in translations.items():
            if not data.get(key, "").strip():
                data[key] = value
                updated += 1
        return None, updated

    load = Mock(side_effect=lambda *args, **kwargs: data.copy())
    save = Mock(side_effect=merge)
    translate = Mock(return_value={
        "Bienvenue": "Welcome",
        "Merci": "Thank you",
    })

    monkeypatch.setattr(ilangs_translate, "get_target_languages", lambda: ["en"])
    monkeypatch.setattr(ilangs_translate, "get_deepl_api_key", lambda: "fake-key")
    monkeypatch.setattr(ilangs_translate, "load_translations", load)
    monkeypatch.setattr(ilangs_translate, "merge_translations", save)
    monkeypatch.setattr(ilangs_translate, "translate_texts", translate)

    return data, load, save, translate


def run_command(*args):
    output = StringIO()
    call_command("ilangs_translate", *args, stdout=output, stderr=StringIO())
    return output.getvalue()


def test_translate_missing_keys(environment):
    data, _, save, translate = environment
    run_command()

    translate.assert_called_once_with(
        ["Bienvenue", "Merci"], target_lang="en", source_lang="auto",
    )
    save.assert_called_once_with(
        "en", {"Bienvenue": "Welcome", "Merci": "Thank you"}, overwrite=False,
    )
    assert data["Bienvenue"] == "Welcome"
    assert data["Merci"] == "Thank you"


def test_preserve_existing_translations(environment):
    data, _, _, _ = environment
    run_command()
    assert data["Bonjour"] == "Hello"


def test_translate_specific_language(environment):
    _, _, _, translate = environment
    run_command("--lang", "en")
    assert translate.call_args.kwargs["target_lang"] == "en"


def test_invalid_target_language(environment):
    with pytest.raises(CommandError):
        run_command("--lang", "unknown")


def test_explicit_source_language(environment):
    _, _, _, translate = environment
    run_command("--source", "fr")
    assert translate.call_args.kwargs["source_lang"] == "fr"


def test_auto_source_language(environment):
    _, _, _, translate = environment
    run_command()
    assert translate.call_args.kwargs["source_lang"] == "auto"


def test_dry_run(environment):
    _, _, save, translate = environment
    output = run_command("--dry-run")

    save.assert_not_called()
    translate.assert_not_called()
    assert "2 clé(s) à traduire" in output


def test_dry_run_without_api_key(environment, monkeypatch):
    monkeypatch.setattr(ilangs_translate, "get_deepl_api_key", lambda: "")
    output = run_command("--dry-run")
    assert "2 clé(s) à traduire" in output


def test_missing_api_key(environment, monkeypatch):
    _, _, save, translate = environment
    monkeypatch.setattr(ilangs_translate, "get_deepl_api_key", lambda: "")

    with pytest.raises(CommandError):
        run_command()

    save.assert_not_called()
    translate.assert_not_called()


def test_no_target_languages(environment, monkeypatch):
    _, load, _, translate = environment
    monkeypatch.setattr(ilangs_translate, "get_target_languages", lambda: [])
    run_command()

    load.assert_not_called()
    translate.assert_not_called()


def test_no_missing_translations(environment):
    data, _, save, translate = environment
    data.update({"Bienvenue": "Welcome", "Merci": "Thank you"})
    run_command()

    save.assert_not_called()
    translate.assert_not_called()


def test_empty_catalog(environment):
    data, _, save, translate = environment
    data.clear()
    run_command()

    save.assert_not_called()
    translate.assert_not_called()


def test_partial_translation(environment):
    data, _, _, translate = environment
    translate.return_value = {"Bienvenue": "Welcome"}

    with pytest.raises(CommandError):
        run_command()

    assert data["Bienvenue"] == "Welcome"
    assert not data["Merci"].strip()


def test_empty_translation_result(environment):
    _, _, save, translate = environment
    translate.return_value = {}

    with pytest.raises(CommandError):
        run_command()

    save.assert_not_called()


def test_ignore_unexpected_translation_keys(environment):
    data, _, _, translate = environment
    translate.return_value["Unexpected"] = "Unexpected text"
    run_command()

    assert "Unexpected" not in data


def test_ignore_empty_translation_values(environment):
    data, _, _, translate = environment
    translate.return_value = {"Bienvenue": "Welcome", "Merci": "   "}

    with pytest.raises(CommandError):
        run_command()

    assert data["Bienvenue"] == "Welcome"
    assert not data["Merci"].strip()


def test_storage_failure(environment):
    _, load, _, translate = environment
    load.side_effect = TranslationStorageError("Invalid JSON")

    with pytest.raises(CommandError):
        run_command()

    translate.assert_not_called()


def test_save_failure(environment):
    _, _, save, _ = environment
    save.side_effect = TranslationStorageError("Write failure")

    with pytest.raises(CommandError):
        run_command()


def test_retry_only_remaining_keys(environment):
    _, _, _, translate = environment
    translate.return_value = {"Bienvenue": "Welcome"}

    with pytest.raises(CommandError):
        run_command()

    translate.reset_mock()
    translate.return_value = {"Merci": "Thank you"}
    run_command()

    translate.assert_called_once_with(
        ["Merci"], target_lang="en", source_lang="auto",
    )


def test_global_summary(environment):
    output = run_command()
    assert "2 traduction(s), 0 clé(s) restantes" in output


def test_concurrent_translation_preserved(environment):
    data, _, _, translate = environment

    def concurrent_translation(*args, **kwargs):
        data["Bienvenue"] = "Welcome aboard"
        return {"Bienvenue": "Welcome", "Merci": "Thank you"}

    translate.side_effect = concurrent_translation
    run_command()

    assert data["Bienvenue"] == "Welcome aboard"
    assert data["Merci"] == "Thank you"