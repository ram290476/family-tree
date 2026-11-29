"""Load the spreadsheets, keep parent/spouse edges, and derive the other relations."""

from __future__ import annotations

import csv
import re
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

# Columns that must never be rendered, even if someone adds them in Excel.
PRIVATE_COLUMNS = {
    "birthdate",
    "birth_date",
    "date_of_birth",
    "dob",
    "birthday",
    "born",
    "age",
    "ages",
    "address",
    "street",
    "street_address",
    "home_address",
    "phone",
    "phone_number",
    "mobile",
    "mobile_number",
    "tel",
    "telephone",
    "email",
    "e_mail",
    "email_address",
    "location",
    "city",
    "state",
    "zip",
    "zipcode",
    "zip_code",
    "postal",
    "postal_code",
    "country",
    "latitude",
    "longitude",
    "lat",
    "lng",
    "hometown",
    "residence",
    "place",
    "birth_place",
    "birthplace",
    "died",
    "death",
    "death_date",
}

PEOPLE_COLUMNS = ("id", "display_name", "photo", "source", "profile_url", "notes")
OPTIONAL_PEOPLE_COLUMNS = ("maiden_name", "instagram_url")
RELATION_COLUMNS = ("person_id", "relation", "related_id", "confirmed")

RELATION_ALIASES = {
    "parent": "parent",
    "parents": "parent",
    "child": "child",
    "children": "child",
    "spouse": "spouse",
    "spouses": "spouse",
    "sibling": "sibling",
    "siblings": "sibling",
    "half-sibling": "half-sibling",
    "half-siblings": "half-sibling",
    "step-parent": "step-parent",
    "step-parents": "step-parent",
    "in-law": "in-law",
    "in-laws": "in-law",
    "grandparent": "grandparent",
    "grandparents": "grandparent",
    "cousin": "cousin",
    "cousins": "cousin",
    "aunt/uncle": "aunt/uncle",
    "aunt": "aunt/uncle",
    "uncle": "aunt/uncle",
    "niece/nephew": "niece/nephew",
    "niece": "niece/nephew",
    "nephew": "niece/nephew",
}

CORE_RELATIONS = {"parent", "child", "spouse"}
DERIVED_RELATIONS = {
    "sibling",
    "half-sibling",
    "step-parent",
    "in-law",
    "grandparent",
    "cousin",
    "aunt/uncle",
    "niece/nephew",
}

SHORT_LABELS = {
    "self": "You",
    "spouse": "Spouse",
    "parent": "Parent",
    "child": "Child",
    "sibling": "Sibling",
    "half-sibling": "Half-sibling",
    "step-parent": "Step-parent",
    "step-child": "Step-child",
    "grandparent": "Grandparent",
    "grandchild": "Grandchild",
    "aunt/uncle": "Aunt / uncle",
    "niece/nephew": "Niece / nephew",
    "cousin": "Cousin",
    "in-law": "In-law",
    "relative": "Relative",
    "unrelated": "Not linked",
}

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
_EMAIL_RE = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.I)
_PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s.\-]?)?(?:\(\d{3}\)|\d{3})[\s.\-]?\d{3}[\s.\-]?\d{4}\b")
_ADDRESS_RE = re.compile(
    r"\b\d{1,6}\s+[A-Za-z0-9.'\- ]{2,40}\s(?:street|st|avenue|ave|road|rd|boulevard|blvd|lane|ln|drive|dr|way|court|ct)\b\.?",
    re.I,
)
_DATE_RE = re.compile(
    r"\b(?:"
    r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+\d{1,2},?\s+\d{4}"
    r"|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+\d{4}"
    r")\b",
    re.I,
)
_AGE_RE = re.compile(r"\b(?:age|aged)\b\s*:?\s*\d{1,3}\b", re.I)
_YEARS_OLD_RE = re.compile(r"\b\d{1,3}\s*(?:years?\s*old|yrs?\s*old|yo)\b", re.I)


