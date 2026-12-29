#!/usr/bin/env python3
# SPDX-FileCopyrightText: YEAR COPYRIGHT-HOLDER
# SPDX-License-Identifier: LicenseRef-UNSET

"""Count the cyclomatic complexity of each function with the ast module.

The count starts at 1. It adds 1 for each decision:
if, each comprehension for, each comprehension if, except, for, while,
and each extra operand of and or or. A nested function has its own count.
"""

from __future__ import annotations

import ast
from typing import Iterable


class _Counter(ast.NodeVisitor):
    """Count decisions in one function. Nested functions stay out of this count."""

    def __init__(self) -> None:
        self.count = 1

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        return

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        return

    def visit_If(self, node: ast.If) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        self.count += max(len(node.values) - 1, 0)
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        self.count += 1
        self.count += len(node.ifs)
        self.generic_visit(node)


def function_complexity(node: ast.AST) -> int:
    """Return the cyclomatic complexity of one function node."""
    counter = _Counter()
    for child in ast.iter_child_nodes(node):
        counter.visit(child)
    return counter.count


def functions_in(source: str, filename: str) -> list[tuple[str, str, int]]:
    """Return (filename, function name, count) for each function in source."""
    tree = ast.parse(source, filename=filename)
    found: list[tuple[str, str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.append((filename, node.name, function_complexity(node)))
    return found


def over_limit(rows: Iterable[tuple[str, str, int]], limit: int) -> list[tuple[str, str, int]]:
    """Return the functions whose count is above the limit."""
    return [row for row in rows if row[2] > limit]
