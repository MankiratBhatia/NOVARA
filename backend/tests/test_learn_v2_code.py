"""Code blocks of course format 3: the dialect and name closure (`contract_v2` section 4)."""

from __future__ import annotations

import pytest

from app.learn.format3.code import CodeError, CodeNames, open_names, read_code


def read(text: str) -> CodeNames:
    return read_code(text.strip("\n").split("\n"))


HEAP = """
def heap_top_k(scores, k):  # the k best
    heap = []
    for i, s in zip(range(len(scores)), scores):
        if len(heap) < k:
            heap_push(heap, (s, i))
        elif (s, -i) > heap[0]:
            heap[0] = (s, i)
            sift_down(heap)
    return sort(heap, key=lambda e: (-e[0], e[1]))

def heap_push(heap, entry):
    heap += [entry]

def sift_down(heap):
    j = 0
    while 2 * j + 1 < len(heap):
        j = 2 * j + 1
"""


def test_a_closed_block() -> None:
    names = read(HEAP)
    assert names.top_level == ("heap_top_k", "heap_push", "sift_down")
    assert open_names(names) == ()


@pytest.mark.parametrize(
    "text",
    [
        "x = [a for a in range(3) if a % 2]\ny = {k: 1 for k in x}\nz = {1, 2}\nw = x[0:2]",
        "a, (b, c) = 1, (2, 3.5)\nd = [0]\nd[0], b = b, a",
        "s = 'text'\nt = None if s else True\nu = not t and -1 ** 2 or ~3",
        "def f(x, y=2):\n    pass\nf(1, y=3)",
        "xs = []\nxs.append(1)",  # parses; closure refuses it below
    ],
)
def test_the_dialect_accepts(text: str) -> None:
    read(text)


@pytest.mark.parametrize(
    "text",
    [
        "import math",
        "from math import sqrt",
        "class A:\n    pass",
        "@f\ndef g():\n    pass",
        "def g(x: int):\n    pass",
        "def g() -> int:\n    pass",
        "x: int = 1",
        "def g(*a):\n    pass",
        "def g(**a):\n    pass",
        "def g(a, /):\n    pass",
        "def g(*, a):\n    pass",
        "f(*x)",
        "f(**x)",
        "x = {**y}",
        "for i in range(2):\n    pass\nelse:\n    pass",
        "while True:\n    pass\nelse:\n    pass",
        "(x := 1)",
        "del x",
        "assert x",
        "try:\n    pass\nexcept E:\n    pass",
        "raise E",
        "with x:\n    pass",
        "def g():\n    global x",
        "async def g():\n    pass",
        "def g():\n    yield 1",
        "x = f'{y}'",
        "x = 1j",
        "x = b'a'",
        "x = ...",
        "x = a @ b",
        "a @= b",
        "x = a.b",
        "a.b = 1",
        "[a, b] = x",
        "a, *b = x",
        "match x:\n    case 1:\n        pass",
        "x = ",
        "  x = 1",
        "x = 1\0",
        "len = 3",
        "def sort(xs):\n    pass",
        "def g(max):\n    pass",
        "for min in x:\n    pass",
        "x = [sum for sum in y]",
        "f = lambda log: 1",
        "a, (b, zip) = x",
        "(" * 500 + ")" * 500,
    ],
)
def test_the_dialect_refuses(text: str) -> None:
    with pytest.raises(CodeError):
        read(text)


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("def f(xs):\n    return helper(xs)", ("helper",)),
        ("def f(xs):\n    return sort(xs, key=score)", ("score",)),  # passed, not called
        ("def f():\n    return g()\ndef g():\n    return 1", ()),  # defined later in the block
        ("def f():\n    y = 1\ndef g():\n    return y", ("y",)),  # another function's binding
        ("y = 1\ndef g():\n    return y", ()),  # the module body encloses it
        ("def f(a):\n    def g():\n        return a\n    return g()", ()),
        ("def f(a, b=c):\n    return a", ("c",)),
        ("def f(b=c):\n    c = 1\n    return b", ("c",)),  # a default is read outside
        ("d[0] = 1", ("d",)),  # a subscript target binds nothing
        ("x += 1", ()),
        ("a = [i for i in range(3)]\nf = lambda q: q", ()),
        ("b(a)\na(b)", ("b", "a")),
        ("print(1)", ("print",)),
    ],
)
def test_open_names(text: str, names: tuple[str, ...]) -> None:
    assert open_names(read(text)) == names


def test_a_visible_function_closes_a_name() -> None:
    names = read("def f(xs):\n    return score(xs)")
    assert open_names(names, {"score"}) == ()
    nested = read("def f():\n    def inner():\n        return 1\n    return inner()")
    assert nested.top_level == ("f",)
    assert nested.defined == {"f", "inner"}


def test_calls_without_a_plain_name_are_never_closed() -> None:
    assert open_names(read("xs = []\nxs.append(1)")) == (".append(...)",)
    assert open_names(read("fs = []\nfs[0](1)")) == ("(...)(...)",)


def test_nothing_is_run() -> None:
    read("while True:\n    pass")
