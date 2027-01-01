import html
import logging
import re
from html.parser import HTMLParser

from django.template.loaders.filesystem import Loader as FilesystemLoader
from django.utils.translation import get_language

from django_ilangs.parser import (
    DJANGO_TAG_RE,
    IGNORED_TAGS,
    TRANSLATABLE_ATTRS,
    VOID_TAGS,
    is_translatable,
    normalize_text,
)
from django_ilangs.settings import (
    get_source_language,
    normalize_lang,
)
from django_ilangs.storage import (
    TranslationStorageError,
    load_translations,
)


logger = logging.getLogger(__name__)


ATTRIBUTE_RE = re.compile(
    r"""(?P<name>[^\s"'<>/=]+)"""
    r"""(?:\s*=\s*"""
    r"""(?P<value>"[^"]*"|'[^']*'|[^\s"'=<>`]+))?"""
)

TAG_NAME_RE = re.compile(r"<[^\s/>]+")


class TemplateTranslator(HTMLParser):
    def __init__(
        self,
        translations: dict[str, str],
        collected: set[str] | None = None,
    ) -> None:
        super().__init__(convert_charrefs=False)

        self.translations = translations
        self.collected = collected

        self._translated_values: set[str] = {
            normalize_text(html.unescape(value))
            for value in translations.values()
            if isinstance(value, str) and value.strip()
        }

        self.output: list[str] = []
        self._text_buffer: list[str] = []
        self._stack: list[tuple[str, bool]] = []

    def _is_ignored(self) -> bool:
        return bool(
            self._stack and self._stack[-1][1]
        )

    def _should_ignore(
        self,
        tag: str,
        attrs: dict[str, str | None],
    ) -> bool:
        translate = (
            attrs.get("translate") or ""
        ).strip().lower()

        return (
            self._is_ignored()
            or tag in IGNORED_TAGS
            or translate == "no"
        )

    def _get_candidate_keys(
        self,
        text: str,
    ) -> list[str]:
        decoded = html.unescape(text)

        return list(
            dict.fromkeys([
                decoded,
                text,
                decoded.strip(),
                text.strip(),
                normalize_text(decoded),
                normalize_text(text),
            ])
        )

    def _translate(
        self,
        text: str,
    ) -> tuple[str, str] | None:
        for key in self._get_candidate_keys(text):
            translated = self.translations.get(key)

            if isinstance(translated, str) and translated.strip():
                return key, translated

        if self.collected is not None:
            key = normalize_text(
                html.unescape(text)
            )

            if (
                is_translatable(key)
                and key not in self._translated_values
            ):
                self.collected.add(key)

        return None

    def _escape_translation(
        self,
        translated: str,
        quote: bool = False,
    ) -> str:
        escaped = html.escape(
            translated,
            quote=quote,
        )

        return (
            escaped
            .replace("{", "&#123;")
            .replace("}", "&#125;")
        )

    def _flush_text(self) -> None:
        if not self._text_buffer:
            return

        raw_text = "".join(self._text_buffer)
        self._text_buffer.clear()

        decoded = html.unescape(raw_text)

        if (
            self._is_ignored()
            or not is_translatable(decoded)
        ):
            self.output.append(raw_text)
            return

        result = self._translate(raw_text)

        if result is None:
            self.output.append(raw_text)
            return

        key, translated = result

        escaped = self._escape_translation(
            translated
        )

        if key in (raw_text, decoded):
            self.output.append(escaped)
            return

        leading = raw_text[
            :len(raw_text) - len(raw_text.lstrip())
        ]

        trailing = raw_text[
            len(raw_text.rstrip()):
        ]

        self.output.append(
            f"{leading}{escaped}{trailing}"
        )

    def _translate_start_tag(
        self,
        raw_tag: str,
    ) -> str:
        if DJANGO_TAG_RE.search(raw_tag):
            return raw_tag

        tag_match = TAG_NAME_RE.match(raw_tag)

        if tag_match is None:
            return raw_tag

        prefix = raw_tag[:tag_match.end()]
        attributes = raw_tag[tag_match.end():]

        def replace_attribute(
            match: re.Match,
        ) -> str:
            name = match.group("name")
            raw_value = match.group("value")

            if (
                name.lower() not in TRANSLATABLE_ATTRS
                or raw_value is None
            ):
                return match.group(0)

            if raw_value.startswith(("'", '"')):
                quote = raw_value[0]
                value = raw_value[1:-1]
            else:
                quote = '"'
                value = raw_value

            decoded = html.unescape(value)

            if not is_translatable(decoded):
                return match.group(0)

            result = self._translate(value)

            if result is None:
                return match.group(0)

            _, translated = result

            escaped = self._escape_translation(
                translated,
                quote=True,
            )

            return f"{name}={quote}{escaped}{quote}"

        translated_attributes = ATTRIBUTE_RE.sub(
            replace_attribute,
            attributes,
        )

        return prefix + translated_attributes

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        self._flush_text()

        tag = tag.lower()
        raw_tag = self.get_starttag_text() or ""

        ignored = self._should_ignore(
            tag,
            dict(attrs),
        )

        if tag not in VOID_TAGS:
            self._stack.append(
                (tag, ignored)
            )

        if ignored:
            self.output.append(raw_tag)
            return

        self.output.append(
            self._translate_start_tag(raw_tag)
        )

    def handle_startendtag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        self._flush_text()

        raw_tag = self.get_starttag_text() or ""

        if self._should_ignore(
            tag.lower(),
            dict(attrs),
        ):
            self.output.append(raw_tag)
            return

        self.output.append(
            self._translate_start_tag(raw_tag)
        )

    def handle_endtag(
        self,
        tag: str,
    ) -> None:
        self._flush_text()

        tag = tag.lower()

        if tag not in VOID_TAGS:
            for index in range(
                len(self._stack) - 1,
                -1,
                -1,
            ):
                if self._stack[index][0] == tag:
                    del self._stack[index:]
                    break

        self.output.append(f"</{tag}>")

    def handle_data(
        self,
        data: str,
    ) -> None:
        self._text_buffer.append(data)

    def handle_entityref(
        self,
        name: str,
    ) -> None:
        self._text_buffer.append(f"&{name};")

    def handle_charref(
        self,
        name: str,
    ) -> None:
        self._text_buffer.append(f"&#{name};")

    def handle_comment(
        self,
        data: str,
    ) -> None:
        self._flush_text()
        self.output.append(f"<!--{data}-->")

    def handle_decl(
        self,
        decl: str,
    ) -> None:
        self._flush_text()
        self.output.append(f"<!{decl}>")

    def handle_pi(
        self,
        data: str,
    ) -> None:
        self._flush_text()
        self.output.append(f"<?{data}>")

    def unknown_decl(
        self,
        data: str,
    ) -> None:
        self._flush_text()
        self.output.append(f"<![{data}]>")

    def close(self) -> None:
        super().close()
        self._flush_text()


def translate_template(
    html_content: str,
    translations: dict[str, str],
    collected: set[str] | None = None,
) -> str:
    if not translations and collected is None:
        return html_content

    translator = TemplateTranslator(
        translations,
        collected=collected,
    )

    translator.feed(html_content)
    translator.close()

    return "".join(translator.output)


class ILangsLoader(FilesystemLoader):
    def get_contents(self, origin):
        content = super().get_contents(origin)

        active_language = get_language()

        if not active_language:
            return content

        active_lang = normalize_lang(
            active_language
        )

        source_lang = normalize_lang(
            get_source_language()
        )

        if active_lang == source_lang:
            return content

        if DJANGO_TAG_RE.search(content):
            return content

        try:
            translations = load_translations(
                active_lang
            )

            if not translations:
                return content

            return translate_template(
                content,
                translations,
            )

        except (TranslationStorageError, OSError) as exc:
            logger.warning(
                "django-ilangs: impossible de traduire "
                "le template pour %s (%s).",
                active_lang,
                type(exc).__name__,
            )

            return content