# django-ilangs

Internationalisation (i18n) **template-first** pour les projets Django MVT, sans polluer vos fichiers HTML avec des balises `{% trans %}` et sans dépendre de `gettext`.

`django-ilangs` lit directement `LANGUAGE_CODE` et `LANGUAGES` depuis votre `settings.py`, extrait les textes statiques de vos templates dans des fichiers JSON plats, et applique les traductions au chargement des templates via un `Loader` Django natif.

---

## Fonctionnalités (v0.1.0)

* **Zéro `{% trans %}`** dans vos templates HTML.
* **Zéro dépendance externe** (utilise uniquement la bibliothèque standard Python `html.parser` et `json`).
* **Respect des conventions Django** : lit `LANGUAGE_CODE`, `LANGUAGES` et `TEMPLATES['DIRS']`.
* **Extraction intelligente** :
  * Texte visible dans les balises HTML (`<h1>`, `<p>`, `<button>`, `<a>`, etc.).
  * Attributs traduisibles : `placeholder`, `title`, `alt`, `aria-label`.
  * Ignore automatiquement `<script>`, `<style>`, `<code>`, `<pre>`, `<noscript>`, `<svg>`, et tout élément portant l'attribut HTML5 `translate="no"`.
  * Ignore les chaînes vides, les nombres/symboles purs et les fragments contenant de la syntaxe Django (`{{ ... }}`, `{% ... %}`).
* **Stockage JSON plat et propre** (`ilangs_locale/<lang>.json`), trié par clé pour des diffs Git lisibles.
* **Fusion non destructive** : relancer le scan ajoute les nouvelles clés sans écraser vos traductions existantes.

---

## Prérequis

* Python `>= 3.10`
* Django `>= 4.2`

---

## Installation

Depuis PyPI (une fois publié) :

```bash
pip install django-ilangs
```

Ou avec `uv` :

```bash
uv pip install django-ilangs
```

En mode développement local :

```bash
uv pip install -e /chemin/vers/django-ilangs
```

---

## Configuration rapide

Dans le fichier `settings.py` de votre projet Django :

1. **Ajoutez `django_ilangs` à `INSTALLED_APPS` :**

```python
INSTALLED_APPS = [
    # ...
    "django_ilangs",
]
```

2. **Définissez la langue source et les langues cibles :**

```python
LANGUAGE_CODE = "fr"

LANGUAGES = [
    ("fr", "Français"),
    ("en", "English"),
]

# Optionnel : personnaliser le dossier de stockage (défaut : BASE_DIR / "ilangs_locale")
# ILANGS_LOCALE_DIR = BASE_DIR / "mes_traductions"
```

3. **Configurez `ILangsLoader` dans `TEMPLATES` :**

> **Important :** `APP_DIRS` doit être défini à `False` lorsque vous déclarez explicitement `loaders`.

```python
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": False,
        "OPTIONS": {
            "loaders": [
                "django_ilangs.loader.ILangsLoader",
                "django.template.loaders.app_directories.Loader",
            ],
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
```

---

## Utilisation

### 1. Scanner vos templates

```bash
python manage.py ilangs_scan
```

Cette commande parcourt tous les fichiers `.html` présents dans `TEMPLATES['DIRS']` et génère/met à jour un fichier JSON par langue cible dans `ilangs_locale/`.

Exemple de fichier `ilangs_locale/en.json` généré :

```json
{
  "Accueil": "",
  "Bienvenue sur mon site": "",
  "Envoyer": ""
}
```

### 2. Renseigner les traductions

Remplissez les valeurs dans `ilangs_locale/en.json` :

```json
{
  "Accueil": "Home",
  "Bienvenue sur mon site": "Welcome to my site",
  "Envoyer": "Send"
}
```

### 3. Tester le rendu

Dès que la langue active de Django correspond à une langue cible (via `LocaleMiddleware` ou `translation.activate("en")`), vos templates sont automatiquement servis traduits.

Les clés encore vides (`""`) ou absentes conservent leur texte source d'origine.

### Exclure un élément de la traduction

Utilisez l'attribut HTML5 standard `translate="no"` :

```html
<p translate="no">Proofiz</p>
```

---

## Architecture du package

```text
django-ilangs/
├── pyproject.toml
├── README.md
├── LICENSE
└── src/
    └── django_ilangs/
        ├── __init__.py
        ├── apps.py
        ├── settings.py
        ├── parser.py
        ├── storage.py
        ├── loader.py
        └── management/
            ├── __init__.py
            └── commands/
                ├── __init__.py
                └── ilangs_scan.py
```

### Rôle de chaque fichier

| Fichier | Rôle |
| :--- | :--- |
| `pyproject.toml` | Métadonnées du package (nom, version, dépendances, compatibilité Python/Django) pour le build et la publication PyPI. |
| `src/django_ilangs/__init__.py` | Expose la version du package (`__version__`). |
| `src/django_ilangs/apps.py` | Déclare la configuration Django (`DjangoILangsConfig`) pour `INSTALLED_APPS`. |
| `src/django_ilangs/settings.py` | Point unique de lecture de la configuration (`LANGUAGE_CODE`, `LANGUAGES`, `ILANGS_LOCALE_DIR`). |
| `src/django_ilangs/parser.py` | Logique d'extraction HTML basée sur `html.parser` : constantes partagées (`IGNORED_TAGS`, `TRANSLATABLE_ATTRS`), normalisation, filtrage (`is_translatable`) et `TemplateTextExtractor`. |
| `src/django_ilangs/storage.py` | Lecture/écriture des fichiers JSON triés (`ensure_ascii=False`), fusion non destructive (`merge_new_keys`) et cache mémoire (`_CACHE`). |
| `src/django_ilangs/loader.py` | `TemplateTranslator` (réécriture symétrique avec `parser.py`) et `ILangsLoader` (Template Loader Django qui s'exécute uniquement si la langue active diffère de la langue source). |
| `src/django_ilangs/management/commands/ilangs_scan.py` | Commande CLI `python manage.py ilangs_scan` qui scanne `TEMPLATES['DIRS']` et met à jour les fichiers JSON des langues cibles. |

### Quel fichier modifier selon le besoin ?

* **Ajouter une balise à ignorer ou un attribut à traduire** → `src/django_ilangs/parser.py` (`IGNORED_TAGS`, `TRANSLATABLE_ATTRS`). Comme `loader.py` importe ces mêmes constantes, le scan et le rendu restent synchronisés.
* **Changer la façon dont le JSON est stocké ou mis en cache** → `src/django_ilangs/storage.py`.
* **Ajouter une nouvelle option dans `settings.py`** → `src/django_ilangs/settings.py`.
* **Ajouter une option CLI (ex: `--prune`)** → `src/django_ilangs/management/commands/ilangs_scan.py`.
* **Modifier le comportement de chargement ou de traduction** → `src/django_ilangs/loader.py`.

---

## Limites connues (v0.1.0) et feuille de route

* **Texte statique uniquement** : les phrases mêlant texte et variables Django (ex: `<p>Bonjour {{ user.name }}</p>`) ne sont pas encore prises en charge.
* **Templates dans `TEMPLATES['DIRS']` uniquement** : le scan et le loader ne ciblent pas encore les dossiers `templates/` internes aux apps (`app_directories`).
* **Attribut `<html lang="...">`** : la mise à jour automatique de l'attribut `lang` sur la balise `<html>` n'est pas encore incluse.
* **Correspondance stricte des codes de langue** : `fr-fr` et `fr` sont traités comme des codes distincts.

---

## Licence

MIT