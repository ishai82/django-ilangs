import json
from pathlib import Path

from django_ilangs.settings import get_locale_dir

_CACHE: dict[str, dict[str, str]] = {}


def get_translation_file(lang: str) -> Path:
    """Retourne le chemin vers le fichier JSON d'une langue donnée."""
    return get_locale_dir() / f"{lang}.json"


def load_translations(lang: str, use_cache: bool = True) -> dict[str, str]:
    """
    Charge le dictionnaire de traductions pour une langue.
    Retourne un dict vide si le fichier n'existe pas encore.
    """
    if use_cache and lang in _CACHE:
        return _CACHE[lang]

    file_path = get_translation_file(lang)
    if not file_path.exists():
        data: dict[str, str] = {}
    else:
        with file_path.open("r", encoding="utf-8") as f:
            data = json.load(f)

    if use_cache:
        _CACHE[lang] = data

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

    # Met à jour le cache si la langue y était déjà
    if lang in _CACHE:
        _CACHE[lang] = sorted_data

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