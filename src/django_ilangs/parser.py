import re
from html.parser import HTMLParser

IGNORED_TAGS = frozenset({"script", "style", "code", "pre", "noscript", "svg"})
TRANSLATABLE_ATTRS = frozenset({"placeholder", "title", "alt", "aria-label"})
DJANGO_TAG_RE = re.compile(r"(\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\})", re.DOTALL)


def normalize_text(text: str) -> str:
    """Nettoie les espaces multiples et les retours à la ligne."""
    return " ".join(text.split())


def is_translatable(text: str) -> bool:
    """
    Détermine si une chaîne mérite d'être extraite pour traduction.
    Ignore le vide, les nombres/symboles purs et les fragments de syntaxe Django.
    """
    cleaned = normalize_text(text)
    if not cleaned:
        return False

    # Ignore tout texte contenant des variables ou tags Django (hors périmètre v0.1)
    if DJANGO_TAG_RE.search(cleaned) or "{{" in cleaned or "{%" in cleaned:
        return False

    # Ignore les chaînes sans aucune lettre (ex: "123", "© 2026", "—", "...")
    if not any(ch.isalpha() for ch in cleaned):
        return False

    return True


class TemplateTextExtractor(HTMLParser):
    """
    Extrait les textes visibles et attributs traduisibles d'un template HTML
    en ignorant les balises techniques et les éléments marqués translate="no".
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.texts: set[str] = set()
        self._ignore_stack: list[bool] = []
        self._ignored_tag_depth = 0

    def _is_ignored(self) -> bool:
        return self._ignored_tag_depth > 0 or any(self._ignore_stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        attrs_dict = dict(attrs)

        if tag_lower in IGNORED_TAGS:
            self._ignored_tag_depth += 1

        translate_attr = (attrs_dict.get("translate") or "").lower()
        self._ignore_stack.append(translate_attr == "no")

        if self._is_ignored():
            return

        for attr_name in TRANSLATABLE_ATTRS:
            val = attrs_dict.get(attr_name)
            if val and is_translatable(val):
                self.texts.add(normalize_text(val))

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in IGNORED_TAGS and self._ignored_tag_depth > 0:
            self._ignored_tag_depth -= 1

        if self._ignore_stack:
            self._ignore_stack.pop()

    def handle_data(self, data: str) -> None:
        if self._is_ignored():
            return

        if is_translatable(data):
            self.texts.add(normalize_text(data))


def extract_texts(html_content: str) -> set[str]:
    """Point d'entrée simple : retourne l'ensemble des chaînes traduisibles d'un HTML."""
    extractor = TemplateTextExtractor()
    extractor.feed(html_content)
    extractor.close()
    return extractor.texts