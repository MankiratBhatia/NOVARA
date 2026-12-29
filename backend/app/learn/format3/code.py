"""Code blocks: the closed dialect and name closure (`contract_v2` section 4).

A block is read as a syntax tree and **never run**. `read_code` checks the dialect (4.1) and
collects the names (4.2); `open_names` lists what a block reads that nothing defines (4.3).

Where the contract leaves room, the stricter reading is taken, because a refused block is
rewritten while a wrongly accepted one fails the evaluation: keyword-only parameters are refused
(they need a bare `*`), and so is `**` inside a dict.

Dependency rule: standard library and `app.learn.format3.lexicon` only.
"""

from __future__ import annotations

import ast
import warnings
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass

from app.learn.format3.lexicon import STANDARD_FUNCTIONS

_STATEMENTS = (
    ast.Module,
    ast.FunctionDef,
    ast.Return,
    ast.Assign,
    ast.AugAssign,
    ast.If,
    ast.For,
    ast.While,
    ast.Break,
    ast.Continue,
    ast.Pass,
    ast.Expr,
)
_EXPRESSIONS = (
    ast.Name,
    ast.Constant,
    ast.List,
    ast.Tuple,
    ast.Set,
    ast.Dict,
    ast.Subscript,
    ast.Slice,
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.Compare,
    ast.IfExp,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
    ast.Lambda,
    ast.Call,
    ast.Attribute,
)
_PARTS = (
    ast.arguments,
    ast.arg,
    ast.keyword,
    ast.comprehension,
    ast.Load,
    ast.Store,
    ast.operator,
    ast.unaryop,
    ast.boolop,
    ast.cmpop,
)
_ALLOWED = _STATEMENTS + _EXPRESSIONS + _PARTS


class CodeError(ValueError):
    """The block is outside the dialect (`code_invalid`)."""


@dataclass(frozen=True)
class CodeNames:
    """What a block defines and what it reads from outside itself."""

    defined: frozenset[str]  # every `def`, at any depth
    top_level: tuple[str, ...]  # the `def`s later blocks and lessons may use
    unbound: tuple[str, ...]  # read, not bound in an enclosing function; first-read order
    never_closed: tuple[str, ...]  # method calls and calls with no name; the list has no methods


def _name_target(node: ast.expr) -> None:
    if isinstance(node, ast.Tuple):
        for item in node.elts:
            _name_target(item)
    elif isinstance(node, ast.Name):
        _not_standard(node.id)
    elif not isinstance(node, ast.Subscript):
        raise CodeError(f"a target may not be {type(node).__name__}")


def _not_standard(name: str) -> None:
    if name in STANDARD_FUNCTIONS:
        raise CodeError(f"`{name}` is a standard function and may not be reused")


def _check_arguments(args: ast.arguments) -> None:
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg:
        raise CodeError("only plain parameters are allowed")
    for arg in args.args:
        if arg.annotation is not None:
            raise CodeError("annotations are not allowed")
        _not_standard(arg.arg)


def _check(tree: ast.Module) -> None:
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED) or isinstance(node, ast.MatMult):
            raise CodeError(f"{type(node).__name__} is not in the dialect")
        if isinstance(node, ast.FunctionDef):
            if node.decorator_list or node.returns is not None:
                raise CodeError("decorators and annotations are not allowed")
            _not_standard(node.name)
        elif isinstance(node, ast.arguments):
            _check_arguments(node)
        elif isinstance(node, ast.For | ast.While) and node.orelse:
            raise CodeError("a loop may not have `else`")
        elif isinstance(node, ast.Attribute) and id(node) not in called:
            raise CodeError("an attribute may only be called")
        elif isinstance(node, ast.Constant):
            if not (node.value is None or isinstance(node.value, bool | int | float | str)):
                raise CodeError(f"a {type(node.value).__name__} constant is not allowed")
        elif isinstance(node, ast.keyword) and node.arg is None:
            raise CodeError("`**` arguments are not allowed")
        elif isinstance(node, ast.Dict) and None in node.keys:
            raise CodeError("`**` in a dict is not allowed")
        elif isinstance(node, ast.comprehension) and node.is_async:
            raise CodeError("`async` is not allowed")
        if isinstance(node, ast.Assign):
            for target in node.targets:
                _name_target(target)
        elif isinstance(node, ast.AugAssign | ast.For | ast.comprehension):
            _name_target(node.target)


def _function_nodes(root: ast.Module | ast.FunctionDef) -> tuple[list[ast.AST], list[ast.AST]]:
    """The nodes that belong to `root` itself, and the `def`s directly inside it.

    A nested `def`'s parameters and body are its own, but its defaults are read out here.
    """
    own: list[ast.AST] = []
    nested: list[ast.AST] = []
    todo: list[ast.AST] = list(root.body)
    if isinstance(root, ast.FunctionDef):
        todo += root.args.args
    while todo:
        node = todo.pop()
        if isinstance(node, ast.FunctionDef):
            nested.append(node)
            todo += node.args.defaults
        else:
            own.append(node)
            todo += ast.iter_child_nodes(node)
    return own, nested


def _unnamed_calls(tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            yield f".{node.func.attr}(...)"
        elif isinstance(node, ast.Call) and not isinstance(node.func, ast.Name):
            yield "(...)(...)"


def _names(tree: ast.Module) -> CodeNames:
    reads: list[ast.Name] = []
    scopes: list[tuple[ast.Module | ast.FunctionDef, frozenset[str]]] = [(tree, frozenset())]
    while scopes:
        root, outer = scopes.pop()
        own, nested = _function_nodes(root)
        # 4.2: comprehension variables and lambda parameters bind in the function holding them.
        bound = outer | {n.arg for n in own if isinstance(n, ast.arg)}
        bound |= {n.id for n in own if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        reads += [
            n
            for n in own
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in bound
        ]
        scopes += [(n, bound) for n in nested if isinstance(n, ast.FunctionDef)]
    reads.sort(key=lambda n: (n.lineno, n.col_offset))
    return CodeNames(
        defined=frozenset(n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)),
        top_level=tuple(dict.fromkeys(n.name for n in tree.body if isinstance(n, ast.FunctionDef))),
        unbound=tuple(dict.fromkeys(n.id for n in reads)),
        never_closed=tuple(dict.fromkeys(_unnamed_calls(tree))),
    )


def read_code(lines: Sequence[str]) -> CodeNames:
    """Check a block's lines against the dialect and collect its names. Raises `CodeError`."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # e.g. an odd escape; not the reader's concern
            tree = ast.parse("\n".join(lines), feature_version=(3, 11))
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise CodeError(f"the block does not parse: {type(exc).__name__}") from exc
    _check(tree)
    return _names(tree)


def open_names(code: CodeNames, visible: Collection[str] = ()) -> tuple[str, ...]:
    """The names the block reads that nothing defines, then the calls that can never be closed
    (`pseudocode_open`); empty means closed. `visible` holds the
    top-level functions of the lesson's earlier code blocks and of its prerequisite lessons."""
    known = code.defined | STANDARD_FUNCTIONS | set(visible)
    return tuple(name for name in code.unbound if name not in known) + code.never_closed
