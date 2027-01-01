import os
import sys
import tokenize
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import (
    BaseCommand,
    CommandError,
)
from django.db import connections
from django.utils.translation import override
from filelock import Timeout

from django_ilangs.extractors import (
    extract_model_metadata,
    extract_python_texts,
)
from django_ilangs.parser import extract_texts
from django_ilangs.settings import (
    get_source_language,
    get_target_languages,
)
from django_ilangs.signals import (
    extract_model_texts,
    get_tracked_models,
)
from django_ilangs.storage import (
    TranslationStorageError,
    load_translations,
    merge_new_keys,
)


IGNORED_DIRECTORIES = frozenset({
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    "migrations",
    "tests",
    "static",
    "staticfiles",
    "media",
    "site-packages",
    "dist-packages",
    "build",
    "dist",
})

IGNORED_APP_PREFIXES = (
    "django.",
    "django_ilangs",
)


def get_local_app_dirs() -> list[Path]:
    base_dir = getattr(settings, "BASE_DIR", None)

    if base_dir is None:
        return []

    base_dir = Path(base_dir).resolve()
    environment_dir = Path(sys.prefix).resolve()

    directories: set[Path] = set()

    for app_config in apps.get_app_configs():
        if app_config.name.startswith(
            IGNORED_APP_PREFIXES
        ):
            continue

        app_path = Path(app_config.path).resolve()

        if not app_path.is_relative_to(base_dir):
            continue

        relative_path = app_path.relative_to(base_dir)

        if any(
            part in IGNORED_DIRECTORIES
            for part in relative_path.parts
        ):
            continue

        if (
            sys.prefix != sys.base_prefix
            and app_path.is_relative_to(environment_dir)
        ):
            continue

        directories.add(app_path)

    return sorted(directories)


def get_template_dirs() -> list[Path]:
    directories: set[Path] = set()

    for config in getattr(settings, "TEMPLATES", []):
        for raw_dir in config.get("DIRS", []):
            path = Path(raw_dir).resolve()

            if path.is_dir():
                directories.add(path)

    for app_dir in get_local_app_dirs():
        path = app_dir / "templates"

        if path.is_dir():
            directories.add(path.resolve())

    return sorted(directories)


def get_python_dirs() -> list[Path]:
    directories = set(get_local_app_dirs())

    base_dir = getattr(settings, "BASE_DIR", None)

    for raw_dir in getattr(
        settings,
        "ILANGS_PYTHON_DIRS",
        [],
    ):
        path = Path(raw_dir)

        if not path.is_absolute() and base_dir:
            path = Path(base_dir) / path

        path = path.resolve()

        if path.is_dir():
            directories.add(path)

    return sorted(directories)


def iter_source_files(
    directories: list[Path],
    extensions: set[str],
):
    seen: set[Path] = set()

    for directory in directories:
        for root, dirs, files in os.walk(
            directory,
            followlinks=False,
        ):
            dirs[:] = sorted(
                name
                for name in dirs
                if name not in IGNORED_DIRECTORIES
                and not name.startswith(".")
            )

            for filename in sorted(files):
                path = Path(root) / filename

                if path.suffix.lower() not in extensions:
                    continue

                if path.is_symlink():
                    continue

                path = path.resolve()

                if path in seen:
                    continue

                seen.add(path)
                yield path


