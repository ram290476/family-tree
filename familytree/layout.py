"""Place each person in a top-down generation layout."""

from __future__ import annotations

from dataclasses import dataclass

from familytree.graph import Graph

NODE_WIDTH = 144
INNER_PAD = NODE_WIDTH / 2
PERSON_PITCH = 176
SUBTREE_GAP = 88
Y_STEP = 310
AVATAR_R = 38
SPOUSE_INSET = AVATAR_R + 6
CHILD_GAP = 4
TEXT_BELOW = 112
LABEL_GUTTER = 168
PAD_TOP = 36
PAD_RIGHT = 48
PAD_BOTTOM = 56
FOREST_GAP = 160
MIN_CENTER_GAP = NODE_WIDTH + 16


@dataclass
class Layout:
    x: dict[str, float]
    y: dict[str, float]
    width: float
    height: float
    generation: dict[str, int]


def layout_graph(graph: Graph) -> Layout:
    generations = graph.generations
    top_generation = min(generations.values())
    y = {
        person: (generation - top_generation) * Y_STEP + PAD_TOP + AVATAR_R
        for person, generation in generations.items()
    }
    primary = _primary_ids(graph)
    x: dict[str, float] = {}
    if primary:
        _layout_group(graph, generations, primary, x, anchor=None)
    remaining = [person for person in graph.people if person not in x]
    while remaining:
        block = _connected_block(graph, remaining)
        _layout_group(graph, generations, set(block), x, anchor=_anchor_x(graph, block, x))
        remaining = [person for person in graph.people if person not in x]

    if x:
        shift = LABEL_GUTTER - min(value - INNER_PAD for value in x.values())
        x = {person: value + shift for person, value in x.items()}
    width = (max(x.values()) + INNER_PAD + PAD_RIGHT) if x else 640
    height = (max(y.values()) + AVATAR_R + TEXT_BELOW + PAD_BOTTOM) if y else 480
    return Layout(x=x, y=y, width=width, height=height, generation=dict(generations))


def _primary_ids(graph: Graph) -> set[str]:
    """Root, their ancestors, that blood family's descendants, and spouses.

    A spouse is included. The spouse's own parents stay out so they can sit
    beside the root line instead of being pulled into it.
    """

    selected = {graph.root_id}

    def add_ancestors(person: str) -> None:
        for parent in graph.parents[person]:
            if parent not in selected:
                selected.add(parent)
                add_ancestors(parent)

    def add_descendants(person: str) -> None:
        for child in graph.children[person]:
            if child not in selected:
                selected.add(child)
                add_descendants(child)

    add_ancestors(graph.root_id)
    for person in list(selected):
        add_descendants(person)

    queue = list(selected)
    while queue:
        person = queue.pop()
        for spouse in graph.spouses[person]:
            if spouse in selected:
                continue
            selected.add(spouse)
            queue.append(spouse)
            before = set(selected)
            add_descendants(spouse)
            queue.extend(selected - before)
    return selected


def _connected_block(graph: Graph, people: list[str]) -> list[str]:
    allowed = set(people)
    start = people[0]
    seen: set[str] = set()
    stack = [start]
    while stack:
        current = stack.pop()
        if current in seen or current not in allowed:
            continue
        seen.add(current)
        neighbors = (graph.parents[current] | graph.children[current] | graph.spouses[current]) & allowed
        stack.extend(neighbors)
    return [person for person in people if person in seen]


def _anchor_x(graph: Graph, block: list[str], placed: dict[str, float]) -> float | None:
    anchors: list[float] = []
    block_set = set(block)
    for person in block:
        relatives = graph.parents[person] | graph.children[person] | graph.spouses[person]
        for relative in relatives:
            if relative not in block_set and relative in placed:
                anchors.append(placed[relative])
    if not anchors:
        return None
    return sum(anchors) / len(anchors)


def _layout_group(
    graph: Graph,
    generations: dict[str, int],
    people: set[str],
    placed: dict[str, float],
    anchor: float | None,
) -> None:
    local, _width = _layout_forest(graph, generations, people)
    if not local:
        return
    if anchor is None:
        offset = 0.0 if not placed else max(placed.values()) + INNER_PAD + FOREST_GAP
        # The first forest starts with its own left edge at 0.
        if not placed:
            offset = -min(value - INNER_PAD for value in local.values())
    else:
        border = [
            person
            for person in local
            if any(relative in placed for relative in graph.parents[person] | graph.children[person] | graph.spouses[person])
        ]
        if not border:
            border = list(local)
        local_center = sum(local[person] for person in border) / len(border)
        offset = _clear_offset(local, local_center, anchor, placed, generations)
    for person, value in local.items():
        placed[person] = value + offset
    missing = [person for person in people if person not in placed]
    if missing:
        cursor = (max(placed.values()) if placed else 0.0) + FOREST_GAP
        for person in missing:
            placed[person] = cursor
            cursor += PERSON_PITCH


