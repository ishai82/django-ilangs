import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from django_ilangs import storage


@pytest.fixture(autouse=True)
def locale_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(
        storage,
        "get_locale_dir",
        lambda: tmp_path,
    )

    storage.clear_cache()

    yield tmp_path

    storage.clear_cache()


def test_get_translation_file(locale_dir):
    assert storage.get_translation_file("en") == (
        locale_dir / "en.json"
    ).resolve()


def test_load_missing_file():
    assert storage.load_translations("en") == {}


def test_save_translations():
    path = storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    assert path.exists()

    assert json.loads(
        path.read_text(encoding="utf-8")
    ) == {"Bonjour": "Hello"}


def test_load_translations():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    assert storage.load_translations("en") == {
        "Bonjour": "Hello"
    }


def test_save_sorted_keys():
    path = storage.save_translations(
        "en",
        {
            "Z": "Last",
            "A": "First",
        },
    )

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    assert list(data.keys()) == ["A", "Z"]


def test_unicode_translations():
    storage.save_translations(
        "he",
        {
            "Bonjour": "שלום",
            "Merci": "תודה",
        },
    )

    assert storage.load_translations("he") == {
        "Bonjour": "שלום",
        "Merci": "תודה",
    }


def test_preserve_multiline_content():
    original = "Premier paragraphe.\n\nDeuxième paragraphe."
    translated = "First paragraph.\n\nSecond paragraph."

    storage.save_translations(
        "en",
        {original: translated},
    )

    assert storage.load_translations("en") == {
        original: translated
    }


def test_cache_returns_copy():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    translations = storage.load_translations("en")
    translations.clear()

    assert storage.load_translations("en") == {
        "Bonjour": "Hello"
    }


def test_cache_updated_after_save():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    storage.load_translations("en")

    storage.save_translations(
        "en",
        {"Bonjour": "Good morning"},
    )

    assert storage.load_translations("en") == {
        "Bonjour": "Good morning"
    }


def test_cache_detects_external_changes():
    path = storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    storage.load_translations("en")

    path.write_text(
        json.dumps({"Bonjour": "Good morning"}),
        encoding="utf-8",
    )

    assert storage.load_translations("en") == {
        "Bonjour": "Good morning"
    }


def test_cache_detects_deleted_file():
    path = storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    storage.load_translations("en")

    path.unlink()

    assert storage.load_translations("en") == {}


def test_cache_detects_new_file():
    assert storage.load_translations("en") == {}

    path = storage.get_translation_file("en")

    path.write_text(
        json.dumps({"Bonjour": "Hello"}),
        encoding="utf-8",
    )

    assert storage.load_translations("en") == {
        "Bonjour": "Hello"
    }


def test_load_without_cache():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    assert storage.load_translations(
        "en",
        use_cache=False,
    ) == {"Bonjour": "Hello"}


def test_cache_isolated_by_directory(
    tmp_path,
    monkeypatch,
):
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    storage.load_translations("en")

    monkeypatch.setattr(
        storage,
        "get_locale_dir",
        lambda: tmp_path / "other",
    )

    assert storage.load_translations("en") == {}


def test_clear_cache():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    storage.load_translations("en")
    storage.clear_cache()

    assert storage._CACHE == {}
    assert storage._CACHE_SIGNATURE == {}


def test_merge_new_keys():
    path, added = storage.merge_new_keys(
        "en",
        {"Bonjour", "Bienvenue"},
    )

    assert path.exists()
    assert added == 2

    assert storage.load_translations("en") == {
        "Bonjour": "",
        "Bienvenue": "",
    }


def test_merge_preserves_existing_translations():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    _, added = storage.merge_new_keys(
        "en",
        {"Bonjour", "Bienvenue"},
    )

    assert added == 1

    assert storage.load_translations("en") == {
        "Bonjour": "Hello",
        "Bienvenue": "",
    }


def test_merge_duplicate_keys():
    storage.merge_new_keys("en", {"Bonjour"})

    _, added = storage.merge_new_keys(
        "en",
        {"Bonjour"},
    )

    assert added == 0


def test_merge_ignores_empty_keys():
    _, added = storage.merge_new_keys(
        "en",
        {"", "   ", "Bonjour"},
    )

    assert added == 1

    assert storage.load_translations("en") == {
        "Bonjour": ""
    }


