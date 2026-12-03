from __future__ import annotations

import ast
import io
import tokenize
from dataclasses import dataclass

COMPARE_SWAPS: dict[str, tuple[str, ...]] = {
    "<": ("<=", ">"),
    "<=": ("<", ">="),
    ">": (">=", "<"),
    ">=": (">", "<="),
    "==": ("!=",),
    "!=": ("==",),
}
ARITHMETIC_SWAPS: dict[str, tuple[str, ...]] = {
    "+": ("-",),
    "-": ("+",),
    "*": ("+", "//"),
    "//": ("/", "*"),
    "%": ("//",),
}
KEYWORD_SWAPS: dict[str, str] = {"and": "or", "or": "and", "True": "False", "False": "True"}
RULE_ORDER: tuple[str, ...] = (
    "compare",
    "constant_up",
    "constant_down",
    "arithmetic",
    "range_end_up",
    "range_end_down",
    "drop_operand",
    "swap_arguments",
    "exception_class",
    "delete_guard",
    "keyword",
    "drop_not",
)


@dataclass(frozen=True)
class Candidate:
    start: int
    end: int
    replacement: bytes
    line: int
    kind: str

    def apply(self, source: bytes) -> bytes:
        return source[: self.start] + self.replacement + source[self.end :]


def _line_starts(source: bytes) -> list[int]:
    starts = [0]
    for index, byte in enumerate(source):
        if byte == 10:
            starts.append(index + 1)
    return starts


def _offset(starts: list[int], line: int, column: int) -> int:
    return starts[line - 1] + column


def _token_candidates(source: bytes) -> list[Candidate]:
    found: list[Candidate] = []
    text = source.decode("utf-8")
    char_to_byte = _char_offsets(text)
    char_starts = [0]
    for index, char in enumerate(text):
        if char == "\n":
            char_starts.append(index + 1)
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        line, column = token.start
        end_line, end_column = token.end
        if line != end_line:
            continue
        start = char_to_byte[char_starts[line - 1] + column]
        end = char_to_byte[char_starts[line - 1] + end_column]
        value = token.string
        if token.type == tokenize.OP and value in COMPARE_SWAPS:
            found.extend(
                Candidate(start, end, new.encode(), line, "compare") for new in COMPARE_SWAPS[value]
            )
        elif token.type == tokenize.OP and value in ARITHMETIC_SWAPS:
            found.extend(
                Candidate(start, end, new.encode(), line, "arithmetic")
                for new in ARITHMETIC_SWAPS[value]
            )
        elif token.type == tokenize.NUMBER and value.isdigit():
            number = int(value)
            found.append(Candidate(start, end, str(number + 1).encode(), line, "constant_up"))
            found.append(Candidate(start, end, str(number - 1).encode(), line, "constant_down"))
        elif token.type == tokenize.NAME and value in KEYWORD_SWAPS:
            found.append(Candidate(start, end, KEYWORD_SWAPS[value].encode(), line, "keyword"))
    return found


def _char_offsets(text: str) -> list[int]:
    offsets = []
    total = 0
    for char in text:
        offsets.append(total)
        total += len(char.encode("utf-8"))
    offsets.append(total)
    return offsets


def _segment(source: bytes, starts: list[int], node: ast.AST) -> tuple[int, int] | None:
    if node.end_lineno is None or node.end_col_offset is None:
        return None
    start = _offset(starts, node.lineno, node.col_offset)
    end = _offset(starts, node.end_lineno, node.end_col_offset)
    return start, end


def _ast_candidates(source: bytes, starts: list[int], tree: ast.AST) -> list[Candidate]:
    found: list[Candidate] = []
    exceptions = sorted(
        {
            node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Name) and node.id.endswith(("Error", "Exception"))
        }
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            found.extend(_call_candidates(source, starts, node))
        elif isinstance(node, ast.BinOp):
            found.extend(_binop_candidates(source, starts, node))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            span = _segment(source, starts, node)
            operand = _segment(source, starts, node.operand)
            if span and operand:
                replacement = source[operand[0] : operand[1]]
                found.append(Candidate(span[0], span[1], replacement, node.lineno, "drop_not"))
        elif isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
            found.extend(_raise_candidates(source, starts, node, exceptions))
        elif (
            isinstance(node, ast.If)
            and not node.orelse
            and len(node.body) == 1
            and isinstance(node.body[0], ast.Raise | ast.Return)
        ):
            span = _segment(source, starts, node)
            if span:
                found.append(Candidate(span[0], span[1], b"pass", node.lineno, "delete_guard"))
    return found


def _call_candidates(source: bytes, starts: list[int], node: ast.Call) -> list[Candidate]:
    found: list[Candidate] = []
    if isinstance(node.func, ast.Name) and node.func.id == "range" and node.args:
        last = _segment(source, starts, node.args[-1])
        if last:
            found.append(Candidate(last[1], last[1], b" + 1", node.lineno, "range_end_up"))
            found.append(Candidate(last[1], last[1], b" - 1", node.lineno, "range_end_down"))
    if len(node.args) >= 2 and not node.keywords:
        first = _segment(source, starts, node.args[0])
        second = _segment(source, starts, node.args[1])
        if first and second and first[1] <= second[0]:
            swapped = (
                source[second[0] : second[1]]
                + source[first[1] : second[0]]
                + source[first[0] : first[1]]
            )
            found.append(Candidate(first[0], second[1], swapped, node.lineno, "swap_arguments"))
    return found


def _binop_candidates(source: bytes, starts: list[int], node: ast.BinOp) -> list[Candidate]:
    span = _segment(source, starts, node)
    left = _segment(source, starts, node.left)
    right = _segment(source, starts, node.right)
    if not (span and left and right):
        return []
    return [
        Candidate(span[0], span[1], source[left[0] : left[1]], node.lineno, "drop_operand"),
        Candidate(span[0], span[1], source[right[0] : right[1]], node.lineno, "drop_operand"),
    ]


def _raise_candidates(
    source: bytes, starts: list[int], node: ast.Raise, exceptions: list[str]
) -> list[Candidate]:
    call = node.exc
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
        return []
    span = _segment(source, starts, call.func)
    if span is None:
        return []
    return [
        Candidate(span[0], span[1], name.encode(), node.lineno, "exception_class")
        for name in exceptions
        if name != call.func.id
    ]


def candidates_for_source(source: bytes) -> list[Candidate]:
    try:
        tree = ast.parse(source)
        starts = _line_starts(source)
        found = _token_candidates(source) + _ast_candidates(source, starts, tree)
    except (SyntaxError, tokenize.TokenError, UnicodeDecodeError):
        return []
    unique: dict[tuple[int, int, bytes], Candidate] = {}
    for candidate in found:
        unique.setdefault((candidate.start, candidate.end, candidate.replacement), candidate)
    return list(unique.values())


def rule_rank(kind: str) -> int:
    return RULE_ORDER.index(kind) if kind in RULE_ORDER else len(RULE_ORDER)
