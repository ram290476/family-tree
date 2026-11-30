"""Navigation rules: sides, the hourglass, and how two people are related."""

import json
import subprocess
from pathlib import Path

from familytree.render import build_site

ROOT = Path(__file__).resolve().parents[1]


def _embedded(tmp_path):
    output = tmp_path / "site"
    build_site(ROOT / "data", ROOT / "photos", output)
    html = (output / "index.html").read_text(encoding="utf-8")
    raw = html.split('id="tree-data" type="application/json">', 1)[1].split("</script>", 1)[0]
    return json.loads(raw), html


def _nav(data, expression):
    script = """
const fs = require("fs");
const data = JSON.parse(fs.readFileSync(0, "utf8"));
eval(fs.readFileSync("familytree/static/navigate.js", "utf8"));
const nav = FamilyNav.createNavigator(data);
const result = EXPRESSION;
process.stdout.write(JSON.stringify(result));
""".replace("EXPRESSION", expression)
    completed = subprocess.run(
        ["node", "-e", script],
        input=json.dumps(data),
        text=True,
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return json.loads(completed.stdout)


def test_ram_side_excludes_leelas_parents(tmp_path):
    data, _html = _embedded(tmp_path)
    ram_side = set(_nav(data, 'nav.side("ram")'))
    leela_side = set(_nav(data, 'nav.side("leela")'))
    assert "leela" in ram_side
    assert "haureesh" in ram_side
    assert "swamy" in ram_side
    assert "leela-father" not in ram_side
    assert "leela-mother" not in ram_side
    assert "ravi" not in ram_side
    assert "leela-father" in leela_side
    assert "ravi" in leela_side
    assert "ram" in leela_side
    assert "haureesh" in leela_side
    assert "swamy" not in leela_side


def test_hourglass_around_ram_hides_leelas_parents_until_extended(tmp_path):
    data, _html = _embedded(tmp_path)
    plain = set(_nav(data, 'nav.hourglass("ram", {up: 2, down: 2, extended: false})'))
    wide = set(_nav(data, 'nav.hourglass("ram", {up: 2, down: 2, extended: true})'))
    assert {"ram", "leela", "haureesh", "swamy", "mother", "thirumala", "satya"} <= plain
    assert "leela-father" not in plain
    assert "venu" not in plain
    assert "leela-father" in wide
    ram_only = set(_nav(
        data,
        'nav.hourglass("ram", {up: 2, down: 2, extended: true, pool: nav.side("ram")})',
    ))
    assert "leela-father" not in ram_only
    assert "leela" in ram_only


def test_shortest_path_marks_unconfirmed_hops(tmp_path):
    data, _html = _embedded(tmp_path)
    venu = _nav(data, 'nav.shortestPath("ram", "venu")')
    assert venu["ids"][0] == "ram"
    assert venu["ids"][-1] == "venu"
    assert "mother" in venu["ids"]
    assert "appa-rao" in venu["ids"]
    praneeth = _nav(data, 'nav.shortestPath("ram", "praneeth")')
    assert praneeth["ids"][0] == "ram"
    assert praneeth["ids"][-1] == "praneeth"
    assert any(praneeth["unconfirmed"])
    assert _nav(data, 'nav.relationTo("swamy", "ram")') == "Parent"
    assert _nav(data, 'nav.relationTo("thirumala", "ram")') == "Sibling"
    assert _nav(data, 'nav.relationTo("haureesh", "ram")') == "Child"


def test_fan_puts_paternal_ancestors_on_the_left(tmp_path):
    data, html = _embedded(tmp_path)
    fan = _nav(data, 'nav.fanChart("ram")')
    wedges = {item["id"]: item for item in fan["wedges"]}
    assert wedges["swamy"]["side"] == "paternal"
    assert wedges["swamy"]["end"] <= 0.5
    assert wedges["mother"]["side"] == "maternal"
    assert wedges["mother"]["start"] >= 0.5
    assert wedges["ramu-naidu"]["end"] <= wedges["swamy"]["end"]
    assert wedges["narayanamma"]["start"] >= wedges["ramu-naidu"]["start"]
    assert wedges["jama-raju"]["start"] >= 0.5
    assert fan["maxGeneration"] >= 2
    assert "haureesh" in {item["id"] for item in fan["descendants"]}
    father = {item["id"]: item for item in _nav(data, 'nav.fanChart("leela-father")')["wedges"]}
    assert father["thamma-rao"]["side"] == "paternal"
    assert father["thamma-rao"]["end"] <= 0.5
    dharma = {item["id"]: item for item in _nav(data, 'nav.fanChart("dharma")')["wedges"]}
    assert dharma["jama-raju"]["confirmed"] is False
    assert 'id="fan-toggle"' in html
    blob = json.dumps(fan)
    for column in ("birthdate", "address", "phone", "email", "location"):
        assert column not in blob


def test_embedded_json_has_names_and_no_private_details(tmp_path):
    data, html = _embedded(tmp_path)
    blob = json.dumps(data)
    assert data["people"]["leela"]["name"] == "Leela Swaroopa Vellamsetti (née Karicherla)"
    assert data["people"]["leela"]["profileUrl"] == "https://www.facebook.com/leela.karicherla"
    assert data["people"]["leela"]["maiden"] == "Karicherla"
    for part in ("Leela", "Swaroopa", "Karicherla"):
        assert part in data["people"]["leela"]["name"]
    assert data["people"]["satya"]["name"] == "Satya Vani Thunga (née Vallamsetty)"
    assert data["people"]["ram"]["profileUrl"] == ""
    for column in ("birthdate", "address", "phone", "email", "location"):
        assert column not in blob.lower()
    assert 'id="search"' in html
    assert 'id="path-bar"' in html
    assert 'id="compare"' in html
    assert 'id="compare-toggle"' in html
    assert "Compare with…" in html
    assert 'class="compare" hidden' in html
    assert 'data-side="leela"' in html
    assert "navigate.js" in html
