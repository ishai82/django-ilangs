import json
from pathlib import Path

from django.conf import settings

from django_ilangs.settings import get_locale_dir

_CACHE: dict[str, dict[str, str]] = {}
_CACHE_MTIME: dict[str, float] = {}


def get_translation_file(lang: str) -> Path:
    """Retourne le chemin vers le fichier JSON d'une langue donnée."""
    return get_locale_dir() / f"{lang}.json"


def load_translations(lang: str, use_cache: bool = True) -> dict[str, str]:
    """
    Charge le dictionnaire de traductions pour une langue.
    En mode DEBUG, recharge automatiquement le fichier si sa date de modification a changé.
    Retourne un dict vide si le fichier n'existe pas encore.
    """
    file_path = get_translation_file(lang)
    exists = file_path.exists()
    mtime = file_path.stat().st_mtime if exists else 0.0

    if use_cache and lang in _CACHE:
        # En production (DEBUG=False), on retourne toujours le cache.
        # En développement (DEBUG=True), on ne recharge que si le fichier a été modifié.
        if not settings.DEBUG or _CACHE_MTIME.get(lang) == mtime:
            return _CACHE[lang]

    if not exists:
        data: dict[str, str] = {}
    else:
        with file_path.open("r", encoding="utf-8") as f:
            data = json.load(f)

    if use_cache:
        _CACHE[lang] = data
        _CACHE_MTIME[lang] = mtime

    return data


def save_translations(lang: str, data: dict[str, str]) -> Path:
    """
    Sauvegarde le dictionnaire JSON trié par clé (pour des diffs Git propres).
    Crée le dossier parent si nécessaire.
    """
    locale_dir = get_locale_dir()
    locale_dir.mkdir(parents=True, exist_ok=True)

    file_path = get_translation_file(lang)
    sorted_data = dict(sorted(data.items()))

    with file_path.open("w", encoding="utf-8") as f:
        json.dump(sorted_data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # Met à jour le cache et son mtime si la langue y était déjà
    if lang in _CACHE:
        _CACHE[lang] = sorted_data
        _CACHE_MTIME[lang] = file_path.stat().st_mtime

    return file_path


def merge_new_keys(lang: str, extracted_texts: set[str]) -> tuple[Path, int]:
    """
    Ajoute uniquement les nouvelles clés extraites dans le JSON de la langue,
    sans écraser les traductions existantes.
    Retourne (chemin_du_fichier, nombre_de_nouvelles_cles).
    """
    existing = load_translations(lang, use_cache=False)
    added = 0

    for text in extracted_texts:
        if text not in existing:
            existing[text] = ""
            added += 1

    file_path = save_translations(lang, existing)
    return file_path, added


def clear_cache() -> None:
    """Vide le cache mémoire des traductions."""
    _CACHE.clear()
    _CACHE_MTIME.clear()