def _clear_offset(
    local: dict[str, float],
    local_center: float,
    desired: float,
    placed: dict[str, float],
    generations: dict[str, int],
) -> float:
    base = desired - local_center

    def fits(offset: float) -> bool:
        for person, value in local.items():
            global_x = value + offset
            for other, other_x in placed.items():
                if generations[other] != generations[person]:
                    continue
                if abs(global_x - other_x) < MIN_CENTER_GAP:
                    return False
        return True

    if fits(base):
        return base
    for step in range(1, 80):
        for direction in (1, -1):
            offset = base + direction * step * 24
            if fits(offset):
                return offset
    if placed:
        return max(placed.values()) + INNER_PAD + FOREST_GAP - min(local.values()) + INNER_PAD
    return base


def _layout_forest(
    graph: Graph,
    generations: dict[str, int],
    people: set[str],
) -> tuple[dict[str, float], float]:
    atoms = _atoms(graph, generations, people)
    if not atoms:
        return {}, 0
    by_person = {person: atom for atom in atoms for person in atom}

    def parent_of(person: str) -> frozenset[str] | None:
        candidates = [parent for parent in graph.parents[person] if parent in by_person]
        if not candidates:
            return None
        comps = {by_person[parent] for parent in candidates}
        if len(comps) == 1:
            return next(iter(comps))
        return by_person[min(candidates)]

    def atom_parent(atom: frozenset[str]) -> frozenset[str] | None:
        for person in _ordered(graph, atom):
            parent = parent_of(person)
            if parent is not None and parent != atom:
                return parent
        return None

    def children_of(atom: frozenset[str]) -> list[frozenset[str]]:
        generation = generations[next(iter(atom))]
        found: list[frozenset[str]] = []
        seen: set[frozenset[str]] = set()
        for person in people:
            if generations[person] != generation + 1:
                continue
            if parent_of(person) != atom:
                continue
            child_atom = by_person[person]
            if child_atom not in seen:
                seen.add(child_atom)
                found.append(child_atom)
        found.sort(key=lambda child: graph.people[_ordered(graph, child)[0]].display_name.casefold())
        return found

    def place(atom: frozenset[str]) -> tuple[dict[str, float], float]:
        members = _ordered(graph, atom)
        child_atoms = children_of(atom)
        if not child_atoms:
            width = _atom_width(len(members))
            return _assign(members, width / 2), width
        parts = [place(child) for child in child_atoms]
        positions: dict[str, float] = {}
        cursor = 0.0
        mids: list[float] = []
        for index, (child_positions, child_width) in enumerate(parts):
            if index:
                cursor += SUBTREE_GAP
            for person, value in child_positions.items():
                positions[person] = value + cursor
            child_members = child_atoms[index]
            mids.append(sum(positions[person] for person in child_members) / len(child_members))
            cursor += child_width
        mid = (mids[0] + mids[-1]) / 2
        positions.update(_assign(members, mid))
        left = min(value - INNER_PAD for value in positions.values())
        right = max(value + INNER_PAD for value in positions.values())
        if left:
            positions = {person: value - left for person, value in positions.items()}
            right -= left
        return positions, right

    roots = [atom for atom in atoms if atom_parent(atom) is None]
    roots.sort(key=lambda atom: _root_key(graph, atom))
    positions: dict[str, float] = {}
    cursor = 0.0
    for index, atom in enumerate(roots):
        if index:
            cursor += FOREST_GAP
        local, width = place(atom)
        for person, value in local.items():
            positions[person] = value + cursor
        cursor += width
    return positions, cursor


def _atoms(graph: Graph, generations: dict[str, int], people: set[str]) -> list[frozenset[str]]:
    seen: set[str] = set()
    atoms: list[frozenset[str]] = []
    ordered_people = sorted(people, key=lambda person: (generations[person], graph.people[person].display_name.casefold(), person))
    for start in ordered_people:
        if start in seen:
            continue
        stack = [start]
        members: list[str] = []
        while stack:
            current = stack.pop()
            if current in seen or current not in people:
                continue
            seen.add(current)
            members.append(current)
            for spouse in graph.spouses[current]:
                if spouse in people and spouse not in seen and generations[spouse] == generations[current]:
                    stack.append(spouse)
        atoms.append(frozenset(members))
    return atoms


def _ordered(graph: Graph, atom: frozenset[str]) -> list[str]:
    def key(person: str) -> tuple:
        return (
            0 if person == graph.root_id else 1,
            0 if graph.parents[person] else 1,
            graph.people[person].display_name.casefold(),
            person,
        )

    return sorted(atom, key=key)


def _root_key(graph: Graph, atom: frozenset[str]) -> tuple:
    ancestors = _ancestor_ids(graph, graph.root_id)
    on_root_line = 0 if any(person == graph.root_id or person in ancestors for person in atom) else 1
    name = graph.people[_ordered(graph, atom)[0]].display_name.casefold()
    return (on_root_line, name)


def _ancestor_ids(graph: Graph, person: str) -> set[str]:
    found: set[str] = set()
    stack = list(graph.parents[person])
    while stack:
        current = stack.pop()
        if current in found:
            continue
        found.add(current)
        stack.extend(graph.parents[current])
    return found


def _atom_width(count: int) -> float:
    if count <= 1:
        return NODE_WIDTH
    return (count - 1) * PERSON_PITCH + NODE_WIDTH


def _assign(members: list[str], center: float) -> dict[str, float]:
    start = center - (len(members) - 1) * PERSON_PITCH / 2
    return {person: start + index * PERSON_PITCH for index, person in enumerate(members)}
