"""Write the static site: circular portraits, elbow lines, and spouse marks."""

from __future__ import annotations

import json
import shutil
from html import escape
from pathlib import Path

from familytree.graph import (
    Graph,
    Person,
    build_graph,
    describe,
    load_csvs,
    public_name,
    visible_kinship,
)
from familytree.layout import AVATAR_R, CHILD_GAP, SPOUSE_INSET, TEXT_BELOW, Layout, layout_graph

_STATIC = Path(__file__).resolve().parent / "static"
_PALETTE = (
    "#7c3a2d",
    "#1f6a56",
    "#2c4578",
    "#8a4b22",
    "#5a3668",
    "#2f5a34",
    "#6e3a38",
    "#1f4e5c",
    "#6b4524",
    "#3d5348",
)
_PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


def build_site(data_dir: Path, photos_dir: Path, output_dir: Path, root_id: str = "ram") -> Graph:
    people, rows = load_csvs(data_dir)
    graph = build_graph(people, rows, root_id=root_id)
    positions = layout_graph(graph)
    write_site(graph, positions, photos_dir, output_dir)
    return graph


def write_site(graph: Graph, positions: Layout, photos_dir: Path, output_dir: Path) -> None:
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    assets = output_dir / "assets"
    assets.mkdir()
    shutil.copyfile(_STATIC / "tree.css", assets / "tree.css")
    shutil.copyfile(_STATIC / "navigate.js", assets / "navigate.js")
    shutil.copyfile(_STATIC / "tree.js", assets / "tree.js")

    photos = _copy_photos(graph, photos_dir, output_dir / "photos")
    (output_dir / "index.html").write_text(
        _page(graph, positions, photos),
        encoding="utf-8",
    )


def _copy_photos(graph: Graph, photos_dir: Path, dest: Path) -> dict[str, str]:
    copied: dict[str, str] = {}
    if not photos_dir.is_dir():
        return copied
    dest.mkdir(parents=True, exist_ok=True)
    for person in graph.people.values():
        source = _find_photo(photos_dir, person)
        if source is None:
            continue
        suffix = source.suffix.lower()
        if suffix not in _PHOTO_EXTENSIONS:
            continue
        target_name = f"{person.id}{suffix}"
        shutil.copyfile(source, dest / target_name)
        copied[person.id] = f"photos/{target_name}"
    if not copied:
        dest.rmdir()
    return copied


def _find_photo(photos_dir: Path, person: Person) -> Path | None:
    candidates: list[Path] = []
    if person.photo:
        candidates.append(photos_dir / person.photo)
    for extension in _PHOTO_EXTENSIONS:
        candidates.append(photos_dir / f"{person.id}{extension}")
        candidates.append(photos_dir / f"{person.id}{extension.upper()}")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _page(graph: Graph, positions: Layout, photos: dict[str, str]) -> str:
    root = graph.people[graph.root_id]
    payload = _payload(graph)
    data = json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(root.display_name)} family tree</title>
  <meta name="description" content="Family tree for {escape(root.display_name)}.">
  <link rel="icon" href="{_favicon()}">
  <link rel="stylesheet" href="assets/tree.css">
  <script>
    (function () {{
      var stored = null;
      try {{ stored = localStorage.getItem("theme"); }} catch (err) {{}}
      var theme = stored || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      document.documentElement.setAttribute("data-theme", theme);
    }})();
  </script>
