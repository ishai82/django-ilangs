from django.core.management.base import BaseCommand

from django_ilangs.settings import get_deepl_api_key, get_target_languages, normalize_lang
from django_ilangs.storage import load_translations, save_translations
from django_ilangs.translator import translate_texts


class Command(BaseCommand):
    help = "traduit automatiquement les clés encore vides dans les fichiers JSON via DeepL."

    def add_arguments(self, parser):
        parser.add_argument(
            "--lang",
            type=str,
            help="Limiter la traduction à une seule langue cible (ex: en, es, de).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Affiche ce qui serait traduit sans modifier les fichiers JSON.",
        )

    def handle(self, *args, **options):
        if not get_deepl_api_key():
            self.stderr.write(
                self.style.ERROR(
                    "ILANGS_DEEPL_API_KEY n'est pas configurée dans settings.py "
                    "(ou la variable d'environnement DEEPL_API_KEY est vide)."
                )
            )
            return

        if options["lang"]:
            target_langs = [normalize_lang(options["lang"])]
        else:
            target_langs = list(get_target_languages())

        if not target_langs:
            self.stdout.write(self.style.WARNING("Aucune langue cible configurée."))
            return

        dry_run = options["dry_run"]

        for lang in target_langs:
            data = load_translations(lang, use_cache=False)
            missing = [key for key, value in data.items() if not value]

            if not missing:
                self.stdout.write(f"[{lang}] Aucune clé vide à traduire.")
                continue

            if dry_run:
                self.stdout.write(
                    self.style.WARNING(
                        f"[{lang}] (dry-run) {len(missing)} clé(s) seraient traduites."
                    )
                )
                continue

            self.stdout.write(f"[{lang}] Traduction de {len(missing)} clé(s)...")
            translated_map = translate_texts(missing, lang)

            if not translated_map:
                self.stdout.write(
                    self.style.WARNING(
                        f"[{lang}] Aucune traduction récupérée (langue non supportée ou erreur API)."
                    )
                )
                continue

            updated = 0
            for src, translated in translated_map.items():
                if not data.get(src):
                    data[src] = translated
                    updated += 1

            if updated:
                save_translations(lang, data)
                self.stdout.write(
                    self.style.SUCCESS(f"[{lang}] {updated} clé(s) traduite(s) et sauvegardée(s).")
                )
            else:
                self.stdout.write(f"[{lang}] Rien à mettre à jour.")