import re
from html.parser import HTMLParser


IGNORED_TAGS = frozenset({
    "script",
    "style",
    "code",
    "pre",
    "noscript",
    "svg",
})

VOID_TAGS = frozenset({
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
})

TRANSLATABLE_ATTRS = frozenset({
    "placeholder",
    "title",
    "alt",
    "aria-label",
})

DJANGO_TAG_RE = re.compile(
    r"(\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\})",
    re.DOTALL,
)

URL_RE = re.compile(
    r"(?:https?://|ftp://|www\.)\S+",
    re.IGNORECASE,
)

EMAIL_RE = re.compile(
    r"[^@\s]+@[^@\s]+\.[^@\s]+"
)


def normalize_text(text: str) -> str:
    return " ".join(text.split())


def is_translatable(text: str) -> bool:
    cleaned = normalize_text(text)

    if not cleaned:
        return False

    if DJANGO_TAG_RE.search(cleaned):
        return False

    if any(marker in cleaned for marker in ("{{", "{%", "{#")):
        return False

    if URL_RE.fullmatch(cleaned):
        return False

    if EMAIL_RE.fullmatch(cleaned):
        return False

    return any(char.isalpha() for char in cleaned)


class TemplateTextExtractor(HTMLParser):

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)

        self.texts: set[str] = set()
        self._stack: list[tuple[str, bool]] = []

    def _is_ignored(self) -> bool:
        return bool(self._stack and self._stack[-1][1])

    def _add_text(self, text: str) -> None:
        if is_translatable(text):
            self.texts.add(normalize_text(text))

    def _should_ignore(
        self,
        tag: str,
        attrs: dict[str, str | None],
    ) -> bool:
        translate = (attrs.get("translate") or "").strip().lower()

        return (
            self._is_ignored()
            or tag in IGNORED_TAGS
            or translate == "no"
        )

    def _extract_attributes(
        self,
        attrs: dict[str, str | None],
    ) -> None:
        for attr_name in TRANSLATABLE_ATTRS:
            value = attrs.get(attr_name)

            if value:
                self._add_text(value)

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        tag = tag.lower()
        attrs_dict = dict(attrs)

        ignored = self._should_ignore(tag, attrs_dict)

        if tag not in VOID_TAGS:
            self._stack.append((tag, ignored))

        if not ignored:
            self._extract_attributes(attrs_dict)

    def handle_startendtag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        tag = tag.lower()
        attrs_dict = dict(attrs)

        if not self._should_ignore(tag, attrs_dict):
            self._extract_attributes(attrs_dict)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()

        if tag in VOID_TAGS:
            return

        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                del self._stack[index:]
                break

    def handle_data(self, data: str) -> None:
        if not self._is_ignored():
            self._add_text(data)


def extract_texts(html_content: str) -> set[str]:
    extractor = TemplateTextExtractor()
    extractor.feed(html_content)
    extractor.close()

    return extractor.texts