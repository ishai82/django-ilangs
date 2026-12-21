import json
import threading
from pathlib import Path

from django.conf import settings

from django_ilangs.settings import get_locale_dir, normalize_lang

_CACHE: dict[str, dict[str, str]] = {}
_CACHE_MTIME: dict[str, float] = {}
_LOCK = threading.Lock()


def get_translation_file(lang: str) -> Path:
    """Retourne le chemin vers le fichier JSON d'une langue donnée."""
    normalized = normalize_lang(lang)
    return get_locale_dir() / f"{normalized}.json"


def load_translations(lang: str, use_cache: bool = True) -> dict[str, str]:
    """Charge le dictionnaire de traductions pour une langue."""
    normalized = normalize_lang(lang)
    file_path = get_translation_file(normalized)
    exists = file_path.exists()
    mtime = file_path.stat().st_mtime if exists else 0.0

    if use_cache and normalized in _CACHE:
        if not settings.DEBUG or _CACHE_MTIME.get(normalized) == mtime:
            return _CACHE[normalized]

    if not exists:
        data: dict[str, str] = {}
    else:
        with file_path.open("r", encoding="utf-8") as f:
            data = json.load(f)

    if use_cache:
        _CACHE[normalized] = data
        _CACHE_MTIME[normalized] = mtime

    return data


def save_translations(lang: str, data: dict[str, str]) -> Path:
    """Sauvegarde le dictionnaire JSON trié par clé (thread-safe)."""
    normalized = normalize_lang(lang)
    locale_dir = get_locale_dir()
    locale_dir.mkdir(parents=True, exist_ok=True)

    file_path = get_translation_file(normalized)
    sorted_data = dict(sorted(data.items()))

    with _LOCK:
        with file_path.open("w", encoding="utf-8") as f:
            json.dump(sorted_data, f, ensure_ascii=False, indent=2)
            f.write("\n")

        if normalized in _CACHE:
            _CACHE[normalized] = sorted_data
            _CACHE_MTIME[normalized] = file_path.stat().st_mtime

    return file_path


def merge_new_keys(lang: str, extracted_texts: set[str]) -> tuple[Path, int]:
    """Ajoute uniquement les nouvelles clés extraites sans écraser l'existant."""
    normalized = normalize_lang(lang)
    file_path = get_translation_file(normalized)
    existing = load_translations(normalized, use_cache=False)
    added = 0

    for text in extracted_texts:
        if text not in existing:
            existing[text] = ""
            added += 1

    if added > 0 or not file_path.exists():
        file_path = save_translations(normalized, existing)

    return file_path, added


def clear_cache() -> None:
    """Vide le cache mémoire des traductions."""
    with _LOCK:
        _CACHE.clear()
        _CACHE_MTIME.clear()