</head>
<body>
  <header>
    <div class="brand">
      <p class="eyebrow">{escape(_family_name(root.display_name))}</p>
      <h1>Family tree</h1>
    </div>
    <label class="search">
      <span class="visually-hidden">Search people</span>
      <input id="search" type="search" placeholder="Search names" autocomplete="off" aria-label="Search people" aria-controls="search-results">
      <ul id="search-results" hidden></ul>
    </label>
    <div class="header-actions">
      <p class="count">{len(graph.people)} people</p>
      <button type="button" id="theme-toggle">Dark</button>
    </div>
  </header>
  <div class="nav-controls">
    <div class="chips" role="group" aria-label="Which family">
      <button type="button" data-side="all" aria-pressed="true">Everyone</button>
      <button type="button" data-side="ram" aria-pressed="false">Ram's family</button>
      <button type="button" data-side="leela" aria-pressed="false">Leela's family</button>
    </div>
    <div class="stepper" role="group" aria-label="Generations">
      <button type="button" id="gen-up-less" aria-label="Fewer generations above">−</button>
      <span id="gen-up-label">2 up</span>
      <button type="button" id="gen-up-more" aria-label="More generations above">+</button>
      <button type="button" id="gen-down-less" aria-label="Fewer generations below">−</button>
      <span id="gen-down-label">2 down</span>
      <button type="button" id="gen-down-more" aria-label="More generations below">+</button>
    </div>
    <button type="button" id="extended" aria-pressed="false">Cousins</button>
    <button type="button" id="list-toggle" aria-pressed="false">List</button>
    <button type="button" id="fan-toggle" aria-pressed="false">Fan</button>
    <button type="button" id="fan-descendants" aria-pressed="false">Descendants</button>
    <button type="button" id="map-toggle" aria-pressed="false">Map</button>
    <button type="button" id="compare-toggle" aria-pressed="false">Compare with…</button>
    <button type="button" id="home">Home</button>
  </div>
  <div id="stage">
    <div id="viewport">
      <div id="canvas" style="width:{positions.width:.0f}px;height:{positions.height:.0f}px" data-radius="{AVATAR_R}" data-text-below="{TEXT_BELOW}" data-spouse-inset="{SPOUSE_INSET}" data-child-gap="{CHILD_GAP}">
        <svg id="fan-chart" hidden aria-label="Ancestor fan"></svg>
        <svg id="edges" viewBox="0 0 {positions.width:.0f} {positions.height:.0f}" width="{positions.width:.0f}" height="{positions.height:.0f}" aria-hidden="true">
          {_edges_svg(graph, positions)}
        </svg>
        {_generation_labels(graph, positions)}
        {_people_html(graph, positions, photos)}
      </div>
    </div>
    <div id="list-panel">
      <input id="list-search" type="search" placeholder="Filter this list" aria-label="Filter the list">
      <div id="list-groups"></div>
    </div>
    <div id="minimap" hidden>
      <canvas id="map-canvas" width="168" height="112" aria-label="Overview map"></canvas>
    </div>
    <div class="legend" aria-hidden="true">
      <span class="legend-item">
        <svg viewBox="0 0 42 14" width="42" height="14"><path d="M4 2 V7 H38 V12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
        Parent
      </span>
      <span class="legend-item">
        <svg viewBox="0 0 42 14" width="42" height="14"><path d="M4 4 H38 M4 10 H38" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/><circle cx="21" cy="7" r="2.2" fill="currentColor"/></svg>
        Spouse
      </span>
      <span class="legend-item">
        <svg viewBox="0 0 42 14" width="42" height="14"><path d="M4 7 H38" fill="none" stroke="currentColor" stroke-width="1.5" stroke-dasharray="4 3" stroke-linecap="round"/></svg>
        Unconfirmed
      </span>
    </div>
  </div>
  <div id="path-bar">
    <div id="path-crumbs" aria-label="How these people are related"></div>
    <label class="compare" hidden>Compare with
      <input id="compare" type="search" placeholder="Another person" autocomplete="off" aria-label="Compare with another person">
      <ul id="compare-results" hidden></ul>
    </label>
  </div>
  <div class="toolbar" role="toolbar" aria-label="Tree view">
    <button type="button" id="zoom-out" aria-label="Zoom out">−</button>
    <span id="zoom-level">100%</span>
    <button type="button" id="zoom-in" aria-label="Zoom in">+</button>
    <button type="button" id="fit">Fit</button>
    <button type="button" id="whole-tree" aria-pressed="false">Whole tree</button>
  </div>
  <div id="hover-card" hidden>
    <p class="card-name"></p>
    <p class="card-relation"></p>
    <p class="card-notes" hidden></p>
    <p class="card-source" hidden></p>
    <a class="card-link" hidden target="_blank" rel="noopener noreferrer">Facebook profile</a>
    <a class="card-instagram" hidden target="_blank" rel="noopener noreferrer">Instagram profile</a>
  </div>
  <script id="tree-data" type="application/json">{data}</script>
  <script src="assets/navigate.js"></script>
  <script src="assets/tree.js"></script>
