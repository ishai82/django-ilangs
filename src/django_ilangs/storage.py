import json
import logging
import os
import tempfile
import threading
from pathlib import Path

from filelock import FileLock

from django_ilangs.settings import get_locale_dir, normalize_lang


logger = logging.getLogger(__name__)

LOCK_TIMEOUT = 30

_CACHE: dict[Path, dict[str, str]] = {}
_CACHE_SIGNATURE: dict[Path, tuple[int, int, int] | None] = {}

_LOCK = threading.RLock()


class TranslationStorageError(Exception):
    pass


def get_translation_file(lang: str) -> Path:
    normalized = normalize_lang(lang)

    if not normalized or not normalized.replace("-", "").isalnum():
        raise ValueError(f"Code de langue invalide : {lang}")

    return (get_locale_dir() / f"{normalized}.json").resolve()


def _get_file_lock(file_path: Path) -> FileLock:
    return FileLock(
        f"{file_path}.lock",
        timeout=LOCK_TIMEOUT,
    )


def _get_signature(
    file_path: Path,
) -> tuple[int, int, int] | None:
    try:
        stat = file_path.stat()

        return (
            stat.st_mtime_ns,
            stat.st_size,
            stat.st_ino,
        )
    except FileNotFoundError:
        return None


def _validate_translations(data: object) -> dict[str, str]:
    if not isinstance(data, dict):
        raise TranslationStorageError(
            "Le fichier de traductions doit contenir un objet JSON."
        )

    if not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in data.items()
    ):
        raise TranslationStorageError(
            "Les clés et valeurs des traductions "
            "doivent être des chaînes de caractères."
        )

    return data


def _read_translations(file_path: Path) -> dict[str, str]:
    try:
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        return _validate_translations(data)

    except FileNotFoundError:
        return {}

    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise TranslationStorageError(
            f"Fichier de traductions invalide : {file_path}"
        ) from exc

    except OSError as exc:
        raise TranslationStorageError(
            f"Impossible de lire les traductions : {file_path}"
        ) from exc


def _update_cache(
    file_path: Path,
    data: dict[str, str],
    signature: tuple[int, int, int] | None,
) -> None:
    with _LOCK:
        _CACHE[file_path] = data.copy()
        _CACHE_SIGNATURE[file_path] = signature


def _invalidate_cache(file_path: Path) -> None:
    with _LOCK:
        _CACHE.pop(file_path, None)
        _CACHE_SIGNATURE.pop(file_path, None)


def load_translations(
    lang: str,
    use_cache: bool = True,
) -> dict[str, str]:
    file_path = get_translation_file(lang)

    if not file_path.parent.exists():
        return {}

    with _get_file_lock(file_path):
        signature = _get_signature(file_path)

        if use_cache:
            with _LOCK:
                if (
                    file_path in _CACHE
                    and _CACHE_SIGNATURE.get(file_path) == signature
                ):
                    return _CACHE[file_path].copy()

        data = _read_translations(file_path)

        if use_cache:
            _update_cache(
                file_path,
                data,
                signature,
            )

        return data


def _atomic_write(
    file_path: Path,
    data: dict[str, str],
) -> None:
    sorted_data = dict(sorted(data.items()))
    temp_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=file_path.parent,
            prefix=f".{file_path.stem}_",
            suffix=".tmp",
            delete=False,
        ) as file:
            temp_path = Path(file.name)

            json.dump(
                sorted_data,
                file,
                ensure_ascii=False,
                indent=2,
            )

            file.write("\n")
            file.flush()

            os.fsync(file.fileno())

        os.replace(temp_path, file_path)

    except OSError as exc:
        raise TranslationStorageError(
            f"Impossible de sauvegarder les traductions : {file_path}"
        ) from exc

    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def save_translations(
    lang: str,
    data: dict[str, str],
) -> Path:
    file_path = get_translation_file(lang)
    validated_data = _validate_translations(data.copy())

    file_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with _get_file_lock(file_path):
        _atomic_write(file_path, validated_data)
        _invalidate_cache(file_path)

    return file_path


def merge_new_keys(
    lang: str,
    extracted_texts: set[str],
) -> tuple[Path, int]:
    file_path = get_translation_file(lang)

    file_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with _get_file_lock(file_path):
        existing = _read_translations(file_path)
        added = 0

        for text in extracted_texts:
            if not isinstance(text, str) or not text.strip():
                continue

            if text not in existing:
                existing[text] = ""
                added += 1

        if added or not file_path.exists():
            _atomic_write(file_path, existing)
            _invalidate_cache(file_path)

    return file_path, added


def merge_translations(
    lang: str,
    translations: dict[str, str],
    overwrite: bool = False,
) -> tuple[Path, int]:
    file_path = get_translation_file(lang)
    translations = _validate_translations(translations.copy())

    file_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with _get_file_lock(file_path):
        existing = _read_translations(file_path)
        updated = 0

        for source, translated in translations.items():
            if not source.strip() or not translated.strip():
                continue

            current = existing.get(source, "")

            if current == translated:
                continue

            if current.strip() and not overwrite:
                continue

            existing[source] = translated
            updated += 1

        if updated or not file_path.exists():
            _atomic_write(file_path, existing)
            _invalidate_cache(file_path)

    return file_path, updated


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()
        _CACHE_SIGNATURE.clear()