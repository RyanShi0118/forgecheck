"""Position-aware helpers over the PyYAML node graph.

Workflows are composed into nodes (not loaded into Python objects), so that
  * every value keeps its exact character span (for line numbers and fixes), and
  * the YAML 1.1 quirk that turns the `on:` key into boolean True never applies.
"""

from typing import Iterator, List, Optional, Tuple

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode


class WorkflowParseError(Exception):
    pass


def compose(text: str) -> Optional[Node]:
    try:
        return yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = " (line %d)" % (mark.line + 1) if mark is not None else ""
        problem = getattr(exc, "problem", None) or str(exc).splitlines()[0]
        raise WorkflowParseError("invalid YAML%s: %s" % (where, problem))


def is_map(node: Optional[Node]) -> bool:
    return isinstance(node, MappingNode)


def is_seq(node: Optional[Node]) -> bool:
    return isinstance(node, SequenceNode)


def is_scalar(node: Optional[Node]) -> bool:
    return isinstance(node, ScalarNode)


def pairs(node: Optional[Node]) -> Iterator[Tuple[ScalarNode, Node]]:
    """Yield (key_node, value_node) for a mapping, skipping non-scalar keys."""
    if not is_map(node):
        return
    for key, value in node.value:
        if is_scalar(key):
            yield key, value


def get(node: Optional[Node], key: str) -> Optional[Node]:
    item = get_item(node, key)
    return item[1] if item else None


def get_item(node: Optional[Node], key: str) -> Optional[Tuple[ScalarNode, Node]]:
    for k, v in pairs(node):
        if k.value == key:
            return k, v
    return None


def items(node: Optional[Node]) -> List[Node]:
    return list(node.value) if is_seq(node) else []


def scalar(node: Optional[Node]) -> Optional[str]:
    return node.value if is_scalar(node) else None


def line_of(node: Node) -> int:
    return node.start_mark.line + 1


def col_of(node: Node) -> int:
    return node.start_mark.column + 1


def walk_scalars(node: Optional[Node], _seen=None) -> Iterator[ScalarNode]:
    """Every scalar (keys and values) in document order; alias-safe."""
    if node is None:
        return
    if _seen is None:
        _seen = set()
    if id(node) in _seen:
        return
    _seen.add(id(node))
    if is_scalar(node):
        yield node
    elif is_seq(node):
        for child in node.value:
            for s in walk_scalars(child, _seen):
                yield s
    elif is_map(node):
        for k, v in node.value:
            for s in walk_scalars(k, _seen):
                yield s
            for s in walk_scalars(v, _seen):
                yield s


def line_in_scalar(node: ScalarNode, offset: int) -> int:
    """Best-effort source line for a character offset inside a scalar's value.

    Exact for plain/quoted single-line scalars and literal (|) blocks.
    """
    newlines = node.value.count("\n", 0, offset)
    if node.style in ("|", ">"):
        return node.start_mark.line + 2 + newlines  # content starts on the next line
    return node.start_mark.line + 1 + newlines


def replace_scalar_text(text: str, node: ScalarNode, new_value: str) -> Tuple[int, int, str]:
    """Return (start, end, replacement) that swaps a single-line scalar's value,
    keeping its quoting style."""
    start, end = node.start_mark.index, node.end_mark.index
    if node.style == '"':
        return start, end, '"%s"' % new_value.replace("\\", "\\\\").replace('"', '\\"')
    if node.style == "'":
        return start, end, "'%s'" % new_value.replace("'", "''")
    # Plain scalar: PyYAML's end mark can include trailing spaces; keep them.
    raw = text[start:end]
    stripped = raw.rstrip()
    return start, start + len(stripped), new_value


def line_start(text: str, index: int) -> int:
    return text.rfind("\n", 0, index) + 1


def rest_of_line(text: str, index: int) -> str:
    end = text.find("\n", index)
    return text[index:] if end == -1 else text[index:end]