</body>
</html>
"""


def _payload(graph: Graph) -> dict:
    def confirmed_key(left: str, right: str) -> str:
        return f"{left}|{right}"

    parent_confirmed = {
        confirmed_key(parent, child): value for (parent, child), value in graph.parent_confirmed.items()
    }
    spouse_confirmed = {
        confirmed_key(a, b): value for (a, b), value in graph.spouse_confirmed.items()
    }
    return {
        "rootId": graph.root_id,
        "radius": AVATAR_R,
        "textBelow": TEXT_BELOW,
        "parents": {person: sorted(parents) for person, parents in graph.parents.items()},
        "children": {person: sorted(children) for person, children in graph.children.items()},
        "spouses": {person: sorted(partners) for person, partners in graph.spouses.items()},
        "parentConfirmed": parent_confirmed,
        "spouseConfirmed": spouse_confirmed,
        "kinship": [
            {"a": row.person_id, "b": row.related_id, "confirmed": row.confirmed}
            for row in visible_kinship(graph)
        ],
        "people": {
            person_id: {
                "name": public_name(person),
                "maiden": person.maiden_name,
                "relation": label,
                "phrase": phrase,
                "profileUrl": person.profile_url,
                "instagramUrl": person.instagram_url,
            }
            for person_id, person in graph.people.items()
            for label, phrase, _short in (describe(graph, person_id),)
        },
    }


def _people_html(graph: Graph, positions: Layout, photos: dict[str, str]) -> str:
    blocks: list[str] = []
    ordered = sorted(graph.people, key=lambda person: (positions.y[person], positions.x[person], person))
    for person_id in ordered:
        person = graph.people[person_id]
        label, phrase, short = describe(graph, person_id)
        shown = public_name(person)
        photo = photos.get(person_id)
        portrait = (
            f'<img src="{escape(photo, quote=True)}" alt="">'
            if photo
            else _avatar_svg(initials(person.display_name), _color_for(person_id))
        )
        branch = ""
        if graph.children[person_id]:
            branch = (
                f'<button type="button" class="branch-toggle" data-branch="{escape(person_id, quote=True)}" '
                'aria-expanded="true">Hide</button>'
            )
        source = person.source if person.source in {"facebook", "instagram"} else ""
        blocks.append(
            f"""<div class="person" id="p-{escape(person_id, quote=True)}" data-id="{escape(person_id, quote=True)}" data-relation="{escape(label, quote=True)}" data-name="{escape(shown, quote=True)}" data-phrase="{escape(phrase, quote=True)}" data-notes="{escape(person.notes, quote=True)}" data-profile="{escape(_public_url(person.profile_url), quote=True)}" data-instagram="{escape(_public_url(person.instagram_url), quote=True)}" data-source="{escape(source, quote=True)}" style="left:{positions.x[person_id]:.1f}px;top:{positions.y[person_id]:.1f}px">
  <button type="button" class="person-main" aria-label="{escape(shown + ', ' + phrase, quote=True)}">
    <span class="avatar">{portrait}</span>
    <span class="name">{escape(person.display_name)}</span>
    <span class="rel">{escape(short)}</span>
  </button>
  {branch}
