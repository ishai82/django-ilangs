from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from django_ilangs.parser import extract_texts
from django_ilangs.settings import get_source_language, get_target_languages
from django_ilangs.storage import merge_new_keys


def get_template_dirs() -> list[Path]:
    """Retourne les dossiers uniques configurés dans TEMPLATES['DIRS']."""
    dirs: list[Path] = []
    seen: set[Path] = set()

    for config in getattr(settings, "TEMPLATES", []):
        for raw_dir in config.get("DIRS", []):
            path = Path(raw_dir).resolve()
            if path.exists() and path.is_dir() and path not in seen:
                dirs.append(path)
                seen.add(path)

    return dirs


class Command(BaseCommand):
    help = "Scanne les templates HTML dans TEMPLATES['DIRS'] et met à jour les fichiers JSON de traduction."

    def handle(self, *args, **options):
        source_lang = get_source_language()
        target_langs = get_target_languages()

        if not target_langs:
            self.stdout.write(
                self.style.WARNING(
                    f"Aucune langue cible trouvée dans settings.LANGUAGES "
                    f"(langue source actuelle : '{source_lang}')."
                )
            )
            return

        template_dirs = get_template_dirs()
        if not template_dirs:
            self.stdout.write(
                self.style.WARNING("Aucun dossier valide trouvé dans settings.TEMPLATES['DIRS'].")
            )
            return

        html_files: list[Path] = []
        for directory in template_dirs:
            html_files.extend(directory.rglob("*.html"))

        if not html_files:
            self.stdout.write(self.style.WARNING("Aucun fichier .html trouvé."))
            return

        all_texts: set[str] = set()
        for html_file in html_files:
            content = html_file.read_text(encoding="utf-8")
            all_texts.update(extract_texts(content))

        self.stdout.write(
            f"{len(html_files)} template(s) scanné(s) — {len(all_texts)} chaîne(s) extraite(s)."
        )

        for lang in target_langs:
            file_path, added = merge_new_keys(lang, all_texts)
            self.stdout.write(
                self.style.SUCCESS(
                    f"[{lang}] {added} nouvelle(s) clé(s) ajoutée(s) -> {file_path}"
                )
            )