class DataError(Exception):
    """The spreadsheets disagree with each other or with the required columns."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


@dataclass(frozen=True)
class Person:
    id: str
    display_name: str
    photo: str
    source: str
    profile_url: str
    notes: str
    maiden_name: str = ""
    instagram_url: str = ""


@dataclass(frozen=True)
class Relation:
    person_id: str
    relation: str
    related_id: str
    confirmed: bool


@dataclass
class Graph:
    people: dict[str, Person]
    parents: dict[str, set[str]]
    children: dict[str, set[str]]
    spouses: dict[str, set[str]]
    parent_confirmed: dict[tuple[str, str], bool]
    spouse_confirmed: dict[tuple[str, str], bool]
    root_id: str
    declared: list[Relation] = field(default_factory=list)
    generations: dict[str, int] = field(default_factory=dict)


def normalize_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def is_private_column(name: str) -> bool:
    return normalize_header(name) in PRIVATE_COLUMNS


def sanitize_text(value: str) -> str:
    """Drop contact details, dates, ages, and street addresses from free text."""

    text = value or ""
    text = _EMAIL_RE.sub("", text)
    text = _PHONE_RE.sub("", text)
    text = _ADDRESS_RE.sub("", text)
    text = _DATE_RE.sub("", text)
    text = _AGE_RE.sub("", text)
    text = _YEARS_OLD_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip(" \t\r\n,;:-")
    return text


def relation_phrase(label: str, root_name: str) -> str:
    if label == "self":
        return "Root of this tree"
    short = SHORT_LABELS.get(label, "Relative")
    return f"{short} of {root_name}"


def short_label(label: str) -> str:
    return SHORT_LABELS.get(label, "Relative")


_NEE_RE = re.compile(r"\s*\(née\s+[^)]*\)", re.I)


def public_name(person: Person) -> str:
    """Name shown on cards, search, and the list. Maiden names use 'née'."""

    base = _NEE_RE.sub("", person.display_name).strip()
    maiden = (person.maiden_name or "").strip()
    if not maiden:
        return base
    return f"{base} (née {maiden})"


def describe(graph: Graph, person_id: str) -> tuple[str, str, str]:
    """Return the label, full phrase, and short caption for person_id against the root.

    Structural parent and spouse links win. A declared cousin or sibling is used
    when the parent links are not known yet.
    """

    root = graph.root_id
    root_name = graph.people[root].display_name
    structural = classify(graph, person_id, root)
    if structural not in {"relative", "unrelated"}:
        return structural, relation_phrase(structural, root_name), short_label(structural)
    for row in graph.declared:
        if row.related_id == person_id:
            other_id = row.person_id
        elif row.person_id == person_id and row.relation in {"cousin", "sibling", "half-sibling"}:
            other_id = row.related_id
        else:
            continue
        if other_id == root:
            return row.relation, relation_phrase(row.relation, root_name), short_label(row.relation)
        pretty = short_label(row.relation)
        other_name = graph.people[other_id].display_name
        return row.relation, f"{pretty} of {other_name}", pretty
    return structural, relation_phrase(structural, root_name), short_label(structural)


def visible_kinship(graph: Graph) -> list[Relation]:
    """Cousin and sibling rows that are not already drawn by shared parents."""

    edges: list[Relation] = []
    seen: set[tuple[str, str]] = set()
    drawn_subject: set[str] = set()
    for row in graph.declared:
        if row.relation not in {"cousin", "sibling", "half-sibling"}:
            continue
        key = tuple(sorted((row.person_id, row.related_id)))
        if key in seen or row.related_id in drawn_subject:
            continue
        actual = classify(graph, row.related_id, row.person_id)
        if actual == row.relation and row.relation != "cousin":
            continue
        if actual == "cousin":
            continue
        seen.add(key)
        drawn_subject.add(row.related_id)
        edges.append(row)
    return edges


def load_csvs(data_dir: Path) -> tuple[dict[str, Person], list[Relation]]:
    people = _load_people(data_dir / "people.csv")
    relations = _load_relations(data_dir / "relations.csv")
    return people, relations


def build_graph(people: dict[str, Person], rows: list[Relation], root_id: str = "ram") -> Graph:
    errors: list[str] = []
    if root_id not in people:
        raise DataError([f"people.csv needs a person with id {root_id}."])

    parents: dict[str, set[str]] = {pid: set() for pid in people}
    children: dict[str, set[str]] = {pid: set() for pid in people}
    spouses: dict[str, set[str]] = {pid: set() for pid in people}
    parent_confirmed: dict[tuple[str, str], bool] = {}
    spouse_confirmed: dict[tuple[str, str], bool] = {}

    for row in rows:
        if row.person_id not in people:
            errors.append(f"relations.csv mentions unknown person {row.person_id}.")
            continue
        if row.related_id not in people:
            errors.append(f"relations.csv mentions unknown person {row.related_id}.")
            continue
        if row.person_id == row.related_id:
            errors.append(f"{row.person_id} cannot be their own {row.relation}.")
            continue
        if row.relation == "parent":
            _add_parent(parents, children, parent_confirmed, row.related_id, row.person_id, row.confirmed)
        elif row.relation == "child":
            _add_parent(parents, children, parent_confirmed, row.person_id, row.related_id, row.confirmed)
        elif row.relation == "spouse":
            _add_spouse(spouses, spouse_confirmed, row.person_id, row.related_id, row.confirmed)
        elif row.relation not in DERIVED_RELATIONS:
            errors.append(
                f"Unknown relation {row.relation!r}. Use parent, child, spouse, sibling, "
                "half-sibling, step-parent, in-law, grandparent, cousin, aunt/uncle, or niece/nephew."
            )

    if errors:
        raise DataError(errors)

    graph = Graph(
        people=people,
        parents=parents,
        children=children,
        spouses=spouses,
        parent_confirmed=parent_confirmed,
        spouse_confirmed=spouse_confirmed,
        root_id=root_id,
        declared=[row for row in rows if row.relation not in CORE_RELATIONS],
    )

    structural: list[str] = []
    cycle = _find_parent_cycle(graph)
    if cycle:
        structural.append("Parent links loop: " + " -> ".join(cycle) + ".")
    else:
        for person, partners in spouses.items():
            for partner in partners:
                if person < partner and (_is_ancestor(graph, person, partner) or _is_ancestor(graph, partner, person)):
                    structural.append(
                        f"{person} and {partner} are marked as spouses, but one is an ancestor of the other."
                    )
        try:
            graph.generations = _assign_generations(graph)
        except DataError as exc:
            structural.extend(exc.errors)

    if structural:
        raise DataError(structural)

    declared_errors: list[str] = []
    for row in graph.declared:
        actual = classify(graph, row.related_id, row.person_id)
        if actual == row.relation:
            continue
        # An unconfirmed cousin or sibling can be recorded before the parents are known.
        if not row.confirmed and actual in {"relative", "unrelated"}:
            continue
        declared_errors.append(
            f"{row.related_id} is not the {row.relation} of {row.person_id}. "
            f"The parent and spouse links make {row.related_id} the {actual} of {row.person_id}."
        )
    if declared_errors:
        raise DataError(declared_errors)
    return graph


def classify(graph: Graph, person_id: str, other_id: str) -> str:
    """Return what person_id is to other_id."""

    if person_id == other_id:
        return "self"
    if person_id in graph.spouses[other_id]:
        return "spouse"
    label = _blood_label(graph, person_id, other_id)
    if label:
        return label
    if _is_in_law(graph, person_id, other_id):
        return "in-law"
    if _connected(graph, person_id, other_id):
        return "relative"
    return "unrelated"


def sibling_kind(graph: Graph, a: str, b: str) -> str | None:
    if a == b:
        return None
    shared = graph.parents[a] & graph.parents[b]
    if not shared:
        return None
    if len(shared) >= 2:
        return "sibling"
    if (graph.parents[a] - shared) or (graph.parents[b] - shared):
        return "half-sibling"
    return "sibling"


def _load_people(path: Path) -> dict[str, Person]:
    if not path.is_file():
        raise DataError([f"Missing {path.name}."])
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise DataError(["people.csv is empty."])
        headers = {normalize_header(name): name for name in reader.fieldnames if name}
        missing = [column for column in PEOPLE_COLUMNS if column not in headers]
        if missing:
            raise DataError(["people.csv is missing columns: " + ", ".join(missing) + "."])
        people: dict[str, Person] = {}
        errors: list[str] = []
        for line_number, raw in enumerate(reader, start=2):
            if raw is None or all(not (value or "").strip() for value in raw.values()):
                continue
            values = {normalize_header(key): (value or "") for key, value in raw.items() if key}
            person_id = values.get("id", "").strip()
            if not _ID_RE.fullmatch(person_id):
                errors.append(f"people.csv line {line_number}: id {person_id!r} should be letters, numbers, _ or -.")
                continue
            if person_id in people:
                errors.append(f"people.csv lists {person_id} more than once.")
                continue
            name = sanitize_text(values.get("display_name", ""))
            if not name:
                errors.append(f"people.csv line {line_number}: {person_id} needs a display_name.")
                continue
            source = values.get("source", "").strip().lower()
            if source not in {"facebook", "instagram", "manual", ""}:
                source = ""
            people[person_id] = Person(
                id=person_id,
                display_name=name,
                photo=_clean_photo(values.get("photo", "")),
                source=source,
                profile_url=_clean_url(values.get("profile_url", "")),
                notes=sanitize_text(values.get("notes", "")),
                maiden_name=sanitize_text(values.get("maiden_name", "")),
                instagram_url=_clean_url(values.get("instagram_url", "")),
            )
    if errors:
        raise DataError(errors)
    if not people:
        raise DataError(["people.csv has no people."])
    return people


def _load_relations(path: Path) -> list[Relation]:
    if not path.is_file():
        raise DataError([f"Missing {path.name}."])
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise DataError(["relations.csv is empty."])
        headers = {normalize_header(name) for name in reader.fieldnames if name}
        missing = [column for column in RELATION_COLUMNS if column not in headers]
        if missing:
            raise DataError(["relations.csv is missing columns: " + ", ".join(missing) + "."])
        rows: list[Relation] = []
        errors: list[str] = []
        for line_number, raw in enumerate(reader, start=2):
            if raw is None or all(not (value or "").strip() for value in raw.values()):
                continue
            values = {normalize_header(key): (value or "").strip() for key, value in raw.items() if key}
            relation = _canonicalize_relation(values.get("relation", ""))
            if relation is None:
                errors.append(
                    f"relations.csv line {line_number}: unknown relation {values.get('relation', '')!r}."
                )
                continue
            try:
                confirmed = _parse_confirmed(values.get("confirmed", ""))
            except ValueError:
                errors.append(
                    f"relations.csv line {line_number}: confirmed must be yes or no, not {values.get('confirmed', '')!r}."
                )
                continue
            person_id = values.get("person_id", "")
            related_id = values.get("related_id", "")
            if not person_id or not related_id:
                errors.append(f"relations.csv line {line_number}: person_id and related_id are both required.")
                continue
            rows.append(Relation(person_id, relation, related_id, confirmed))
    if errors:
        raise DataError(errors)
    return rows


def _canonicalize_relation(value: str) -> str | None:
    token = re.sub(r"[\s_]+", "-", value.strip().lower())
    return RELATION_ALIASES.get(token)


def _parse_confirmed(value: str) -> bool:
    token = value.strip().lower()
    if token in {"yes", "y", "true"}:
        return True
    if token in {"no", "n", "false"}:
        return False
    raise ValueError(value)


def _clean_photo(value: str) -> str:
    name = Path(value.strip()).name
    if name and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        return name
    return ""


def _clean_url(value: str) -> str:
    url = value.strip()
    if not (url.startswith("https://") or url.startswith("http://")):
        return ""
    host = url.split("://", 1)[1].split("/", 1)[0]
    if "@" in host:
        return ""
    return url


def _add_parent(
    parents: dict[str, set[str]],
    children: dict[str, set[str]],
    confirmed_map: dict[tuple[str, str], bool],
    parent: str,
    child: str,
    confirmed: bool,
) -> None:
    parents[child].add(parent)
    children[parent].add(child)
    key = (parent, child)
    if key in confirmed_map:
        confirmed_map[key] = confirmed_map[key] and confirmed
    else:
        confirmed_map[key] = confirmed


def _add_spouse(
    spouses: dict[str, set[str]],
    confirmed_map: dict[tuple[str, str], bool],
    a: str,
    b: str,
    confirmed: bool,
) -> None:
    spouses[a].add(b)
    spouses[b].add(a)
    key = (a, b) if a < b else (b, a)
    if key in confirmed_map:
        confirmed_map[key] = confirmed_map[key] and confirmed
    else:
        confirmed_map[key] = confirmed


def _find_parent_cycle(graph: Graph) -> list[str] | None:
    visiting: set[str] = set()
    visited: set[str] = set()
    stack: list[str] = []

    def walk(node: str) -> list[str] | None:
        if node in visiting:
            return stack[stack.index(node) :] + [node]
        if node in visited:
            return None
        visiting.add(node)
        stack.append(node)
        for parent in sorted(graph.parents[node]):
            cycle = walk(parent)
            if cycle:
                return cycle
        stack.pop()
        visiting.remove(node)
        visited.add(node)
        return None

    for person in sorted(graph.people):
        cycle = walk(person)
        if cycle:
            return cycle
    return None


def _is_ancestor(graph: Graph, ancestor: str, person: str) -> bool:
    return ancestor in _ancestors(graph, person)


def _ancestors(graph: Graph, person: str) -> dict[str, int]:
    distances: dict[str, int] = {}
    queue: deque[tuple[str, int]] = deque([(person, 0)])
    while queue:
        current, depth = queue.popleft()
        for parent in graph.parents[current]:
            if parent not in distances:
                distances[parent] = depth + 1
                queue.append((parent, depth + 1))
    return distances


def _assign_generations(graph: Graph) -> dict[str, int]:
    generations: dict[str, int] = {graph.root_id: 0}
    errors: list[str] = []

    def propagate() -> None:
        for _ in range(len(graph.people) + 1):
            changed = False
            for child, pars in graph.parents.items():
                for parent in pars:
                    changed = _link(generations, errors, child, parent, 1) or changed
            seen: set[tuple[str, str]] = set()
            for person, partners in graph.spouses.items():
                for partner in partners:
                    key = (person, partner) if person < partner else (partner, person)
                    if key in seen:
                        continue
                    seen.add(key)
                    changed = _link(generations, errors, person, partner, 0) or changed
            for row in graph.declared:
                # Confirmed rows are checked against the parent links. Only an
                # unconfirmed cousin or sibling needs a generation of its own.
                if row.confirmed or row.relation not in {"cousin", "sibling", "half-sibling"}:
                    continue
                changed = _link(generations, errors, row.person_id, row.related_id, 0) or changed
            if errors or not changed:
                return
        errors.append("Could not settle a generation for every person.")

    propagate()
    for person in sorted(graph.people):
        if person not in generations and not errors:
            generations[person] = 0
            propagate()
    if errors:
        raise DataError(errors)
    return generations


def _link(generations: dict[str, int], errors: list[str], a: str, b: str, delta: int) -> bool:
    """Keep generation[a] = generation[b] + delta. delta is 1 for a child and 0 for a spouse."""

    if a in generations and b in generations:
        if generations[a] != generations[b] + delta:
            if delta == 0:
                errors.append(f"{a} and {b} are spouses but fall in different generations.")
            else:
                errors.append(f"{b} and {a} have parent links that disagree on their generations.")
        return False
    if b in generations and a not in generations:
        generations[a] = generations[b] + delta
        return True
    if a in generations and b not in generations:
        generations[b] = generations[a] - delta
        return True
    return False


def _blood_label(graph: Graph, person: str, other: str) -> str | None:
    if person == other:
        return None
    if person in graph.parents[other]:
        return "parent"
    if other in graph.parents[person]:
        return "child"
    kind = sibling_kind(graph, person, other)
    if kind:
        return kind
    if _is_step_parent(graph, person, other):
        return "step-parent"
    if _is_step_parent(graph, other, person):
        return "step-child"
    ancestors_of_other = _ancestors(graph, other)
    if ancestors_of_other.get(person, 0) >= 2:
        return "grandparent"
    ancestors_of_person = _ancestors(graph, person)
    if ancestors_of_person.get(other, 0) >= 2:
        return "grandchild"
    if _is_aunt_or_uncle(graph, person, other):
        return "aunt/uncle"
    if _is_aunt_or_uncle(graph, other, person):
        return "niece/nephew"
    if _is_cousin(graph, person, other):
        return "cousin"
    return None


def _is_step_parent(graph: Graph, person: str, other: str) -> bool:
    if person in graph.parents[other]:
        return False
    return any(person in graph.spouses[parent] for parent in graph.parents[other])


def _is_aunt_or_uncle(graph: Graph, person: str, other: str) -> bool:
    if person == other or _is_ancestor(graph, person, other):
        return False
    for ancestor in _ancestors(graph, other):
        if sibling_kind(graph, person, ancestor):
            return True
        if any(sibling_kind(graph, spouse, ancestor) for spouse in graph.spouses[person]):
            return True
    return False


def _is_cousin(graph: Graph, person: str, other: str) -> bool:
    if person == other:
        return False
    mine = _ancestors(graph, person)
    theirs = _ancestors(graph, other)
    for ancestor in set(mine) & set(theirs):
        if mine[ancestor] >= 2 and theirs[ancestor] >= 2:
            return True
    return False


def _is_in_law(graph: Graph, person: str, other: str) -> bool:
    if person == other:
        return False
    if _direct_in_law(graph, person, other):
        return True
    # Spouse of a sibling-in-law, such as a brother's wife or a wife's brother's wife.
    for spouse in graph.spouses[person]:
        if _blood_label(graph, spouse, other) or _direct_in_law(graph, spouse, other):
            return True
    return False


def _direct_in_law(graph: Graph, person: str, other: str) -> bool:
    if person == other:
        return False
    for spouse in graph.spouses[other]:
        if _blood_label(graph, person, spouse):
            return True
    for spouse in graph.spouses[person]:
        if _blood_label(graph, spouse, other):
            return True
    return False


def _connected(graph: Graph, start: str, goal: str) -> bool:
    seen: set[str] = set()
    queue: deque[str] = deque([start])
    while queue:
        current = queue.popleft()
        if current == goal:
            return True
        if current in seen:
            continue
        seen.add(current)
        neighbors = graph.parents[current] | graph.children[current] | graph.spouses[current]
        queue.extend(neighbors - seen)
    return False
