"""Metro map of a use case: graph of its main paths, SVG, narrow-screen list and walk count.

The layout is the Studio's, with one change (Q12): two consecutive steps of a path are always
joined. A step that cites a behaviour is drawn as the Studio draws it (pill, dots, caption, link);
a step that cites none is a *plain line*: the colour of its path, nothing else, and Play still
walks it. The columns ignore back edges (a path that comes back to an earlier state), which are
drawn as an arc under the line.

Key APIs: :func:`build_metro_map`, :func:`metro_svg`, :func:`metro_list`, :func:`map_summary`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .html_common import (
    esc,
    kind_class,
    req_link,
    scenario_dots,
    scenarios_of,
    tests_phrase,
)
from .html_model import MainPath, Model, Transition, cited_ids

COLUMN_MIN, PAD_LEFT, NAME_WRAP, CAPTION_WRAP, LINE, CHAR = 230, 100, 24, 34, 17, 6.4
INLINE_ROOM, BEND, LANE = 460, 24, 26
PILL_CHAR, PILL_PAD, PILL_HEIGHT = 6.8, 20, 36
WIDTH_MARGIN, PILL_GAP = 1.1, 24
GROW = (PILL_HEIGHT - 22) / 2
MAX_PATH_COLOURS = 3


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
def half_up(value: float) -> int:
    """Return ``value`` rounded to the nearest integer, a tie going to the larger one.

    .. versionadded:: 0.20.0

    The Studio writes its map with ``Math.round`` and ``toFixed(0)``, which round half up; Python's
    ``round`` and ``:.0f`` round half to even, so ``200.5`` gave ``200`` where the Studio writes
    ``201``. Every number the map rounds goes through this function, so the rule is in one place.

    Args:
        value:
            Any number.

    Returns:
        ``floor(value + 0.5)``.

    Examples:
        >>> half_up(200.5)
        201
        >>> half_up(91.0)
        91
        >>> half_up(0.5)
        1
        >>> half_up(12.4)
        12
    """
    return math.floor(value + 0.5)


def _num(value: float) -> str:
    """Write a number of the map as the Studio's script does: no decimal point when whole.

    Examples:
        >>> _num(91.0)
        '91'
        >>> _num(253.5)
        '253.5'
        >>> _num(-4)
        '-4'
    """
    return str(int(value)) if value == int(value) else repr(float(value))


def _tenth(value: float) -> str:
    """Write ``value`` with one decimal, a tie going to the larger one (a whole one has none).

    Examples:
        >>> _tenth(20.42)
        '20.4'
        >>> _tenth(0.25)
        '0.3'
    """
    return _num(math.floor(value * 10 + 0.5) / 10)


@dataclass
class MapNode:
    """A state of the map, drawn once whatever the number of paths through it."""

    key: str
    col: int = 0
    row: int = 0
    goal: bool = False
    paths: set[int] = field(default_factory=set)
    options: list[Transition] = field(default_factory=list)
    drop: bool = False


@dataclass(eq=False)
class MapEdge:
    """A step between two states, drawn once with one stroke per path that takes it."""

    a: MapNode
    b: MapNode
    via: Transition | None
    paths: list[int] = field(default_factory=list)
    steps: dict[int, int] = field(default_factory=dict)
    arc: bool = False
    back: bool = False


@dataclass
class MetroMap:
    """The joined map: its states, its edges and the number of rows."""

    nodes: list[MapNode]
    edges: list[MapEdge]
    rows: int


def path_class(index: int) -> str:
    """Return the class of the colour of path ``index``: ``path-1`` to ``path-3``.

    .. versionadded:: 0.20.0

    The first three paths have a colour each; every later path has the third again.

    Args:
        index:
            The position of the path on the map, from 0.

    Returns:
        The class, whose rule in ``viewer.css`` sets the colour from ``--okfreq-p1`` to
        ``--okfreq-p3``.

    Examples:
        >>> [path_class(i) for i in range(4)]
        ['path-1', 'path-2', 'path-3', 'path-3']
    """
    return f"path-{min(index, MAX_PATH_COLOURS - 1) + 1}"


def _wrap(value: str, width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in value.split():
        if current and len(current) + 1 + len(word) > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    return [*lines, current] if current else lines


def walk_count(model: Model, paths: list[MainPath], limit: int = 8) -> int:
    """Count the ways through the map in ``limit`` transitions or fewer.

    They start from the first state of path 1.

    A transition counts once per scenario it covers (at least once); a plain line counts once.
    """
    if not paths or not paths[0].steps:
        return 0
    out: dict[str, list[str]] = {}
    alternative = 0
    for path in paths:
        for index, step in enumerate(path.steps):
            if index > 0:
                before = path.steps[index - 1]
                copies = max(1, len(scenarios_of(model, before.via))) if before.via else 1
                out.setdefault(before.state, []).extend([step.state] * copies)
            for option in step.options:
                alternative += 1
                out.setdefault(step.state, []).extend(
                    [f"\0{alternative}"] * max(1, len(scenarios_of(model, option)))
                )
    current = {paths[0].steps[0].state: 1}
    total = 0
    for _ in range(limit):
        following: dict[str, int] = {}
        for node, count in current.items():
            for target in out.get(node, []):
                total += count
                following[target] = following.get(target, 0) + count
        current = following
    return total


def _mark_back_edges(nodes: list[MapNode], edges: list[MapEdge]) -> None:
    """Mark the edges that close a cycle (found by a depth-first walk), so columns ignore them."""
    outgoing: dict[str, list[MapEdge]] = {}
    for edge in edges:
        outgoing.setdefault(edge.a.key, []).append(edge)
    state: dict[str, int] = {}  # 1 on the stack, 2 done
    for root in nodes:
        if root.key in state:
            continue
        stack = [(root.key, iter(outgoing.get(root.key, [])))]
        state[root.key] = 1
        while stack:
            key, remaining = stack[-1]
            following = next(remaining, None)
            if following is None:
                state[key] = 2
                stack.pop()
                continue
            seen = state.get(following.b.key)
            if seen == 1:
                following.back = True
            elif seen is None:
                state[following.b.key] = 1
                stack.append((following.b.key, iter(outgoing.get(following.b.key, []))))


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
def build_metro_map(paths: list[MainPath]) -> MetroMap:
    """Join the paths: a state shared by paths is one node; path 1 runs on row 0.

    Each later path puts the states it does not share on a row of its own, joining and leaving the
    other
    rows at the shared ones. Consecutive steps are always joined, by a plain edge when none is
    cited.

    Examples:
        >>> from okf_schema.okfreq.html_model import PathStep
        >>> one = MainPath("S1", "t", [PathStep("a"), PathStep("b"), PathStep("c")])
        >>> [(n.key, n.col) for n in build_metro_map([one]).nodes]
        [('a', 0), ('b', 1), ('c', 2)]
    """
    nodes: dict[str, MapNode] = {}
    edges: dict[str, MapEdge] = {}
    rows = 0
    for path_index, path in enumerate(paths):
        row: int | None = None
        for index, step in enumerate(path.steps):
            node = nodes.get(step.state)
            if node is None:
                if row is None:
                    row = rows
                    rows += 1
                node = nodes[step.state] = MapNode(step.state, 0, row)
            node.paths.add(path_index)
            if index == len(path.steps) - 1:
                node.goal = True
            for option in step.options:
                if not any(
                    (k.id, k.kind, k.label) == (option.id, option.kind, option.label)
                    for k in node.options
                ):
                    node.options.append(option)
            if index > 0:
                before = path.steps[index - 1]
                previous = nodes[before.state]
                key = f"{previous.key}>{node.key}>{before.via.id if before.via else ''}"
                edge = edges.get(key)
                if edge is None:
                    edge = edges[key] = MapEdge(previous, node, before.via)
                edge.paths.append(path_index)
                edge.steps[path_index] = index - 1
    all_edges = list(edges.values())
    all_nodes = list(nodes.values())
    _mark_back_edges(all_nodes, all_edges)
    forward = [e for e in all_edges if not e.back]
    for _ in range(len(all_nodes) + 1):
        moved = False
        for edge in forward:
            if edge.b.col < edge.a.col + 1:
                edge.b.col = edge.a.col + 1
                moved = True
        if not moved:
            break
    pairs: set[str] = set()
    for edge in all_edges:
        pair = f"{edge.a.key}>{edge.b.key}"
        if pair in pairs:
            edge.arc = True
        pairs.add(pair)
        if edge.a.row < edge.b.row:
            edge.a.drop = True
        if edge.a.row > edge.b.row:
            edge.b.drop = True
    max_col = max((n.col for n in all_nodes), default=0)
    for row in range(2, rows):
        here = [n for n in all_nodes if n.row == row]
        crossing = [e for e in all_edges if e.a.row != e.b.row and row in (e.a.row, e.b.row)]
        if not here or not all(len(n.paths) == 1 for n in here) or crossing:
            continue
        width = max(n.col for n in here) + 1
        for target in range(1, row):
            used = [n for n in all_nodes if n.row == target]
            turns = [
                max(e.a.col, e.b.col)
                for e in all_edges
                if e.a.row != e.b.row and target in (e.a.row, e.b.row)
            ]
            if not used:
                continue
            shift = max([n.col for n in used] + turns) + 1
            if shift + width - 1 > max_col + 1:
                continue
            for node in here:
                node.row = target
                node.col += shift
            break
    used_rows = sorted({n.row for n in all_nodes})
    for node in all_nodes:
        node.row = used_rows.index(node.row)
    return MetroMap(all_nodes, all_edges, len(used_rows))


def _rich(line: str) -> str:
    return "".join(
        f'<tspan class="code">{esc(part)}</tspan>' if i % 2 else esc(part)
        for i, part in enumerate(line.split("`"))
    )


def _lines(x: float, y: float, value: str, width: int, up: bool = False) -> str:
    wrapped = _wrap(value, width)
    first = y - (len(wrapped) - 1) * LINE if up else y
    return "".join(
        f'<tspan x="{half_up(x)}" y="{half_up(first + i * LINE)}">{_rich(line)}</tspan>'
        for i, line in enumerate(wrapped)
    )


def _pill_width(identifier: str, count: str) -> float:
    return max(len(identifier), len(count)) * PILL_CHAR + PILL_PAD


def _pill(left: float, cy: float, identifier: str, count: str, colour: str) -> str:
    width = _pill_width(identifier, count)
    x = half_up(left + width / 2)
    return (
        f'<rect class="pill {colour}" x="{half_up(left)}" y="{half_up(cy - PILL_HEIGHT / 2)}" '
        f'width="{half_up(width)}" '
        f'height="{PILL_HEIGHT}"'
        f' rx="12"/><text class="pt" text-anchor="middle"><tspan x="{x}" '
        f'y="{half_up(cy - 3)}">'
        f'{esc(identifier)}</tspan><tspan x="{x}" y="{half_up(cy + 11)}">'
        f"{esc(count)}</tspan></text>"
    )


def _dots(scenarios: list, x: float, cy: float, centred: bool) -> str:
    out = []
    for index, scenario in enumerate(scenarios):
        cx = x + (index - (len(scenarios) - 1) / 2) * 11 if centred else x + index * 11
        out.append(
            f'<circle cx="{half_up(cx)}" cy="{half_up(cy)}" r="4.2" '
            f'class="{kind_class(scenario.kind)}"/>'
        )
    return "".join(out)


def _route(x1: float, y1: float, x2: float, y2: float, depth: float) -> tuple[str, float, float]:
    """Return the path data of an edge and the middle where its pill sits.

    Straight on one row; an arc under the line when ``depth`` is set (a second behaviour between
    the same states, or a back edge, whose ``x2`` is left of ``x1``); otherwise down or up in a
    lane beside the state. The numbers are written without a decimal point when they are whole.
    """
    n = _num
    if y1 == y2:
        if x1 == x2:  # a state followed by itself: a small loop under it
            bottom = y1 + depth
            return (
                f"M{n(x1)},{n(y1)} C{n(x1 + 40)},{n(bottom + 20)} {n(x1 - 40)},{n(bottom + 20)} "
                f"{n(x2)},{n(y2)}",
                x1,
                bottom,
            )
        if depth == 0:
            return f"M{n(x1)},{n(y1)} L{n(x2)},{n(y2)}", (x1 + x2) / 2, y1
        s = 1 if x2 > x1 else -1
        a, b, bottom, r = x1 + 10 * s, x2 - 10 * s, y1 + depth, 14
        return (
            f"M{n(x1)},{n(y1)} Q{n(a)},{n(y1)} {n(a)},{n(y1 + r)} L{n(a)},{n(bottom - r)} "
            f"Q{n(a)},{n(bottom)} {n(a + r * s)},{n(bottom)}"
            f" L{n(b - r * s)},{n(bottom)} Q{n(b)},{n(bottom)} {n(b)},{n(bottom - r)} "
            f"L{n(b)},{n(y1 + r)} Q{n(b)},{n(y1)} {n(x2)},{n(y2)}",
            (x1 + x2) / 2,
            bottom,
        )
    if y1 < y2:
        lx = x1 - LANE
        return (
            f"M{n(x1)},{n(y1)} Q{n(lx)},{n(y1)} {n(lx)},{n(y1 + LANE)} L{n(lx)},{n(y2 - BEND)} "
            f"Q{n(lx)},{n(y2)} {n(lx + BEND)},{n(y2)} L{n(x2)},{n(y2)}",
            (lx + x2) / 2 + BEND / 2,
            y2,
        )
    lx = x2 - LANE
    return (
        f"M{n(x1)},{n(y1)} L{n(lx - BEND)},{n(y1)} Q{n(lx)},{n(y1)} {n(lx)},{n(y1 - BEND)} "
        f"L{n(lx)},{n(y2 + LANE)} Q{n(lx)},{n(y2)} {n(x2)},{n(y2)}",
        (x1 + lx) / 2 - BEND / 2,
        y1,
    )


def metro_svg(model: Model, paths: list[MainPath], from_dir: str) -> str:
    """Draw the map as an SVG at its own size.

    States are circles drawn once; the paths join and leave them. A cited behaviour is a pill on its
    line,
    its scenarios dots and its caption under it; a step that cites none is a plain line; other
    outcomes are
    listed under their state.

    Args:
        model:
            The model of the report.
        paths:
            The main paths of one use case.
        from_dir:
            The site folder of the page that holds the map, for the links.

    Returns:
        The ``<svg class="metro">`` element.
    """
    mp = build_metro_map(paths)
    cited = [e for e in mp.edges if e.via is not None]
    main_ids = {e.via.id for e in cited if e.via}
    columns = max(n.col for n in mp.nodes) + 1

    def count_of(identifier: str) -> str:
        req = model.by_id.get(identifier)
        return tests_phrase(len(req.tested_in) if req else 0)

    edge_pill = max([0.0] + [_pill_width(e.via.id, count_of(e.via.id)) for e in cited if e.via])
    outcome_pill = max(
        [0.0]
        + [
            _pill_width(o.id, count_of(o.id))
            for n in mp.nodes
            for o in n.options
            if o.id not in main_ids
        ]
    )
    lane_beside = any(
        any(o.id not in main_ids for o in n.options)
        and any(m.row == n.row and m.col == n.col + 1 and m.drop for m in mp.nodes)
        for n in mp.nodes
    )
    column = max(
        COLUMN_MIN,
        int(-(-edge_pill * WIDTH_MARGIN // 1)) + PILL_GAP,
        int(-(-outcome_pill // 1)) + 24 + LANE + 18 if lane_beside else 0,
    )
    width = PAD_LEFT * 2 + (columns - 1) * column

    def x_of(node: MapNode) -> float:
        return PAD_LEFT + node.col * column

    def lower_row(edge: MapEdge) -> int:
        return max(edge.a.row, edge.b.row)

    def wrap_of(node: MapNode) -> int:
        blockers = [
            m.col
            for m in mp.nodes
            if m.row == node.row and m.col > node.col and (m.options or m.drop)
        ]
        if blockers:
            nearest = min(blockers)
            lane = (
                LANE + 14
                if any(m.row == node.row and m.col == nearest and m.drop for m in mp.nodes)
                else 0
            )
            room = (nearest - node.col) * column - 16 - lane
        else:
            room = INLINE_ROOM
        return max(16, int((room - 24) // (CHAR * WIDTH_MARGIN)))

    def dots_below(node: MapNode, option: Transition) -> bool:
        return option.id not in main_ids and bool(scenarios_of(model, option))

    def caption_wrap(edge: MapEdge) -> int:
        return 24 if edge.a.row == edge.b.row and not edge.arc and edge.b.drop else CAPTION_WRAP

    def caption_lines(edge: MapEdge) -> int:
        return len(_wrap(edge.via.label, caption_wrap(edge))) if edge.via else 0

    # A back edge hangs under every caption of its row; a second behaviour between the same two
    # states hangs
    # under the first one's caption.
    floor: dict[int, float] = {}
    for edge in mp.edges:
        if edge.a.row == edge.b.row and not edge.back and edge.via:
            floor[edge.a.row] = max(
                floor.get(edge.a.row, 0), 48 + GROW + (caption_lines(edge) - 1) * LINE + 4
            )
    depth_of: dict[MapEdge, float] = {}
    hanging: dict[str, float] = {}
    for edge in mp.edges:
        if edge.a.row != edge.b.row:
            depth_of[edge] = 0
            continue
        pair = f"{edge.a.key}>{edge.b.key}"
        prior = hanging.get(pair)
        if prior is not None:
            depth = prior + 24
        else:
            depth = 24 + floor.get(edge.a.row, 0) if edge.back else 0
        depth_of[edge] = depth
        step = 48 + GROW + (caption_lines(edge) - 1) * LINE + 4 if edge.via else 24
        hanging[pair] = depth + step
    row_y: list[float] = []
    options_top: list[float] = []
    top = 18.0
    for row in range(mp.rows):
        here = [n for n in mp.nodes if n.row == row]
        name_lines = max([1] + [len(_wrap(n.key, NAME_WRAP)) for n in here])
        extent = max(
            [0.0]
            + [
                depth_of[e] + (34 + caption_lines(e) * LINE if e.via else 20)
                for e in mp.edges
                if lower_row(e) == row and (e.via or depth_of[e])
            ]
        )
        y = top + name_lines * LINE + 22
        row_y.append(y)
        caption_end = y + GROW + extent if extent > 0 else y + 26
        options_top.append(caption_end + 26 + GROW)
        bottom = caption_end
        for node in here:
            if node.options:
                height = sum(
                    PILL_HEIGHT
                    + (16 if dots_below(node, o) else 0)
                    + len(_wrap(o.label, wrap_of(node))) * LINE
                    + 16
                    for o in node.options
                )
                bottom = max(bottom, caption_end + GROW + height)
        top = bottom + 34

    def y_of(node: MapNode) -> float:
        return row_y[node.row]

    out: list[str] = []
    right = 0.0
    for edge in mp.edges:
        x1, x2, y1, y2 = x_of(edge.a), x_of(edge.b), y_of(edge.a), y_of(edge.b)
        d, mx, my = _route(x1, y1, x2, y2, depth_of[edge])
        steps = "".join(f' data-step-{p}="{edge.steps.get(p, 0)}"' for p in edge.paths)
        paths_attr = " ".join(str(p) for p in edge.paths)
        title_paths = (
            f" (paths {' and '.join(str(p + 1) for p in edge.paths)})"
            if len(edge.paths) > 1
            else ""
        )
        strokes = len(edge.paths)
        parts: list[str] = []
        if edge.via is None:
            first, last = edge.a.key, edge.b.key
            back = " back" if edge.back else ""
            head = f'<g class="tr plain{back}" data-paths="{paths_attr}"{steps}>'
            parts.append(f"{head}<title>{esc(first)} to {esc(last)}{title_paths}</title>")
        else:
            req = model.by_id.get(edge.via.id)
            href = req_link(model, from_dir, edge.via.id)
            tag = "a" if href else "g"
            label = f"{req.id}: {req.title}" if req else f"{edge.via.id}: {edge.via.label}"
            href_attr = f' href="{esc(href)}"' if href else ""
            parts.append(
                f'<{tag} class="tr{" back" if edge.back else ""}"{href_attr} '
                f'data-paths="{paths_attr}"{steps}>'
                f"<title>{esc(label)}{title_paths}</title>"
            )
        for index, path in enumerate(edge.paths):
            offset = (index - (strokes - 1) / 2) * 8
            shift = f"0,{_num(offset)}" if y1 == y2 else f"{_num(offset)},{_num(offset)}"
            transform = f' transform="translate({shift})"' if offset else ""
            parts.append(
                f'<path class="ln {path_class(path)}" d="{d}"{transform} stroke-width="7"'
                ' stroke-linecap="round" fill="none"/>'
            )
        parts.append(f'<path class="hit" d="{d}"/>')
        if edge.via is not None:
            count = count_of(edge.via.id)
            parts.append(
                _pill(
                    mx - _pill_width(edge.via.id, count) / 2,
                    my,
                    edge.via.id,
                    count,
                    path_class(edge.paths[0]),
                )
            )
            parts.append(_dots(scenarios_of(model, edge.via), mx, my + PILL_HEIGHT / 2 + 10, True))
            parts.append(
                f'<text class="verb" text-anchor="middle">'
                f"{_lines(mx, my + 48 + GROW, edge.via.label, caption_wrap(edge))}</text>"
            )
        parts.append(
            "</a>" if edge.via is not None and req_link(model, from_dir, edge.via.id) else "</g>"
        )
        out.append("".join(parts))
    for node in mp.nodes:
        if not node.options:
            continue
        x, y = x_of(node), y_of(node)
        stem = x
        wrap_at = wrap_of(node)
        row_at = options_top[node.row]
        last_row = row_at
        rows: list[str] = []
        for option in node.options:
            req = model.by_id.get(option.id)
            scenarios = scenarios_of(model, option)
            href = req_link(model, from_dir, option.id)
            tag = "a" if href else "g"
            same = option.id in main_ids
            count = count_of(option.id)
            pill = "" if same else _pill(stem + 24, row_at, option.id, count, "alt")
            below = dots_below(node, option)
            owner = (
                f'<text class="oid"><tspan x="{_num(stem + 22)}" y="{_num(row_at - 3)}">'
                f"{esc(option.id)}</tspan>"
                f'<tspan x="{_num(stem + 22)}" y="{_num(row_at + 11)}">{esc(count)}</tspan></text>'
                if same
                else ""
            )
            dots_left = (
                stem + 34
                if below
                else stem + 24 + (max(len(option.id), len(count)) * 6.6 + 8 if owner else 0)
            )
            dots_y = row_at + PILL_HEIGHT / 2 + 9 if below else row_at + 4
            caption_y = row_at + 26 + (16 if below else 0) + GROW
            caption = _wrap(option.label, wrap_at)
            right = max(
                right,
                stem + 24 + max([len(c) * CHAR * WIDTH_MARGIN for c in caption] + [0]),
                dots_left + len(scenarios) * 11,
            )
            label = f"{req.id}: {req.title}" if req else f"{option.id}: {option.label}"
            href_attr = f' href="{esc(href)}"' if href else ""
            rows.append(
                f'<{tag} class="tr opt"{href_attr} data-option=""><title>{esc(label)}</title>'
                f'<path class="ln alt" '
                f'd="M{_num(stem)},{_num(row_at)} '
                f'L{_num(stem + (18 if same else 12))},{_num(row_at)}" '
                'stroke-width="2" stroke-dasharray="3 3" fill="none"/>'
                + (
                    ""
                    if same
                    else f'<circle class="end" cx="{_num(stem + 16)}" cy="{_num(row_at)}" r="4"/>'
                )
                + pill
                + owner
                + _dots(scenarios, dots_left, dots_y, False)
                + f'<text class="verb">{_lines(stem + 24, caption_y, option.label, wrap_at)}</text>'
                f"</{tag}>"
            )
            last_row = row_at
            row_at += PILL_HEIGHT + (16 if below else 0) + len(caption) * LINE + 16
        out.append(
            f'<path class="stem" d="M{_num(stem)},{_num(y + 14)} L{_num(stem)},{_num(last_row)}" '
            'stroke-width="2"'
            ' stroke-dasharray="3 3" fill="none"/>'
        )
        out.append("".join(rows))
    for node in mp.nodes:
        x, y = x_of(node), y_of(node)
        lead = min(node.paths)
        ring = f' class="{path_class(lead)}"' if node.goal else ""
        cls = f"st{' goal' if node.goal else ''}{' join' if len(node.paths) > 1 else ''}"
        others = [p for p in sorted(node.paths) if p != lead]
        tone = ""
        if node.goal and others:
            arc = 3.14159265 * 26 / (2 * (len(others) + 1))
            tone = "".join(
                f'<circle cx="{_num(x)}" cy="{_num(y)}" r="13" class="tone {path_class(p)}"'
                f' stroke-dasharray="{_tenth(arc)} {_tenth(arc * 2)}"'
                f' stroke-dashoffset="{half_up(-i * 6)}"/>'
                for i, p in enumerate(others)
            )
        starts = [
            i
            for i, p in enumerate(paths)
            if i > 0 and p.steps and p.steps[0].state == node.key and any(o < i for o in node.paths)
        ]
        badges = "".join(
            f'<g class="badge"><circle cx="{_num(x - LANE - at * 20)}" cy="{_num(y + 40)}" r="9"'
            f' class="{path_class(i)}"/><text x="{_num(x - LANE - at * 20)}"'
            f' y="{_num(y + 44)}" text-anchor="middle">{i + 1}</text></g>'
            for at, i in enumerate(starts)
        )
        radius = 13 if node.goal else 12 if len(node.paths) > 1 else 10
        shared = (
            f" (paths {', '.join(str(p + 1) for p in sorted(node.paths))})"
            if len(node.paths) > 1
            else ""
        )
        out.append(
            f'<g class="{cls}" data-state="{esc(node.key)}"><title>{esc(node.key)}{shared}</title>'
            f'<circle cx="{_num(x)}" cy="{_num(y)}" r="{radius}"{ring}/>{tone}'
            f'<text text-anchor="middle">{_lines(x, y - 22, node.key, NAME_WRAP, True)}</text>'
            f"{badges}</g>"
        )
    view_height = top - 16
    full = int(max(width, right + 16) + 0.999)
    return (
        f'<svg class="metro" width="{full}" viewBox="0 0 {full} {_num(view_height)}" '
        f'style="--okfreq-map-width:{half_up(full * 0.85)}px"'
        ' role="group" aria-label="Map of the use case: states joined by steps, the paths joining '
        "at shared"
        ' states; each cited behaviour is a link">' + "".join(out) + "</svg>"
    )


def metro_list(model: Model, paths: list[MainPath], from_dir: str) -> str:
    """Draw the same map for narrow screens: one vertical line per path."""
    parts: list[str] = []
    for path_index, path in enumerate(paths):
        colour = path_class(path_index)
        rows: list[str] = []
        for index, step in enumerate(path.steps):
            options = ""
            for item in step.options:
                href = req_link(model, from_dir, item.id)
                tag = "a" if href else "span"
                href_attr = f' href="{esc(href)}"' if href else ""
                options += (
                    f'<{tag} class="vopt"{href_attr}><b>{esc(item.id)}</b> '
                    f"{esc(item.label)}</{tag}>"
                )
            via = ""
            if step.via:
                req = model.by_id.get(step.via.id)
                href = req_link(model, from_dir, step.via.id)
                tag = "a" if href else "span"
                href_attr = f' href="{esc(href)}"' if href else ""
                via = (
                    f'<{tag} class="vvia"{href_attr}><b>{esc(step.via.id)}</b> · '
                    f"{tests_phrase(len(req.tested_in) if req else 0)} "
                    f"{scenario_dots(req.scenarios if req else [])}"
                    f"<span>{esc(step.via.label)}</span></{tag}>"
                )
            goal = "goal" if index == len(path.steps) - 1 else ""
            rows.append(
                f'<li class="{goal}"><span class="vstate">{esc(step.state)}</span>'
                f"{options}{via}</li>"
            )
        title = esc(path.id or str(path_index + 1))
        parts.append(
            f'<h3 class="pname {colour}">Path {title}: {esc(path.title)}</h3>'
            f'<ol class="vline {colour}">'
            f"{''.join(rows)}</ol>"
        )
    return f'<div class="metro-list">{"".join(parts)}</div>'


def map_summary(model: Model, paths: list[MainPath]) -> str:
    """Return the sentence under the map: the ways through it, against behaviours tested alone.

    A map that cites no behaviour leaves out the second half.
    """
    ids = cited_ids(paths)
    ways = f"{walk_count(model, paths):,}"
    head = f"This map has {ways} different ways through it in 8 steps or fewer."
    if not ids:
        return head
    scenarios = sum(len(model.by_id[i].scenarios) if i in model.by_id else 0 for i in ids)
    return (
        f"{head} Instead of testing each one end to end, the <b>{len(ids)}</b> behaviours on the "
        f"map are tested"
        f" one by one, with <b>{scenarios}</b> scenarios."
    )


__all__ = [
    "MapEdge",
    "MapNode",
    "MetroMap",
    "build_metro_map",
    "half_up",
    "map_summary",
    "metro_list",
    "metro_svg",
    "path_class",
    "walk_count",
]
