import html
from html.parser import HTMLParser

from django.template.loaders.filesystem import Loader as FilesystemLoader
from django.utils.translation import get_language

from django_ilangs.parser import (
    IGNORED_TAGS,
    TRANSLATABLE_ATTRS,
    is_translatable,
    normalize_text,
)
from django_ilangs.settings import get_source_language
from django_ilangs.storage import load_translations


class TemplateTranslator(HTMLParser):
    """
    Reconstruit le HTML d'un template en remplaçant uniquement les textes
    et attributs traduisibles présents dans le dictionnaire de traduction.
    """

    def __init__(self, translations: dict[str, str]) -> None:
        super().__init__(convert_charrefs=False)
        self.translations = translations
        self.output: list[str] = []
        self._ignore_stack: list[bool] = []
        self._ignored_tag_depth = 0

    def _is_ignored(self) -> bool:
        return self._ignored_tag_depth > 0 or any(self._ignore_stack)

    def _translate(self, text: str) -> str | None:
        key = normalize_text(text)
        translated = self.translations.get(key)
        # Retourne None si la clé est absente ou encore vide ("")
        return translated if translated else None

    def _build_start_tag(
        self, tag: str, attrs: list[tuple[str, str | None]], is_self_closing: bool = False
    ) -> str:
        rendered_attrs: list[str] = []
        ignored = self._is_ignored()

        for name, val in attrs:
            if val is None:
                rendered_attrs.append(name)
                continue

            if (
                not ignored
                and name.lower() in TRANSLATABLE_ATTRS
                and is_translatable(val)
            ):
                translated = self._translate(val)
                if translated:
                    val = html.escape(translated, quote=True)

            rendered_attrs.append(f'{name}="{val}"')

        attrs_str = (" " + " ".join(rendered_attrs)) if rendered_attrs else ""
        closing = " /" if is_self_closing else ""
        return f"<{tag}{attrs_str}{closing}>"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        attrs_dict = dict(attrs)

        if tag_lower in IGNORED_TAGS:
            self._ignored_tag_depth += 1

        translate_attr = (attrs_dict.get("translate") or "").lower()
        self._ignore_stack.append(translate_attr == "no")

        self.output.append(self._build_start_tag(tag, attrs, is_self_closing=False))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.output.append(self._build_start_tag(tag, attrs, is_self_closing=True))

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in IGNORED_TAGS and self._ignored_tag_depth > 0:
            self._ignored_tag_depth -= 1

        if self._ignore_stack:
            self._ignore_stack.pop()

        self.output.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._is_ignored() or not is_translatable(data):
            self.output.append(data)
            return

        translated = self._translate(data)
        if not translated:
            self.output.append(data)
            return

        # Préserve les espaces/retours à la ligne de début et de fin
        leading = data[: len(data) - len(data.lstrip())]
        trailing = data[len(data.rstrip()) :]
        self.output.append(f"{leading}{translated}{trailing}")

    def handle_comment(self, data: str) -> None:
        self.output.append(f"<!--{data}-->")

    def handle_decl(self, decl: str) -> None:
        self.output.append(f"<!{decl}>")

    def handle_pi(self, data: str) -> None:
        self.output.append(f"<?{data}>")

    def handle_entityref(self, name: str) -> None:
        self.output.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.output.append(f"&#{name};")


def translate_template(html_content: str, translations: dict[str, str]) -> str:
    """Remplace les textes traduisibles d'un template à partir d'un dict."""
    if not translations:
        return html_content

    translator = TemplateTranslator(translations)
    translator.feed(html_content)
    translator.close()
    return "".join(translator.output)


class ILangsLoader(FilesystemLoader):
    """
    Template Loader Django qui applique les traductions JSON de la langue active
    au chargement du template.
    """

    def get_contents(self, origin):
        content = super().get_contents(origin)
        active_lang = get_language()

        if not active_lang or active_lang == get_source_language():
            return content

        translations = load_translations(active_lang)
        if not translations:
            return content

        return translate_template(content, translations)