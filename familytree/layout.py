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
KIN_GAP = 220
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
    remaining = [person for person in graph.people if person not in x and _is_structural(graph, person)]
    while remaining:
        block = _connected_block(graph, remaining)
        ancestors = _ancestor_ids(graph, graph.root_id)
        beside_spouse = graph.root_id not in block and not any(person in ancestors for person in block)
        _layout_group(
            graph,
            generations,
            set(block),
            x,
            anchor=_anchor_x(graph, block, x),
            prefer_right=beside_spouse,
        )
        remaining = [person for person in remaining if person not in x]
    _place_loose_kin(graph, generations, x)
    missing = [person for person in graph.people if person not in x]
    if missing:
        cursor = (max(x.values()) if x else 0.0) + FOREST_GAP
        for person in missing:
            x[person] = cursor
            cursor += PERSON_PITCH

    if x:
        shift = LABEL_GUTTER - min(value - INNER_PAD for value in x.values())
        x = {person: value + shift for person, value in x.items()}
    width = (max(x.values()) + INNER_PAD + PAD_RIGHT) if x else 640
    height = (max(y.values()) + AVATAR_R + TEXT_BELOW + PAD_BOTTOM) if y else 480
    return Layout(x=x, y=y, width=width, height=height, generation=dict(generations))


def _declared_relation(graph: Graph, person: str, other: str) -> str | None:
    for row in graph.declared:
        pair = {row.person_id, row.related_id}
        if pair == {person, other}:
            return row.relation
    return None


def _is_structural(graph: Graph, person: str) -> bool:
    return bool(graph.parents[person] or graph.children[person] or graph.spouses[person])


def _declared_neighbors(graph: Graph, person: str) -> set[str]:
    neighbors: set[str] = set()
    for row in graph.declared:
        if row.relation not in {"cousin", "sibling", "half-sibling"}:
            continue
        if row.person_id == person:
            neighbors.add(row.related_id)
        elif row.related_id == person:
            neighbors.add(row.person_id)
    return neighbors


