import html
import re
from html.parser import HTMLParser

from django.template.loaders.filesystem import Loader as FilesystemLoader
from django.utils.translation import get_language

from django_ilangs.parser import (
    IGNORED_TAGS,
    TRANSLATABLE_ATTRS,
    is_translatable,
    normalize_text,
)
from django_ilangs.settings import get_source_language, normalize_lang
from django_ilangs.storage import load_translations


class TemplateTranslator(HTMLParser):
    """
    Reconstruit le HTML d'un template ou d'une réponse HTTP en remplaçant
    uniquement les textes et attributs traduisibles présents dans le dictionnaire.
    """

    def __init__(
        self,
        translations: dict[str, str],
        collected: set[str] | None = None,
    ) -> None:
        super().__init__(convert_charrefs=False)
        self.translations = translations
        self.collected = collected
        self._translated_values: set[str] = {
            normalize_text(html.unescape(v))
            for v in translations.values()
            if isinstance(v, str) and v.strip()
        }
        self.output: list[str] = []
        self._text_buffer: list[str] = []
        self._ignore_stack: list[bool] = []
        self._ignored_tag_depth = 0

    def _is_ignored(self) -> bool:
        return self._ignored_tag_depth > 0 or any(self._ignore_stack)

    def _translate(self, text: str) -> str | None:
        key = normalize_text(text)
        translated = self.translations.get(key)
        if translated:
            return translated

        # Tente aussi avec les entités HTML décodées (ex: "&amp;" -> "&", "&laquo;" -> "«")
        unescaped_key = normalize_text(html.unescape(text))
        if unescaped_key != key:
            translated = self.translations.get(unescaped_key)
            if translated:
                return translated

        # Collecte automatique si activée (en ignorant les valeurs déjà traduites)
        if (
            self.collected is not None
            and unescaped_key
            and unescaped_key not in self._translated_values
        ):
            self.collected.add(unescaped_key)

        return None

    def _flush_text(self) -> None:
        if not self._text_buffer:
            return

        raw_text = "".join(self._text_buffer)
        self._text_buffer.clear()

        if self._is_ignored() or not is_translatable(raw_text):
            self.output.append(raw_text)
            return

        translated = self._translate(raw_text)
        if not translated:
            self.output.append(raw_text)
            return

        # Préserve les espaces/retours à la ligne de début et de fin
        leading = raw_text[: len(raw_text) - len(raw_text.lstrip())]
        trailing = raw_text[len(raw_text.rstrip()) :]
        self.output.append(f"{leading}{translated}{trailing}")

    def _preserve_or_translate_start_tag(
        self, attrs: list[tuple[str, str | None]]
    ) -> str:
        raw_tag = self.get_starttag_text() or ""
        if self._is_ignored():
            return raw_tag

        for name, val in attrs:
            if (
                val is None
                or name.lower() not in TRANSLATABLE_ATTRS
                or not is_translatable(val)
            ):
                continue

            translated = self._translate(val)
            if not translated:
                continue

            escaped_val = html.escape(translated, quote=True)
            pattern = re.compile(
                rf'({re.escape(name)}\s*=\s*)(["\']){re.escape(val)}\2',
                re.IGNORECASE,
            )
            raw_tag = pattern.sub(rf"\1\2{escaped_val}\2", raw_tag, count=1)

        return raw_tag

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._flush_text()

        tag_lower = tag.lower()
        attrs_dict = dict(attrs)

        if tag_lower in IGNORED_TAGS:
            self._ignored_tag_depth += 1

        translate_attr = (attrs_dict.get("translate") or "").lower()
        self._ignore_stack.append(translate_attr == "no")

        self.output.append(self._preserve_or_translate_start_tag(attrs))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._flush_text()
        self.output.append(self._preserve_or_translate_start_tag(attrs))

    def handle_endtag(self, tag: str) -> None:
        self._flush_text()

        if tag.lower() in IGNORED_TAGS and self._ignored_tag_depth > 0:
            self._ignored_tag_depth -= 1

        if self._ignore_stack:
            self._ignore_stack.pop()

        self.output.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        self._text_buffer.append(data)

    def handle_entityref(self, name: str) -> None:
        self._text_buffer.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self._text_buffer.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        self._flush_text()
        self.output.append(f"<!--{data}-->")

    def handle_decl(self, decl: str) -> None:
        self._flush_text()
        self.output.append(f"<!{decl}>")

    def handle_pi(self, data: str) -> None:
        self._flush_text()
        self.output.append(f"<?{data}>")

    def close(self) -> None:
        super().close()
        self._flush_text()


def translate_template(
    html_content: str,
    translations: dict[str, str],
    collected: set[str] | None = None,
) -> str:
    """Remplace les textes traduisibles d'un HTML à partir d'un dict."""
    if not translations and collected is None:
        return html_content

    translator = TemplateTranslator(translations, collected=collected)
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
        active_lang = normalize_lang(get_language())

        if not active_lang or active_lang == get_source_language():
            return content

        translations = load_translations(active_lang)
        if not translations:
            return content

        return translate_template(content, translations)