def test_merge_translations():
    storage.merge_new_keys(
        "en",
        {"Bonjour", "Bienvenue"},
    )

    _, updated = storage.merge_translations(
        "en",
        {
            "Bonjour": "Hello",
            "Bienvenue": "Welcome",
        },
    )

    assert updated == 2

    assert storage.load_translations("en") == {
        "Bonjour": "Hello",
        "Bienvenue": "Welcome",
    }


def test_merge_translations_adds_missing_keys():
    _, updated = storage.merge_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    assert updated == 1

    assert storage.load_translations("en") == {
        "Bonjour": "Hello"
    }


def test_merge_translations_preserves_existing():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    _, updated = storage.merge_translations(
        "en",
        {"Bonjour": "Good morning"},
    )

    assert updated == 0

    assert storage.load_translations("en") == {
        "Bonjour": "Hello"
    }


def test_merge_translations_overwrite():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    _, updated = storage.merge_translations(
        "en",
        {"Bonjour": "Good morning"},
        overwrite=True,
    )

    assert updated == 1

    assert storage.load_translations("en") == {
        "Bonjour": "Good morning"
    }


def test_merge_ignores_empty_translations():
    _, updated = storage.merge_translations(
        "en",
        {
            "Bonjour": "",
            "Bienvenue": "   ",
            "Merci": "Thank you",
        },
    )

    assert updated == 1

    assert storage.load_translations("en") == {
        "Merci": "Thank you"
    }


def test_merge_identical_translation():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    _, updated = storage.merge_translations(
        "en",
        {"Bonjour": "Hello"},
        overwrite=True,
    )

    assert updated == 0


def test_invalid_json():
    path = storage.get_translation_file("en")

    path.write_text(
        '{"Bonjour":',
        encoding="utf-8",
    )

    with pytest.raises(storage.TranslationStorageError):
        storage.load_translations("en")


@pytest.mark.parametrize(
    "data",
    [
        [],
        "Bonjour",
        None,
        {"Bonjour": 123},
        {"Bonjour": None},
        {"Bonjour": ["Hello"]},
    ],
)
def test_invalid_json_structure(data):
    path = storage.get_translation_file("en")

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )

    with pytest.raises(storage.TranslationStorageError):
        storage.load_translations("en")


def test_corrupted_file_is_not_overwritten():
    path = storage.get_translation_file("en")
    corrupted = '{"Bonjour":'

    path.write_text(
        corrupted,
        encoding="utf-8",
    )

    with pytest.raises(storage.TranslationStorageError):
        storage.merge_new_keys(
            "en",
            {"Bienvenue"},
        )

    assert path.read_text(
        encoding="utf-8"
    ) == corrupted


def test_atomic_write_failure(monkeypatch):
    path = storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    def fail_replace(*args, **kwargs):
        raise OSError("Simulated write failure")

    monkeypatch.setattr(
        storage.os,
        "replace",
        fail_replace,
    )

    with pytest.raises(storage.TranslationStorageError):
        storage.save_translations(
            "en",
            {"Bonjour": "Good morning"},
        )

    assert storage.load_translations(
        "en",
        use_cache=False,
    ) == {"Bonjour": "Hello"}

    assert list(path.parent.glob("*.tmp")) == []


def test_concurrent_merge_new_keys():
    def add_key(index):
        storage.merge_new_keys(
            "en",
            {f"Projet {index}"},
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(add_key, range(50)))

    translations = storage.load_translations("en")

    assert translations == {
        f"Projet {index}": ""
        for index in range(50)
    }


def test_concurrent_merge_translations():
    def add_translation(index):
        storage.merge_translations(
            "en",
            {
                f"Projet {index}": f"Project {index}",
            },
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(add_translation, range(50)))

    translations = storage.load_translations("en")

    assert translations == {
        f"Projet {index}": f"Project {index}"
        for index in range(50)
    }


def test_concurrent_reads_and_writes():
    storage.save_translations(
        "en",
        {"Bonjour": "Hello"},
    )

    def write(index):
        storage.merge_translations(
            "en",
            {f"Projet {index}": f"Project {index}"},
        )

    def read(index):
        translations = storage.load_translations(
            "en",
            use_cache=False,
        )

        assert translations["Bonjour"] == "Hello"

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [
            executor.submit(write, index)
            for index in range(30)
        ]

        futures += [
            executor.submit(read, index)
            for index in range(30)
        ]

        for future in futures:
            future.result()

    assert len(storage.load_translations("en")) == 31