</div>"""
        )
    return "\n".join(blocks)


def _generation_labels(graph: Graph, positions: Layout) -> str:
    root_generation = graph.generations[graph.root_id]
    root_name = graph.people[graph.root_id].display_name
    rows: dict[int, float] = {}
    for person, generation in graph.generations.items():
        rows[generation] = positions.y[person]
    labels = []
    for generation in sorted(rows):
        text = _generation_label(generation - root_generation, root_name)
        labels.append(
            f'<p class="gen-label" style="top:{rows[generation]:.1f}px">{escape(text)}</p>'
        )
    return "\n".join(labels)


def _generation_label(delta: int, root_name: str) -> str:
    first = root_name.split()[0]
    if delta == 0:
        return f"{first}'s generation"
    if delta == -1:
        return "Parents"
    if delta == -2:
        return "Grandparents"
    if delta <= -3:
        return "Earlier generations"
    if delta == 1:
        return "Children"
    if delta == 2:
        return "Grandchildren"
    return "Later generations"


def _edges_svg(graph: Graph, positions: Layout) -> str:
    parts: list[str] = []
    groups: dict[tuple[tuple[str, ...], bool], list[str]] = {}
    for child, parents in graph.parents.items():
        if not parents:
            continue
        confirmed = all(graph.parent_confirmed.get((parent, child), True) for parent in parents)
        key = (tuple(sorted(parents, key=lambda person: positions.x[person])), confirmed)
        groups.setdefault(key, []).append(child)
    for (parents, confirmed), children in groups.items():
        children = sorted(children, key=lambda person: positions.x[person])
        path = _family_path(parents, children, positions)
        css = "family" if confirmed else "family tentative"
        parent_ids = ",".join(parents)
        child_ids = ",".join(children)
        parts.append(
            f'<g class="{css}" data-parents="{escape(parent_ids, quote=True)}" data-children="{escape(child_ids, quote=True)}">'
            f'<path class="edge parent" d="{path}"/></g>'
        )
    seen: set[tuple[str, str]] = set()
    for person, partners in graph.spouses.items():
        for partner in partners:
            key = (person, partner) if person < partner else (partner, person)
            if key in seen:
                continue
            seen.add(key)
            first, second, mark = _spouse_geometry(key[0], key[1], positions)
            confirmed = graph.spouse_confirmed.get(key, True)
            css = "spouse-link" if confirmed else "spouse-link tentative"
            parts.append(
                f'<g class="{css}" data-a="{escape(key[0], quote=True)}" data-b="{escape(key[1], quote=True)}">'
                f'<path class="edge spouse" d="{first}"/>'
                f'<path class="edge spouse" d="{second}"/>'
                f'<circle class="spouse-mark" cx="{mark[0]:.1f}" cy="{mark[1]:.1f}" r="3.4"/>'
                f"</g>"
            )
    for row in visible_kinship(graph):
        path = _kinship_path(row.person_id, row.related_id, positions)
        css = "kinship" if row.confirmed else "kinship tentative"
        parts.append(
            f'<g class="{css}" data-a="{escape(row.person_id, quote=True)}" data-b="{escape(row.related_id, quote=True)}">'
            f'<path class="edge kinship" d="{path}"/></g>'
        )
    return "\n".join(parts)


def _kinship_path(a: str, b: str, positions: Layout) -> str:
    """Dashed elbow just below the two names, clear of the parent lines above."""

    y1 = positions.y[a] + AVATAR_R + TEXT_BELOW + 12
    y2 = positions.y[b] + AVATAR_R + TEXT_BELOW + 12
    bus = max(y1, y2)
    return (
        f"M {positions.x[a]:.1f} {positions.y[a] + AVATAR_R + TEXT_BELOW:.1f} "
        f"L {positions.x[a]:.1f} {bus:.1f} L {positions.x[b]:.1f} {bus:.1f} "
        f"L {positions.x[b]:.1f} {positions.y[b] + AVATAR_R + TEXT_BELOW:.1f}"
    )


def _public_url(url: str) -> str:
    """Keep public http(s) profile links. Drop anything that is not a plain web URL."""

    if not url:
        return ""
    lowered = url.lower()
    if not (lowered.startswith("https://") or lowered.startswith("http://")):
        return ""
    return url


def _family_path(parents: tuple[str, ...] | list[str], children: list[str], positions: Layout) -> str:
    anchor_x = sum(positions.x[person] for person in parents) / len(parents)
    anchor_y = max(positions.y[person] + AVATAR_R + TEXT_BELOW for person in parents)
    child_top = min(positions.y[child] - AVATAR_R - CHILD_GAP for child in children)
    lane = sum(ord(char) for char in "".join(sorted(parents))) % 3
    bus_y = anchor_y + max((child_top - anchor_y) * (0.38 + 0.14 * lane), 16)
    child_x = [positions.x[child] for child in children]
    left = min([anchor_x, *child_x])
    right = max([anchor_x, *child_x])
    commands = [f"M {anchor_x:.1f} {anchor_y:.1f} L {anchor_x:.1f} {bus_y:.1f}"]
    if right - left > 0.5:
        commands.append(f"M {left:.1f} {bus_y:.1f} L {right:.1f} {bus_y:.1f}")
    for child in children:
        commands.append(
            f"M {positions.x[child]:.1f} {bus_y:.1f} L {positions.x[child]:.1f} {positions.y[child] - AVATAR_R - CHILD_GAP:.1f}"
        )
    return " ".join(commands)


def _spouse_geometry(a: str, b: str, positions: Layout) -> tuple[str, str, tuple[float, float]]:
    x1, y1 = positions.x[a], positions.y[a]
    x2, y2 = positions.x[b], positions.y[b]
    dx, dy = x2 - x1, y2 - y1
    dist = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux
    inset = SPOUSE_INSET if dist > SPOUSE_INSET * 2 else dist * 0.35
    sx, sy = x1 + ux * inset, y1 + uy * inset
    ex, ey = x2 - ux * inset, y2 - uy * inset
    offset = 3.25

    def segment(sign: float) -> str:
        return (
            f"M {sx + px * offset * sign:.1f} {sy + py * offset * sign:.1f} "
            f"L {ex + px * offset * sign:.1f} {ey + py * offset * sign:.1f}"
        )

    return segment(1), segment(-1), ((sx + ex) / 2, (sy + ey) / 2)


def initials(name: str) -> str:
    import re

    cleaned = re.sub(r"\([^)]*\)", " ", name)
    parts = [part for part in cleaned.split() if part[:1].isalpha()]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][0].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def _color_for(person_id: str) -> str:
    total = 0
    for char in person_id:
        total = (total * 33 + ord(char)) & 0xFFFFFFFF
    return _PALETTE[total % len(_PALETTE)]


def _avatar_svg(letters: str, color: str) -> str:
    size = 32 if len(letters) == 1 else 26
    return (
        f'<svg viewBox="0 0 80 80" aria-hidden="true">'
        f'<circle cx="40" cy="40" r="40" fill="{color}"/>'
        f'<text x="40" y="40" text-anchor="middle" dominant-baseline="central" '
        f'font-family="Georgia, Palatino, serif" font-size="{size}" fill="#fffaf3">{escape(letters)}</text>'
        f"</svg>"
    )


def _family_name(display_name: str) -> str:
    parts = [part for part in display_name.split() if part[:1].isalpha() and not part.startswith("(")]
    if len(parts) >= 2:
        return parts[-1]
    return parts[0] if parts else "Family"


def _favicon() -> str:
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'>"
        "<rect width='32' height='32' rx='8' fill='%237c3a2d'/>"
        "<circle cx='16' cy='13' r='5' fill='%23fffaf3'/>"
        "<path d='M8 26c1.5-4 4-6 8-6s6.5 2 8 6' fill='none' stroke='%23fffaf3' stroke-width='2' stroke-linecap='round'/>"
        "</svg>"
    )
    return "data:image/svg+xml," + svg.replace("#", "%23")
