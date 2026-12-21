from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from django_ilangs.parser import extract_texts, is_translatable, normalize_text
from django_ilangs.settings import get_source_language, get_target_languages
from django_ilangs.signals import extract_model_texts, get_tracked_models
from django_ilangs.storage import merge_new_keys


def get_template_dirs() -> list[Path]:
    dirs: list[Path] = []
    seen: set[Path] = set()
    base_dir = Path(settings.BASE_DIR).resolve() if hasattr(settings, "BASE_DIR") else None

    for config in getattr(settings, "TEMPLATES", []):
        for raw_dir in config.get("DIRS", []):
            path = Path(raw_dir).resolve()
            if path.exists() and path.is_dir() and path not in seen:
                dirs.append(path)
                seen.add(path)

    for app_config in apps.get_app_configs():
        app_path = Path(app_config.path).resolve()
        if base_dir and base_dir not in app_path.parents and app_path != base_dir:
            continue

        templates_dir = app_path / "templates"
        if templates_dir.exists() and templates_dir.is_dir() and templates_dir not in seen:
            dirs.append(templates_dir)
            seen.add(templates_dir)

    return dirs


class Command(BaseCommand):
    help = (
        "Scanne tous les templates HTML et les objets en base de données "
        "pour générer les clés JSON de toutes les langues cibles."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--no-models",
            action="store_true",
            help="Ne pas scanner les données enregistrées en base de données.",
        )
        parser.add_argument(
            "--translate",
            action="store_true",
            help="Lance immédiatement ilangs_translate après le scan.",
        )

    def _scan_templates(self) -> tuple[int, set[str]]:
        template_dirs = get_template_dirs()
        html_files: list[Path] = []
        for directory in template_dirs:
            html_files.extend(directory.rglob("*.html"))

        texts: set[str] = set()
        for html_file in html_files:
            content = html_file.read_text(encoding="utf-8")
            texts.update(extract_texts(content))

        return len(html_files), texts

    def _scan_models(self) -> tuple[int, int, set[str]]:
        models_list = get_tracked_models()
        texts: set[str] = set()
        total_objects = 0

        for model in models_list:
            # 1. Récupère aussi les verbose_name des champs (utiles pour les labels de formulaires)
            for field in model._meta.concrete_fields:
                vname = getattr(field, "verbose_name", None)
                if isinstance(vname, str):
                    cleaned = normalize_text(vname)
                    if cleaned and is_translatable(cleaned):
                        texts.add(cleaned)

            # 2. Récupère le contenu des instances existantes en BDD
            for instance in model.objects.all().iterator():
                texts.update(extract_model_texts(instance))
                total_objects += 1

        return len(models_list), total_objects, texts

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

        all_texts: set[str] = set()

        # Templates HTML
        tpl_count, tpl_texts = self._scan_templates()
        all_texts.update(tpl_texts)
        self.stdout.write(
            f"[Templates] {tpl_count} fichier(s) scanné(s) — {len(tpl_texts)} chaîne(s)."
        )

        # Modèles & données BDD
        if not options["no_models"]:
            model_count, obj_count, model_texts = self._scan_models()
            all_texts.update(model_texts)
            self.stdout.write(
                f"[BDD] {model_count} modèle(s), {obj_count} objet(s) scanné(s) — {len(model_texts)} chaîne(s)."
            )

        if not all_texts:
            self.stdout.write(self.style.WARNING("Aucune chaîne traduisible trouvée."))
            return

        for lang in target_langs:
            file_path, added = merge_new_keys(lang, all_texts)
            self.stdout.write(
                self.style.SUCCESS(
                    f"[{lang}] {added} nouvelle(s) clé(s) ajoutée(s) -> {file_path}"
                )
            )

        if options["translate"]:
            call_command("ilangs_translate")