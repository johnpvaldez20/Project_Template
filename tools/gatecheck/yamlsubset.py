#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""YAML subset used by the workflows and the issue form.

The subset covers comments, block mappings, block sequences, flow sequences
of scalars, plain scalars, quoted scalars, the literal block `|`, integers,
true, false, and null. Text outside that subset is an error.
The key `on` stays the text `on`.
"""

from __future__ import annotations

from typing import Any


class YamlSubsetError(ValueError):
    """The text is outside the YAML subset."""


def load(text: str) -> Any:
    """Parse one YAML document in the subset."""
    parser = _Parser(text)
    return parser.parse()


class _Parser:
    def __init__(self, text: str) -> None:
        self.raw = text.splitlines()
        self.index = 0

    def parse(self) -> Any:
        self._skip()
        if self.index >= len(self.raw):
            raise YamlSubsetError("empty document")
        first = _strip_comment(self.raw[self.index].lstrip(" "))
        if first in ("---", "..."):
            raise YamlSubsetError(f"line {self.index + 1}: document marker is not in the subset")
        value = self._node(self._indent(self.raw[self.index]))
        self._skip()
        if self.index < len(self.raw):
            raise YamlSubsetError(f"line {self.index + 1}: unexpected indent")
        return value

    def _node(self, indent: int) -> Any:
        line = self._content()
        if line.startswith("- ") or line == "-":
            return self._sequence(indent)
        return self._mapping(indent)

    def _mapping(self, indent: int) -> dict[str, Any]:
        data: dict[str, Any] = {}
        while self._more_at(indent):
            key, value = self._pair(indent)
            if key in data:
                raise YamlSubsetError(f"line {self.index}: duplicate key {key}")
            data[key] = value
        if not data:
            raise YamlSubsetError(f"line {self.index + 1}: expected a mapping")
        return data

    def _pair(self, indent: int) -> tuple[str, Any]:
        number = self.index + 1
        line = self._take(indent)
        key, rest = _split_key(line, number)
        return key, self._value(rest, indent, number)

    def _sequence(self, indent: int) -> list[Any]:
        items: list[Any] = []
        while self._more_at(indent):
            items.append(self._item(indent))
        if not items:
            raise YamlSubsetError(f"line {self.index + 1}: expected a sequence")
        return items

    def _item(self, indent: int) -> Any:
        number = self.index + 1
        line = self._take(indent)
        rest = line[1:].lstrip() if line.startswith("-") else line
        if rest == "":
            return self._nested(indent, number)
        if _is_key(rest):
            return self._item_mapping(rest, indent, number)
        return self._value(rest, indent, number)

    def _item_mapping(self, first: str, indent: int, number: int) -> dict[str, Any]:
        key, rest = _split_key(first, number)
        data = {key: self._value(rest, indent, number)}
        child = indent + 2
        while self._more_at(child) and not self._content().startswith("-"):
            next_key, value = self._pair(child)
            if next_key in data:
                raise YamlSubsetError(f"line {self.index}: duplicate key {next_key}")
            data[next_key] = value
        return data

    def _value(self, rest: str, indent: int, number: int) -> Any:
        if rest == "":
            return self._nested(indent, number)
        if rest == "|":
            return self._literal(indent)
        _reject_form(rest, number)
        if rest.startswith("["):
            return _flow_sequence(rest, number)
        return _scalar(rest, number)

    def _nested(self, indent: int, number: int) -> Any:
        self._skip()
        if self.index >= len(self.raw):
            return None
        next_indent = self._indent(self.raw[self.index])
        if next_indent <= indent:
            return None
        return self._node(next_indent)

    def _literal(self, indent: int) -> str:
        lines: list[str] = []
        block_indent: int | None = None
        while self.index < len(self.raw):
            raw = self.raw[self.index]
            if raw.strip() == "":
                lines.append("")
                self.index += 1
                continue
            current = self._indent(raw)
            if current <= indent:
                break
            if block_indent is None:
                block_indent = current
            if current < block_indent:
                break
            lines.append(raw[block_indent:])
            self.index += 1
        while lines and lines[-1] == "":
            lines.pop()
        if not lines:
            return ""
        return "\n".join(lines) + "\n"

    def _more_at(self, indent: int) -> bool:
        self._skip()
        if self.index >= len(self.raw):
            return False
        current = self._indent(self.raw[self.index])
        if current < indent:
            return False
        if current > indent:
            raise YamlSubsetError(f"line {self.index + 1}: unexpected indent")
        return True

    def _content(self) -> str:
        return _strip_comment(self.raw[self.index][self._indent(self.raw[self.index]) :])

    def _take(self, indent: int) -> str:
        raw = self.raw[self.index]
        current = self._indent(raw)
        if current != indent:
            raise YamlSubsetError(f"line {self.index + 1}: unexpected indent")
        self.index += 1
        return _strip_comment(raw[current:])

    def _skip(self) -> None:
        while self.index < len(self.raw) and _blank_or_comment(self.raw[self.index]):
            self.index += 1

    def _indent(self, raw: str) -> int:
        count = 0
        for char in raw:
            if char == " ":
                count += 1
                continue
            if char == "\t":
                raise YamlSubsetError(f"line {self.index + 1}: tab indent is not in the subset")
            break
        return count


def _blank_or_comment(raw: str) -> bool:
    stripped = raw.lstrip(" ")
    return stripped == "" or stripped.startswith("#")


def _strip_comment(line: str) -> str:
    quote = ""
    index = 0
    while index < len(line):
        char = line[index]
        quote, consumed = _quote_step(quote, char, line, index)
        if consumed:
            index += 2
            continue
        if _comment_starts(quote, char, line, index):
            return line[:index].rstrip()
        index += 1
    return line.rstrip()


def _quote_step(quote: str, char: str, line: str, index: int) -> tuple[str, bool]:
    if quote == '"' and char == "\\" and index + 1 < len(line):
        return quote, True
    if char in ("'", '"') and quote in ("", char):
        return ("" if quote == char else char), False
    return quote, False


def _comment_starts(quote: str, char: str, line: str, index: int) -> bool:
    if quote or char != "#":
        return False
    return index == 0 or line[index - 1].isspace()


def _is_key(text: str) -> bool:
    if text.startswith(("'", '"')):
        return False
    return ": " in text or text.endswith(":")


def _split_key(line: str, number: int) -> tuple[str, str]:
    if line.startswith(("'", '"')):
        raise YamlSubsetError(f"line {number}: quoted key is not in the subset")
    if ": " in line:
        key, rest = line.split(": ", 1)
        return _plain_key(key, number), rest
    if line.endswith(":"):
        return _plain_key(line[:-1], number), ""
    raise YamlSubsetError(f"line {number}: expected a mapping key")


def _plain_key(key: str, number: int) -> str:
    if key == "" or key.strip() != key or ":" in key:
        raise YamlSubsetError(f"line {number}: invalid mapping key")
    _reject_form(key, number)
    return key


def _reject_form(text: str, number: int) -> None:
    if text.startswith("&"):
        raise YamlSubsetError(f"line {number}: anchor is not in the subset")
    if text.startswith("*"):
        raise YamlSubsetError(f"line {number}: alias is not in the subset")
    if text.startswith("!"):
        raise YamlSubsetError(f"line {number}: tag is not in the subset")
    if text.startswith("{"):
        raise YamlSubsetError(f"line {number}: flow mapping is not in the subset")
    if text.startswith(">"):
        raise YamlSubsetError(f"line {number}: folded block is not in the subset")
    if text in ("---", "..."):
        raise YamlSubsetError(f"line {number}: document marker is not in the subset")
    if text.startswith("|") and text != "|":
        raise YamlSubsetError(f"line {number}: block scalar form is not in the subset")


def _flow_sequence(text: str, number: int) -> list[Any]:
    if not text.endswith("]"):
        raise YamlSubsetError(f"line {number}: flow sequence is not closed")
    inner = text[1:-1].strip()
    if inner == "":
        return []
    if "[" in inner or "{" in inner:
        raise YamlSubsetError(f"line {number}: nested flow is not in the subset")
    return [_scalar(item.strip(), number) for item in _split_flow(inner, number)]


def _split_flow(inner: str, number: int) -> list[str]:
    items: list[str] = []
    current: list[str] = []
    quote = ""
    for char in inner:
        quote = _toggle_quote(quote, char)
        if char == "," and quote == "":
            items.append("".join(current))
            current = []
            continue
        current.append(char)
    if quote:
        raise YamlSubsetError(f"line {number}: quoted scalar is not closed")
    items.append("".join(current))
    return items


def _toggle_quote(quote: str, char: str) -> str:
    if char not in ("'", '"'):
        return quote
    if quote in ("", char):
        return "" if quote == char else char
    return quote


def _scalar(text: str, number: int) -> Any:
    if text.startswith('"'):
        return _double(text, number)
    if text.startswith("'"):
        return _single(text, number)
    _reject_form(text, number)
    if text in ("true", "True", "TRUE"):
        return True
    if text in ("false", "False", "FALSE"):
        return False
    if text in ("null", "Null", "NULL", "~"):
        return None
    if _is_int(text):
        return int(text)
    return text


def _double(text: str, number: int) -> str:
    if len(text) < 2 or not text.endswith('"'):
        raise YamlSubsetError(f"line {number}: quoted scalar is not closed")
    body = text[1:-1]
    out: list[str] = []
    index = 0
    while index < len(body):
        if body[index] == "\\" and index + 1 < len(body):
            out.append(body[index + 1])
            index += 2
            continue
        if body[index] == '"':
            raise YamlSubsetError(f"line {number}: quoted scalar is not closed")
        out.append(body[index])
        index += 1
    return "".join(out)


def _single(text: str, number: int) -> str:
    if len(text) < 2 or not text.endswith("'"):
        raise YamlSubsetError(f"line {number}: quoted scalar is not closed")
    return text[1:-1].replace("''", "'")


def _is_int(text: str) -> bool:
    if text.startswith("-"):
        text = text[1:]
    return text.isdigit()