def _place_loose_kin(graph: Graph, generations: dict[str, int], placed: dict[str, float]) -> None:
    """Park cousins and siblings whose parents are still unknown beside their anchor."""

    loose = [person for person in graph.people if person not in placed]
    groups: dict[str, list[str]] = {}
    for person in loose:
        anchors = [other for other in _declared_neighbors(graph, person) if other in placed]
        if not anchors:
            continue
        anchor = min(anchors, key=lambda other: (other != graph.root_id, graph.people[other].display_name.casefold()))
        groups.setdefault(anchor, []).append(person)
    root_x = placed.get(graph.root_id, 0.0)

    def rank(item: tuple[str, list[str]]) -> tuple:
        anchor, members = item
        close = all(_declared_relation(graph, person, anchor) in {"sibling", "half-sibling"} for person in members)
        return (0 if close else 1, placed[anchor])

    for anchor, members in sorted(groups.items(), key=rank):
        members.sort(key=lambda person: graph.people[person].display_name.casefold())
        generation = generations[anchor]
        same = [value for person, value in placed.items() if generations[person] == generation]
        close = all(_declared_relation(graph, person, anchor) in {"sibling", "half-sibling"} for person in members)
        gap = PERSON_PITCH if close else KIN_GAP
        side_left = anchor == graph.root_id or placed[anchor] < root_x
        if side_left:
            cursor = (min(same) if same else placed[anchor]) - gap - (len(members) - 1) * PERSON_PITCH
            for person in members:
                placed[person] = cursor
                cursor += PERSON_PITCH
        else:
            cursor = (max(same) if same else placed[anchor]) + gap
            for person in members:
                placed[person] = cursor
                cursor += PERSON_PITCH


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
    prefer_right: bool = False,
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
        offset = _clear_offset(local, local_center, anchor, placed, generations, prefer_right=prefer_right)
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
    prefer_right: bool = False,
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
    directions = (1,) if prefer_right else (1, -1)
    for step in range(1, 80):
        for direction in directions:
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

    def parent_atoms_of(atom: frozenset[str]) -> list[frozenset[str]]:
        found: list[frozenset[str]] = []
        seen: set[frozenset[str]] = set()
        for person in _ordered(graph, atom):
            parent = parent_of(person)
            if parent is not None and parent != atom and parent not in seen:
                seen.add(parent)
                found.append(parent)
        return found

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

        def child_order(child: frozenset[str]) -> tuple:
            # Keep the root's own household on the right so a spouse's family can sit beside it.
            return (
                1 if graph.root_id in child else 0,
                graph.people[_ordered(graph, child)[0]].display_name.casefold(),
            )

        found.sort(key=child_order)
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

    def place_bridge(roots: list[frozenset[str]]) -> tuple[dict[str, float], float]:
        """Place two (or more) parent families that join at a shared child couple.

        Exclusive children sit under their own parents. The linking couple sits
        in the gap between those families, so both sets of grandparents stay
        above the parents who connect them.
        """

        if len(roots) == 1:
            return place(roots[0])

        exclusive: dict[frozenset[str], list[frozenset[str]]] = {}
        shared: list[frozenset[str]] = []
        seen_shared: set[frozenset[str]] = set()
        for root in roots:
            exclusive[root] = []
            for child in children_of(root):
                if len(parent_atoms_of(child)) >= 2:
                    if child not in seen_shared:
                        seen_shared.add(child)
                        shared.append(child)
                else:
                    exclusive[root].append(child)

        root_index = {root: index for index, root in enumerate(roots)}
        shared_after: dict[int, list[frozenset[str]]] = {index: [] for index in range(len(roots))}
        for child in shared:
            parents = [parent for parent in parent_atoms_of(child) if parent in root_index]
            attach = min((root_index[parent] for parent in parents), default=0)
            shared_after[attach].append(child)

        columns: list[tuple[frozenset[str] | None, list[frozenset[str]]]] = []
        for index, root in enumerate(roots):
            columns.append((root, exclusive[root]))
            if shared_after[index]:
                columns.append((None, shared_after[index]))

        positions: dict[str, float] = {}
        cursor = 0.0
        for index, (root, child_atoms) in enumerate(columns):
            if index:
                cursor += SUBTREE_GAP
            child_pos: dict[str, float] = {}
            child_cursor = 0.0
            for child_index, child in enumerate(child_atoms):
                if child_index:
                    child_cursor += SUBTREE_GAP
                local, width = place(child)
                for person, value in local.items():
                    child_pos[person] = value + child_cursor
                child_cursor += width
            parent_width = _atom_width(len(_ordered(graph, root))) if root is not None else 0.0
            width = max(parent_width, child_cursor)
            child_shift = cursor + (width - child_cursor) / 2
            for person, value in child_pos.items():
                positions[person] = value + child_shift
            if root is not None:
                positions.update(_assign(_ordered(graph, root), cursor + width / 2))
            cursor += width

        if not positions:
            return {}, 0
        left = min(value - INNER_PAD for value in positions.values())
        right = max(value + INNER_PAD for value in positions.values())
        if left:
            positions = {person: value - left for person, value in positions.items()}
            right -= left
        return positions, right

    def atom_neighbors(atom: frozenset[str]) -> list[frozenset[str]]:
        return parent_atoms_of(atom) + children_of(atom)

    roots = [atom for atom in atoms if not parent_atoms_of(atom)]
    seen_roots: set[frozenset[str]] = set()
    components: list[list[frozenset[str]]] = []
    for start in roots:
        if start in seen_roots:
            continue
        stack = [start]
        seen_atoms: set[frozenset[str]] = set()
        while stack:
            current = stack.pop()
            if current in seen_atoms:
                continue
            seen_atoms.add(current)
            stack.extend(atom_neighbors(current))
        component = [atom for atom in roots if atom in seen_atoms]
        component.sort(key=lambda atom: _root_key(graph, atom))
        seen_roots.update(component)
        components.append(component)
    components.sort(key=lambda component: _root_key(graph, component[0]))

    positions: dict[str, float] = {}
    cursor = 0.0
    for index, component in enumerate(components):
        if index:
            cursor += FOREST_GAP
        local, width = place_bridge(component)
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
