"""" créer pour extraire les textes Python et les métadonnées des modèles Django. """

import ast

from django.db import models
from django.utils.functional import Promise

from django_ilangs.parser import (
    is_translatable,
    normalize_text,
)


TEXT_KEYWORDS = frozenset({
    "label",
    "help_text",
    "verbose_name",
    "verbose_name_plural",
    "placeholder",
    "title",
    "alt",
    "aria-label",
    "empty_label",
    "message",
})

TEXT_MAPPING_NAMES = frozenset({
    "labels",
    "help_texts",
    "error_messages",
    "default_error_messages",
})

TEXT_ATTRIBUTE_NAMES = frozenset({
    "label",
    "help_text",
    "empty_label",
    "verbose_name",
    "verbose_name_plural",
    "success_message",
})

TRANSLATABLE_ATTRS = frozenset({
    "placeholder",
    "title",
    "alt",
    "aria-label",
})

MESSAGE_METHODS = frozenset({
    "success",
    "error",
    "warning",
    "info",
    "debug",
})

VALIDATION_CALLS = frozenset({
    "ValidationError",
    "PermissionDenied",
    "Http404",
})

TRANSLATION_CALLS = frozenset({
    "_",
    "gettext",
    "gettext_lazy",
})


def _add_text(
    texts: set[str],
    value,
) -> None:
    if not isinstance(value, (str, Promise)):
        return

    cleaned = normalize_text(str(value))

    if is_translatable(cleaned):
        texts.add(cleaned)


def _get_call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id

    if isinstance(node, ast.Attribute):
        return node.attr

    return None


class PythonTextExtractor(ast.NodeVisitor):
    def __init__(self):
        self.texts: set[str] = set()

    def _extract_literal(self, node: ast.AST) -> None:
        if isinstance(node, ast.Constant):
            _add_text(self.texts, node.value)

        elif isinstance(node, ast.Call):
            name = _get_call_name(node.func)

            if name in TRANSLATION_CALLS and node.args:
                self._extract_literal(node.args[0])

    def _extract_mapping(self, node: ast.AST) -> None:
        if not isinstance(node, ast.Dict):
            return

        for value in node.values:
            if isinstance(value, ast.Dict):
                self._extract_mapping(value)
            else:
                self._extract_literal(value)

    def _extract_attrs(self, node: ast.AST) -> None:
        if not isinstance(node, ast.Dict):
            return

        for key, value in zip(node.keys, node.values):
            if (
                isinstance(key, ast.Constant)
                and key.value in TRANSLATABLE_ATTRS
            ):
                self._extract_literal(value)

    def _extract_assignment(
        self,
        target: ast.AST,
        value: ast.AST,
    ) -> None:
        name = _get_call_name(target)

        if name in TEXT_ATTRIBUTE_NAMES:
            self._extract_literal(value)

        elif name in TEXT_MAPPING_NAMES:
            self._extract_mapping(value)

        elif name == "attrs":
            self._extract_attrs(value)

        elif isinstance(target, ast.Subscript):
            key = target.slice

            if isinstance(key, ast.Constant):
                if key.value in TRANSLATABLE_ATTRS:
                    self._extract_literal(value)

    def visit_Call(self, node: ast.Call) -> None:
        name = _get_call_name(node.func)

        if isinstance(node.func, ast.Attribute):
            owner = _get_call_name(node.func.value)

            if (
                owner == "messages"
                and name in MESSAGE_METHODS
                and len(node.args) >= 2
            ):
                self._extract_literal(node.args[1])

            elif (
                owner == "messages"
                and name == "add_message"
                and len(node.args) >= 3
            ):
                self._extract_literal(node.args[2])

            elif name == "add_error" and len(node.args) >= 2:
                self._extract_literal(node.args[1])

        if name in VALIDATION_CALLS and node.args:
            self._extract_literal(node.args[0])

        if name in TRANSLATION_CALLS and node.args:
            self._extract_literal(node.args[0])

        for keyword in node.keywords:
            if keyword.arg in TEXT_KEYWORDS:
                self._extract_literal(keyword.value)

            elif keyword.arg in TEXT_MAPPING_NAMES:
                self._extract_mapping(keyword.value)

            elif keyword.arg == "attrs":
                self._extract_attrs(keyword.value)

        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            self._extract_assignment(
                target,
                node.value,
            )

        self.generic_visit(node)

    def visit_AnnAssign(
        self,
        node: ast.AnnAssign,
    ) -> None:
        if node.value is not None:
            self._extract_assignment(
                node.target,
                node.value,
            )

        self.generic_visit(node)

    def visit_Dict(self, node: ast.Dict) -> None:
        self._extract_attrs(node)
        self.generic_visit(node)


def extract_python_texts(content: str) -> set[str]:
    tree = ast.parse(content)

    extractor = PythonTextExtractor()
    extractor.visit(tree)

    return extractor.texts


def extract_model_metadata(
    model: type[models.Model],
) -> set[str]:
    texts: set[str] = set()

    _add_text(texts, model._meta.verbose_name)
    _add_text(texts, model._meta.verbose_name_plural)

    for field in model._meta.concrete_fields:
        _add_text(
            texts,
            getattr(field, "verbose_name", None),
        )

        _add_text(
            texts,
            getattr(field, "help_text", None),
        )

        if field.choices:
            for _, label in field.flatchoices:
                _add_text(texts, label)

        for message in field.error_messages.values():
            _add_text(texts, message)

    return texts
