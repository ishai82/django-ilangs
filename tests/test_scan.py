from io import StringIO
from unittest.mock import Mock

import pytest

from django.core.management import call_command
from django.core.management.base import CommandError

from django_ilangs.management.commands import (
    ilangs_scan,
)


@pytest.fixture
def scan_environment(monkeypatch):
    monkeypatch.setattr(
        ilangs_scan,
        "get_source_language",
        lambda: "fr",
    )

    monkeypatch.setattr(
        ilangs_scan,
        "get_target_languages",
        lambda: ["en", "de"],
    )

    merge = Mock(
        return_value=("translations.json", 2),
    )

    monkeypatch.setattr(
        ilangs_scan,
        "merge_new_keys",
        merge,
    )

    monkeypatch.setattr(
        ilangs_scan.Command,
        "_scan_templates",
        lambda self: (1, {"Bonjour"}),
    )

    monkeypatch.setattr(
        ilangs_scan.Command,
        "_scan_python",
        lambda self: (1, {"Bienvenue"}),
    )

    monkeypatch.setattr(
        ilangs_scan.Command,
        "_scan_metadata",
        lambda self: (1, {"Publié"}),
    )

    monkeypatch.setattr(
        ilangs_scan.Command,
        "_scan_models",
        lambda self, database: (
            1,
            1,
            {"Mon projet"},
        ),
    )

    return merge


def test_scan_all_sources(scan_environment):
    call_command(
        "ilangs_scan",
        stdout=StringIO(),
    )

    expected = {
        "Bonjour",
        "Bienvenue",
        "Publié",
        "Mon projet",
    }

    scan_environment.assert_any_call(
        "en",
        expected,
    )

    scan_environment.assert_any_call(
        "de",
        expected,
    )

    assert scan_environment.call_count == 2


def test_scan_without_models(scan_environment):
    call_command(
        "ilangs_scan",
        "--no-models",
        stdout=StringIO(),
    )

    scan_environment.assert_any_call(
        "en",
        {"Bonjour", "Bienvenue", "Publié"},
    )


def test_scan_without_python(scan_environment):
    call_command(
        "ilangs_scan",
        "--no-python",
        stdout=StringIO(),
    )

    scan_environment.assert_any_call(
        "en",
        {"Bonjour", "Publié", "Mon projet"},
    )


def test_scan_without_templates(scan_environment):
    call_command(
        "ilangs_scan",
        "--no-templates",
        stdout=StringIO(),
    )

    scan_environment.assert_any_call(
        "en",
        {"Bienvenue", "Publié", "Mon projet"},
    )


def test_scan_without_metadata(scan_environment):
    call_command(
        "ilangs_scan",
        "--no-metadata",
        stdout=StringIO(),
    )

    scan_environment.assert_any_call(
        "en",
        {"Bonjour", "Bienvenue", "Mon projet"},
    )


def test_scan_dry_run(
    scan_environment,
    monkeypatch,
):
    load = Mock(
        return_value={"Bonjour": "Hello"},
    )

    monkeypatch.setattr(
        ilangs_scan,
        "load_translations",
        load,
    )

    output = StringIO()

    call_command(
        "ilangs_scan",
        "--dry-run",
        stdout=output,
    )

    scan_environment.assert_not_called()

    assert load.call_count == 2
    assert "3 nouvelle(s)" in output.getvalue()


def test_incompatible_options(scan_environment):
    with pytest.raises(CommandError):
        call_command(
            "ilangs_scan",
            "--dry-run",
            "--translate",
            stdout=StringIO(),
        )


def test_invalid_database(scan_environment):
    with pytest.raises(CommandError):
        call_command(
            "ilangs_scan",
            "--database",
            "unknown",
            stdout=StringIO(),
        )


def test_scan_without_target_languages(
    scan_environment,
    monkeypatch,
):
    monkeypatch.setattr(
        ilangs_scan,
        "get_target_languages",
        lambda: [],
    )

    call_command(
        "ilangs_scan",
        stdout=StringIO(),
    )

    scan_environment.assert_not_called()


def test_scan_without_texts(
    scan_environment,
):
    call_command(
        "ilangs_scan",
        "--no-models",
        "--no-python",
        "--no-templates",
        "--no-metadata",
        stdout=StringIO(),
    )

    scan_environment.assert_not_called()


def test_scan_translate(
    scan_environment,
    monkeypatch,
):
    translate = Mock()

    monkeypatch.setattr(
        ilangs_scan,
        "call_command",
        translate,
    )

    call_command(
        "ilangs_scan",
        "--translate",
        stdout=StringIO(),
    )

    translate.assert_called_once_with(
        "ilangs_translate"
    )


def test_iter_source_files(tmp_path):
    (tmp_path / "index.html").write_text(
        "<p>Bonjour</p>",
        encoding="utf-8",
    )

    (tmp_path / "detail.htm").write_text(
        "<p>Bienvenue</p>",
        encoding="utf-8",
    )

    (tmp_path / "script.py").write_text(
        'print("Bonjour")',
        encoding="utf-8",
    )

    files = list(
        ilangs_scan.iter_source_files(
            [tmp_path],
            {".html", ".htm"},
        )
    )

    assert {path.name for path in files} == {
        "index.html",
        "detail.htm",
    }


def test_ignore_migrations(tmp_path):
    migrations = tmp_path / "migrations"
    migrations.mkdir()

    (migrations / "0001_initial.py").touch()
    (tmp_path / "models.py").touch()

    files = list(
        ilangs_scan.iter_source_files(
            [tmp_path],
            {".py"},
        )
    )

    assert {path.name for path in files} == {
        "models.py",
    }


def test_ignore_duplicate_files(tmp_path):
    nested = tmp_path / "templates"
    nested.mkdir()

    (nested / "index.html").touch()

    files = list(
        ilangs_scan.iter_source_files(
            [tmp_path, nested],
            {".html"},
        )
    )

    assert len(files) == 1


def test_scan_real_template(
    tmp_path,
    monkeypatch,
):
    (tmp_path / "index.html").write_text(
        '<h1>Bienvenue</h1>'
        '<input placeholder="Votre nom">',
        encoding="utf-8",
    )

    monkeypatch.setattr(
        ilangs_scan,
        "get_template_dirs",
        lambda: [tmp_path],
    )

    count, texts = (
        ilangs_scan.Command()._scan_templates()
    )

    assert count == 1

    assert texts == {
        "Bienvenue",
        "Votre nom",
    }


def test_scan_real_python_file(
    tmp_path,
    monkeypatch,
):
    (tmp_path / "views.py").write_text(
        'messages.success(request, "Projet publié.")',
        encoding="utf-8",
    )

    monkeypatch.setattr(
        ilangs_scan,
        "get_python_dirs",
        lambda: [tmp_path],
    )

    count, texts = (
        ilangs_scan.Command()._scan_python()
    )

    assert count == 1
    assert texts == {"Projet publié."}


def test_scan_ignores_invalid_python(
    tmp_path,
    monkeypatch,
):
    (tmp_path / "invalid.py").write_text(
        "def invalid(",
        encoding="utf-8",
    )

    (tmp_path / "views.py").write_text(
        'messages.success(request, "Bonjour")',
        encoding="utf-8",
    )

    monkeypatch.setattr(
        ilangs_scan,
        "get_python_dirs",
        lambda: [tmp_path],
    )

    command = ilangs_scan.Command(
        stderr=StringIO(),
    )

    count, texts = command._scan_python()

    assert count == 1
    assert texts == {"Bonjour"}