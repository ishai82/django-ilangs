from django.core.management.base import BaseCommand, CommandError
from filelock import Timeout

from django_ilangs.settings import (
    get_deepl_api_key, get_target_languages, normalize_lang,
)
from django_ilangs.storage import (
    TranslationStorageError, load_translations, merge_translations,
)
from django_ilangs.translator import translate_texts


class Command(BaseCommand):
    help = "Traduit automatiquement les clés JSON encore vides via DeepL."

    def add_arguments(self, parser):
        parser.add_argument(
            "--lang", type=str,
            help="Limiter la traduction à une langue cible.",
        )
        parser.add_argument(
            "--source", type=str, default="auto",
            help="Langue source des textes (auto par défaut).",
        )
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Simule la traduction sans appeler DeepL ni modifier les JSON.",
        )

    def _get_languages(self, lang):
        supported = list(dict.fromkeys(
            normalize_lang(code) for code in get_target_languages()
        ))
        if not lang:
            return supported

        normalized = normalize_lang(lang)
        if normalized not in supported:
            raise CommandError(f"Langue cible non configurée : '{lang}'.")
        return [normalized]

    def _translate_language(self, lang, source, dry_run):
        data = load_translations(lang, use_cache=False)
        missing = sorted(key for key, value in data.items() if not value.strip())

        if not missing:
            self.stdout.write(f"[{lang}] Aucune clé vide à traduire.")
            return 0, 0

        if dry_run:
            self.stdout.write(f"[{lang}] {len(missing)} clé(s) à traduire.")
            return 0, len(missing)

        if not get_deepl_api_key():
            raise CommandError("ILANGS_DEEPL_API_KEY n'est pas configurée.")

        self.stdout.write(f"[{lang}] Traduction de {len(missing)} clé(s)...")
        translated = translate_texts(missing, target_lang=lang, source_lang=source)
        translated = {
            key: translated[key] for key in missing
            if key in translated and translated[key].strip()
        }

        updated = 0
        if translated:
            _, updated = merge_translations(lang, translated, overwrite=False)

        current = load_translations(lang, use_cache=False)
        remaining = sum(not current.get(key, "").strip() for key in missing)

        self.stdout.write(self.style.SUCCESS(
            f"[{lang}] {updated} traduction(s) enregistrée(s)."
        ))
        if remaining:
            self.stderr.write(self.style.WARNING(
                f"[{lang}] {remaining} clé(s) restent à traduire."
            ))
        return updated, remaining

    def handle(self, *args, **options):
        languages = self._get_languages(options["lang"])
        dry_run = options["dry_run"]
        source = options["source"]
        total_updated, total_remaining = 0, 0
        failed_languages = []

        if not languages:
            self.stdout.write(self.style.WARNING("Aucune langue cible configurée."))
            return

        for lang in languages:
            try:
                updated, remaining = self._translate_language(lang, source, dry_run)
                total_updated += updated
                total_remaining += remaining
            except (TranslationStorageError, Timeout, OSError) as exc:
                failed_languages.append(lang)
                self.stderr.write(f"[{lang}] Échec : {type(exc).__name__}.")

        if dry_run:
            self.stdout.write(f"Simulation : {total_remaining} clé(s) à traduire.")
        else:
            self.stdout.write(
                f"Bilan : {total_updated} traduction(s), {total_remaining} clé(s) restantes."
            )

        if failed_languages:
            raise CommandError(f"Langues en échec : {', '.join(failed_languages)}.")
        if total_remaining and not dry_run:
            raise CommandError("Certaines traductions n'ont pas pu être récupérées.")