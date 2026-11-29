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
    assert classify(graph, "praneeth", "ram") == "cousin"
    assert classify(graph, "himaja", "ram") == "cousin"
    assert classify(graph, "venu", "ram") == "cousin"
    assert classify(graph, "shiva-prasad", "ram") == "cousin"
    assert classify(graph, "rajesh", "leela") == "cousin"
    assert classify(graph, "sri-lakshmi", "leela") == "cousin"
    assert classify(graph, "ramu-naidu", "ram") == "grandparent"
    assert classify(graph, "jama-raju", "ram") == "grandparent"
    assert classify(graph, "jaggarao", "leela") == "grandparent"
    assert classify(graph, "thamma-rao", "leela") == "grandparent"
    assert classify(graph, "appa-rao", "ram") == "aunt/uncle"
    assert classify(graph, "jagannadham", "ram") == "aunt/uncle"
    assert classify(graph, "dharma", "ram") == "aunt/uncle"
    assert classify(graph, "abhiramm", "ram") == "niece/nephew"
    assert classify(graph, "sai-smaran", "ram") == "niece/nephew"
    assert describe(graph, "kalyani")[1] == "Sibling of Maheswari Teja"
    assert graph.spouse_confirmed[("achuta", "thirumala")] is True
    assert graph.spouse_confirmed[("maheswari", "ravi")] is True
    assert graph.parent_confirmed[("jama-raju", "dharma")] is False
    assert graph.parent_confirmed[("jama-raju", "appa-rao")] is True
    for removed in ("sharan", "rupa", "revathi"):
        assert removed not in graph.people


def test_seed_layout_is_top_down_and_does_not_overlap():
    people_rows, relations = load_csvs(ROOT / "data")
    graph = build_graph(people_rows, relations, root_id="ram")
    positions = layout_graph(graph)
    assert positions.y["ramu-naidu"] == positions.y["narayanamma"] == positions.y["jama-raju"] == positions.y["sanyasamma"]
    assert positions.y["ramu-naidu"] == positions.y["jaggarao"] == positions.y["thamma-rao"]
    assert positions.y["ramu-naidu"] < positions.y["swamy"] == positions.y["mother"] == positions.y["jagannadham"]
    assert positions.y["swamy"] == positions.y["appa-rao"] == positions.y["dharma"] == positions.y["leela-father"]
    assert positions.y["swamy"] < positions.y["ram"]
    assert positions.y["leela-father"] == positions.y["leela-mother"]
    assert positions.y["leela-father"] < positions.y["leela"]
    assert min(positions.y.values()) > 0
    assert min(positions.x.values()) > NODE_WIDTH / 2
    assert max(positions.x.values()) < positions.width
    assert max(positions.y.values()) < positions.height
    assert positions.y["ram"] == positions.y["leela"] == positions.y["thirumala"] == positions.y["praneeth"]
    assert positions.y["ram"] == positions.y["shiva-prasad"] == positions.y["venu"]
    assert positions.y["ram"] < positions.y["haureesh"] == positions.y["abhiramm"] == positions.y["sai-smaran"]
    assert abs(((positions.x["ram"] + positions.x["leela"]) / 2) - positions.x["haureesh"]) < 2
    # Both sets of Ram's grandparents sit above the linking parents, without a hole.
    parental_span = (min(positions.x["ramu-naidu"], positions.x["narayanamma"], positions.x["jama-raju"], positions.x["sanyasamma"]),
                     max(positions.x["ramu-naidu"], positions.x["narayanamma"], positions.x["jama-raju"], positions.x["sanyasamma"]))
    assert parental_span[0] < positions.x["swamy"] < parental_span[1]
    assert parental_span[0] < positions.x["mother"] < parental_span[1]
    ids = list(graph.people)
    for left in range(len(ids)):
        for right in range(left + 1, len(ids)):
            a, b = ids[left], ids[right]
            same_row = abs(positions.y[a] - positions.y[b]) < 2
            if same_row:
                assert abs(positions.x[a] - positions.x[b]) >= NODE_WIDTH


def test_both_sides_of_grandparents_sit_above_the_parents():
    members = people("ram", "father", "mother", "pgf", "pgm", "mgf", "mgm", "uncle", "cousin")
    graph = tree(
        members,
        [
            link("pgf", "spouse", "pgm"),
            link("father", "parent", "pgf"),
            link("father", "parent", "pgm"),
            link("uncle", "parent", "pgf"),
            link("uncle", "parent", "pgm"),
            link("cousin", "parent", "uncle"),
            link("mgf", "spouse", "mgm"),
            link("mother", "parent", "mgf"),
            link("mother", "parent", "mgm"),
            link("father", "spouse", "mother"),
            link("ram", "parent", "father"),
            link("ram", "parent", "mother"),
        ],
    )
    positions = layout_graph(graph)
    assert positions.y["pgf"] == positions.y["pgm"] == positions.y["mgf"] == positions.y["mgm"]
    assert positions.y["pgf"] < positions.y["father"] == positions.y["mother"] == positions.y["uncle"]
    assert positions.y["father"] < positions.y["ram"] == positions.y["cousin"]
    gp_left = min(positions.x[person] for person in ("pgf", "pgm", "mgf", "mgm"))
    gp_right = max(positions.x[person] for person in ("pgf", "pgm", "mgf", "mgm"))
    assert gp_left < positions.x["father"] < gp_right
    assert gp_left < positions.x["mother"] < gp_right
    # The paternal uncle stays under the paternal grandparents, not the maternal pair.
    paternal_mid = (positions.x["pgf"] + positions.x["pgm"]) / 2
    maternal_mid = (positions.x["mgf"] + positions.x["mgm"]) / 2
    assert abs(positions.x["uncle"] - paternal_mid) < abs(positions.x["uncle"] - maternal_mid)
    ids = list(graph.people)
    for left in range(len(ids)):
        for right in range(left + 1, len(ids)):
            a, b = ids[left], ids[right]
            if abs(positions.y[a] - positions.y[b]) < 2:
                assert abs(positions.x[a] - positions.x[b]) >= NODE_WIDTH


def test_questions_list_the_unknown_names():
    path = ROOT / "data" / "questions_for_ram.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows
    assert list(rows[0]) == ["question_id", "person", "question", "current_guess", "your_answer"]
    text = " ".join(row["question"].lower() for row in rows)
    for word in (
        "kalyani",
        "thamma",
        "thata",
        "dharma",
        "maheswari",
        "shiva prasad",
        "jagannadham",
        "siblings",
        "panduranga",
        "indira",
        "haureesh",
        "vaddi",
        "papala",
        "venu",
        "grandmother",
    ):
        assert word in text
    assert all(row["your_answer"] == "" for row in rows)
    from openpyxl import load_workbook

    sheet = load_workbook(ROOT / "data" / "questions_for_ram.xlsx").active
    excel_rows = list(sheet.iter_rows(values_only=True))
    assert list(excel_rows[0]) == ["question_id", "person", "question", "current_guess", "your_answer"]
    assert len(excel_rows) == len(rows) + 1