class Command(BaseCommand):
    help = (
        "Scanne les templates HTML, les textes Python, "
        "les métadonnées Django et les contenus en base "
        "de données pour générer les clés JSON."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--no-models",
            action="store_true",
            help="Ne pas scanner les objets en base de données.",
        )

        parser.add_argument(
            "--no-python",
            action="store_true",
            help="Ne pas scanner les fichiers Python.",
        )

        parser.add_argument(
            "--no-templates",
            action="store_true",
            help="Ne pas scanner les templates HTML.",
        )

        parser.add_argument(
            "--no-metadata",
            action="store_true",
            help="Ne pas scanner les métadonnées des modèles.",
        )

        parser.add_argument(
            "--database",
            default="default",
            help="Alias de la base de données à scanner.",
        )

        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simule le scan sans modifier les fichiers JSON.",
        )

        parser.add_argument(
            "--translate",
            action="store_true",
            help="Lance ilangs_translate après le scan.",
        )

    def _scan_templates(self) -> tuple[int, set[str]]:
        texts: set[str] = set()
        count = 0

        for path in iter_source_files(
            get_template_dirs(),
            {".html", ".htm"},
        ):
            try:
                content = path.read_text(
                    encoding="utf-8-sig",
                )

                texts.update(extract_texts(content))
                count += 1

            except (OSError, UnicodeError) as exc:
                self.stderr.write(
                    self.style.WARNING(
                        f"[Templates] Fichier ignoré : "
                        f"{path} ({type(exc).__name__})"
                    )
                )

        return count, texts

    def _scan_python(self) -> tuple[int, set[str]]:
        texts: set[str] = set()
        count = 0

        for path in iter_source_files(
            get_python_dirs(),
            {".py"},
        ):
            try:
                with tokenize.open(str(path)) as file:
                    content = file.read()

                texts.update(
                    extract_python_texts(content)
                )

                count += 1

            except (
                OSError,
                UnicodeError,
                SyntaxError,
            ) as exc:
                self.stderr.write(
                    self.style.WARNING(
                        f"[Python] Fichier ignoré : "
                        f"{path} ({type(exc).__name__})"
                    )
                )

        return count, texts

    def _scan_metadata(self) -> tuple[int, set[str]]:
        models_list = get_tracked_models()
        texts: set[str] = set()

        for model in models_list:
            texts.update(
                extract_model_metadata(model)
            )

        return len(models_list), texts

    def _scan_models(
        self,
        database: str = "default",
    ) -> tuple[int, int, set[str]]:
        models_list = get_tracked_models()

        texts: set[str] = set()
        total_objects = 0

        for model in models_list:
            queryset = (
                model._default_manager
                .using(database)
                .all()
            )

            for instance in queryset.iterator(
                chunk_size=500,
            ):
                texts.update(
                    extract_model_texts(instance)
                )

                total_objects += 1

        return len(models_list), total_objects, texts

    def _save_keys(
        self,
        lang: str,
        texts: set[str],
        dry_run: bool,
    ) -> None:
        try:
            if dry_run:
                existing = load_translations(
                    lang,
                    use_cache=False,
                )

                missing = texts.difference(existing)

                self.stdout.write(
                    f"[{lang}] {len(missing)} "
                    f"nouvelle(s) clé(s) à ajouter."
                )

                return

            file_path, added = merge_new_keys(
                lang,
                texts,
            )

            self.stdout.write(
                self.style.SUCCESS(
                    f"[{lang}] {added} nouvelle(s) "
                    f"clé(s) ajoutée(s) -> {file_path}"
                )
            )

        except (
            TranslationStorageError,
            Timeout,
            OSError,
        ) as exc:
            raise CommandError(
                f"Impossible de traiter la langue "
                f"'{lang}' ({type(exc).__name__})."
            ) from exc

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        database = options["database"]

        if dry_run and options["translate"]:
            raise CommandError(
                "--dry-run et --translate "
                "ne peuvent pas être utilisés ensemble."
            )

        if (
            not options["no_models"]
            and database not in connections
        ):
            raise CommandError(
                f"Base de données inconnue : {database}"
            )

        source_lang = get_source_language()

        target_langs = list(
            dict.fromkeys(get_target_languages())
        )

        if not target_langs:
            self.stdout.write(
                self.style.WARNING(
                    "Aucune langue cible trouvée "
                    "dans settings.LANGUAGES."
                )
            )
            return

        all_texts: set[str] = set()

        self.stdout.write(
            f"Langue source : {source_lang}"
        )

        self.stdout.write(
            f"Langues cibles : {', '.join(target_langs)}"
        )

        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    "Mode simulation : aucune écriture JSON."
                )
            )

        with override(source_lang):
            if not options["no_templates"]:
                count, texts = self._scan_templates()

                all_texts.update(texts)

                self.stdout.write(
                    f"[Templates] {count} fichier(s), "
                    f"{len(texts)} chaîne(s)."
                )

            if not options["no_python"]:
                count, texts = self._scan_python()

                all_texts.update(texts)

                self.stdout.write(
                    f"[Python] {count} fichier(s), "
                    f"{len(texts)} chaîne(s)."
                )

            if not options["no_metadata"]:
                count, texts = self._scan_metadata()

                all_texts.update(texts)

                self.stdout.write(
                    f"[Métadonnées] {count} modèle(s), "
                    f"{len(texts)} chaîne(s)."
                )

            if not options["no_models"]:
                count, objects, texts = self._scan_models(
                    database
                )

                all_texts.update(texts)

                self.stdout.write(
                    f"[BDD] {count} modèle(s), "
                    f"{objects} objet(s), "
                    f"{len(texts)} chaîne(s)."
                )

        if not all_texts:
            self.stdout.write(
                self.style.WARNING(
                    "Aucune chaîne traduisible trouvée."
                )
            )
            return

        self.stdout.write(
            f"Total : {len(all_texts)} chaîne(s) unique(s)."
        )

        for lang in target_langs:
            self._save_keys(
                lang,
                all_texts,
                dry_run,
            )

        if options["translate"]:
            call_command("ilangs_translate")