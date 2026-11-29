"""Relation normalization, derivation, and the seeded tree."""

import csv
from pathlib import Path

import pytest

from familytree.graph import DataError, Person, Relation, build_graph, classify, describe, load_csvs, sibling_kind
from familytree.layout import NODE_WIDTH, layout_graph

ROOT = Path(__file__).resolve().parents[1]


def person(person_id: str, name: str | None = None) -> Person:
    return Person(
        id=person_id,
        display_name=name or person_id,
        photo="",
        source="manual",
        profile_url="",
        notes="",
    )


def people(*ids: str, **names: str) -> dict[str, Person]:
    return {person_id: person(person_id, names.get(person_id)) for person_id in ids}


def link(person_id: str, relation: str, related_id: str, confirmed: bool = True) -> Relation:
    return Relation(person_id, relation, related_id, confirmed)


def tree(members: dict[str, Person], rows: list[Relation], root: str = "ram"):
    return build_graph(members, rows, root_id=root)


def test_parent_and_child_rows_become_the_same_edge():
    members = people("ram", "father")
    from_parent = tree(members, [link("ram", "parent", "father")])
    from_child = tree(members, [link("father", "child", "ram")])
    assert from_parent.parents["ram"] == {"father"}
    assert from_child.parents["ram"] == {"father"}
    assert from_parent.children["father"] == {"ram"}


def test_spouse_rows_are_symmetric_and_deduped():
    graph = tree(
        people("ram", "wife"),
        [link("ram", "spouse", "wife"), link("wife", "spouse", "ram")],
    )
    assert graph.spouses["ram"] == {"wife"}
    assert graph.spouses["wife"] == {"ram"}
    assert graph.spouse_confirmed[("ram", "wife")] is True


def test_unconfirmed_spouse_stays_unconfirmed():
    graph = tree(people("ram", "wife"), [link("ram", "spouse", "wife", confirmed=False)])
    assert graph.spouse_confirmed[("ram", "wife")] is False


def test_shared_parents_derive_sibling_and_one_shared_parent_derives_half_sibling():
    members = people("ram", "brother", "half", "father", "mother", "other")
    graph = tree(
        members,
        [
            link("ram", "parent", "father"),
            link("ram", "parent", "mother"),
            link("brother", "parent", "father"),
            link("brother", "parent", "mother"),
            link("half", "parent", "father"),
            link("half", "parent", "other"),
        ],
    )
    assert sibling_kind(graph, "ram", "brother") == "sibling"
    assert sibling_kind(graph, "ram", "half") == "half-sibling"
    assert classify(graph, "brother", "ram") == "sibling"
    assert classify(graph, "half", "ram") == "half-sibling"


def test_grandparent_aunt_niece_and_cousin_are_derived():
    members = people("gp", "father", "uncle", "ram", "cousin", "child")
    graph = tree(
        members,
        [
            link("father", "parent", "gp"),
            link("uncle", "parent", "gp"),
            link("ram", "parent", "father"),
            link("cousin", "parent", "uncle"),
            link("child", "parent", "ram"),
        ],
    )
    assert classify(graph, "gp", "ram") == "grandparent"
    assert classify(graph, "ram", "gp") == "grandchild"
    assert classify(graph, "uncle", "ram") == "aunt/uncle"
    assert classify(graph, "ram", "uncle") == "niece/nephew"
    assert classify(graph, "cousin", "ram") == "cousin"
    assert classify(graph, "child", "uncle") == "niece/nephew"


def test_step_parent_and_in_laws_are_derived():
    members = people("ram", "mother", "stepdad", "wife", "brother", "father")
    graph = tree(
        members,
        [
            link("ram", "parent", "mother"),
            link("ram", "parent", "father"),
            link("brother", "parent", "mother"),
            link("brother", "parent", "father"),
            link("mother", "spouse", "stepdad"),
            link("father", "spouse", "mother"),
            link("ram", "spouse", "wife"),
        ],
    )
    # stepdad is also mother's spouse, but he is not ram's parent.
    # father is a parent, so he is not a step-parent.
    assert classify(graph, "stepdad", "ram") == "step-parent"
    assert classify(graph, "ram", "stepdad") == "step-child"
    assert classify(graph, "wife", "father") == "in-law"
    assert classify(graph, "father", "wife") == "in-law"
    assert classify(graph, "wife", "brother") == "in-law"
    assert classify(graph, "brother", "wife") == "in-law"


def test_declared_sibling_must_match_the_derived_relation():
    members = people("ram", "father")
    with pytest.raises(DataError) as caught:
        tree(members, [link("ram", "parent", "father"), link("ram", "sibling", "father")])
    assert "sibling" in caught.value.errors[0]
    assert "father" in caught.value.errors[0]


def test_parent_cycles_are_rejected():
    members = people("ram", "father")
    with pytest.raises(DataError) as caught:
        tree(members, [link("ram", "parent", "father"), link("father", "parent", "ram")])
    assert "loop" in caught.value.errors[0].lower()


def test_unknown_person_is_rejected():
    with pytest.raises(DataError):
        tree(people("ram"), [link("ram", "parent", "missing")])


def test_unconfirmed_cousin_is_kept_when_parents_are_unknown():
    members = people("ram", "praneeth")
    graph = tree(members, [link("ram", "cousin", "praneeth", confirmed=False)])
    label, phrase, _short = describe(graph, "praneeth")
    assert label == "cousin"
    assert phrase == "Cousin of ram"


def test_confirmed_cousin_without_parents_is_rejected():
    with pytest.raises(DataError):
        tree(people("ram", "praneeth"), [link("ram", "cousin", "praneeth")])


def test_seed_relations_to_ram():
    people_rows, relations = load_csvs(ROOT / "data")
    graph = build_graph(people_rows, relations, root_id="ram")
    assert classify(graph, "ram", "ram") == "self"
    assert classify(graph, "leela", "ram") == "spouse"
    assert classify(graph, "haureesh", "ram") == "child"
    assert classify(graph, "thirumala", "ram") == "sibling"
    assert classify(graph, "satya", "ram") == "sibling"
    assert classify(graph, "swamy", "ram") == "parent"
    assert classify(graph, "mother", "ram") == "parent"
    assert classify(graph, "swamy", "haureesh") == "grandparent"
    assert classify(graph, "thirumala", "haureesh") == "aunt/uncle"
    assert classify(graph, "haureesh", "thirumala") == "niece/nephew"
    assert classify(graph, "leela", "thirumala") == "in-law"
    assert classify(graph, "ravi", "ram") == "in-law"
    assert classify(graph, "maheswari", "ram") == "in-law"
    assert describe(graph, "praneeth")[0] == "cousin"
    assert describe(graph, "sharan")[1] == "Cousin of Leela Karicherla"
    assert describe(graph, "kalyani")[1] == "Sibling of Maheswari Teja"
    assert graph.spouse_confirmed[("achuta", "thirumala")] is False


def test_seed_layout_is_top_down_and_does_not_overlap():
    people_rows, relations = load_csvs(ROOT / "data")
    graph = build_graph(people_rows, relations, root_id="ram")
    positions = layout_graph(graph)
    assert positions.y["swamy"] == positions.y["mother"]
    assert positions.y["swamy"] < positions.y["ram"]
    assert positions.y["leela-father"] == positions.y["leela-mother"]
    assert positions.y["leela-father"] < positions.y["leela"]
    assert min(positions.y.values()) > 0
    assert min(positions.x.values()) > NODE_WIDTH / 2
    assert max(positions.x.values()) < positions.width
    assert max(positions.y.values()) < positions.height
    assert positions.y["ram"] == positions.y["leela"] == positions.y["thirumala"] == positions.y["praneeth"]
    assert positions.y["ram"] < positions.y["haureesh"]
    assert abs(((positions.x["ram"] + positions.x["leela"]) / 2) - positions.x["haureesh"]) < 2
    ids = list(graph.people)
    for left in range(len(ids)):
        for right in range(left + 1, len(ids)):
            a, b = ids[left], ids[right]
            same_row = abs(positions.y[a] - positions.y[b]) < 2
            if same_row:
                assert abs(positions.x[a] - positions.x[b]) >= NODE_WIDTH


def test_questions_list_the_unknown_names():
    path = ROOT / "data" / "questions_for_ram.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows
    assert list(rows[0]) == ["question_id", "person", "question", "current_guess", "your_answer"]
    text = " ".join(row["question"].lower() for row in rows)
    for word in (
        "mother",
        "leela",
        "achuta",
        "maheswari",
        "kalyani",
        "papala",
        "venu",
        "sharan",
        "vaddi",
        "satya",
        "rupa",
        "revathi",
        "thirumala",
        "grandparents",
        "shiva prasad",
    ):
        assert word in text
    assert all(row["your_answer"] == "" for row in rows)
    from openpyxl import load_workbook

    sheet = load_workbook(ROOT / "data" / "questions_for_ram.xlsx").active
    excel_rows = list(sheet.iter_rows(values_only=True))
    assert list(excel_rows[0]) == ["question_id", "person", "question", "current_guess", "your_answer"]
    assert len(excel_rows) == len(rows) + 1
