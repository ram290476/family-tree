(function () {
  "use strict";

  const data = JSON.parse(document.getElementById("tree-data").textContent);
  const nav = FamilyNav.createNavigator(data);
  const viewport = document.getElementById("viewport");
  const canvas = document.getElementById("canvas");
  const svg = document.getElementById("edges");
  const card = document.getElementById("hover-card");
  const radius = Number(canvas.dataset.radius);
  const textBelow = Number(canvas.dataset.textBelow);
  const spouseInset = Number(canvas.dataset.spouseInset);
  const childGap = Number(canvas.dataset.childGap);

  const parents = data.parents;
  const children = data.children;
  const spouses = data.spouses;
  const ids = nav.ids;
  const PITCH = 168;
  const NODE = 144;
  const HALF = NODE / 2;
  const YSTEP = 228;
  const SUBGAP = 36;
  const PAD = 48;

  const collapsed = new Set();
  let focusId = data.rootId;
  let compareId = null;
  let side = "all";
  let mode = "hourglass";
  let upGen = 2;
  let downGen = 2;
  let extended = false;
  let scale = 0.9;
  let tx = 0;
  let ty = 0;
  let positions = {};
  let layoutSize = { width: 800, height: 600 };
  let searchTimer = null;

  document.documentElement.classList.add("js");

  function nameOf(id) {
    return nav.nameOf(id);
  }

  function centerOf(id) {
    return positions[id] || { x: 0, y: 0 };
  }

  function applyTransform() {
    canvas.style.transform = "translate(" + tx + "px," + ty + "px) scale(" + scale + ")";
    const level = document.getElementById("zoom-level");
    if (level) level.textContent = Math.round(scale * 100) + "%";
    drawMap();
  }

  function clampScale(value, floor) {
    return Math.min(2.4, Math.max(floor == null ? 0.06 : floor, value));
  }

  function poolForSide() {
    if (side === "ram") return nav.side("ram");
    if (side === "leela") return nav.side("leela");
    return ids.slice();
  }

  function visibleIds() {
    const pool = poolForSide();
    let chosen;
    if (mode === "everyone") {
      chosen = pool.slice();
    } else {
      chosen = nav.hourglass(focusId, { up: upGen, down: downGen, extended: extended, pool: pool });
      if (chosen.indexOf(focusId) < 0) chosen.push(focusId);
    }
    return applyCollapse(chosen);
  }

  function applyCollapse(list) {
    const current = {};
    list.forEach(function (id) { current[id] = true; });
    const keep = {};
    keep[focusId] = true;
    const stack = [focusId];
    while (stack.length) {
      const id = stack.pop();
      (parents[id] || []).forEach(function (parent) {
        if (current[parent] && !keep[parent]) {
          keep[parent] = true;
          stack.push(parent);
        }
      });
    }
    let changed = true;
    while (changed) {
      changed = false;
      Object.keys(current).forEach(function (id) {
        if (keep[id]) return;
        const blocked = (parents[id] || []).some(function (parent) {
          return collapsed.has(parent) || !current[parent] && collapsed.has(parent);
        });
        const parentCollapsed = (parents[id] || []).some(function (parent) { return collapsed.has(parent); });
        if (parentCollapsed) {
          delete current[id];
          changed = true;
        }
      });
    }
    return Object.keys(current);
  }

  function layoutPeople(idList) {
    const set = {};
    idList.forEach(function (id) { set[id] = true; });
    const gen = {};
    gen[focusId] = 0;
    for (let pass = 0; pass < idList.length + 2; pass += 1) {
      let changed = false;
      idList.forEach(function (id) {
        if (gen[id] == null) return;
        (spouses[id] || []).forEach(function (spouse) {
          if (set[spouse] && gen[spouse] == null) { gen[spouse] = gen[id]; changed = true; }
        });
        (parents[id] || []).forEach(function (parent) {
          if (set[parent] && gen[parent] == null) { gen[parent] = gen[id] - 1; changed = true; }
        });
        (children[id] || []).forEach(function (child) {
          if (set[child] && gen[child] == null) { gen[child] = gen[id] + 1; changed = true; }
        });
      });
      if (!changed) break;
    }
    idList.forEach(function (id) { if (gen[id] == null) gen[id] = 0; });

    const byPerson = {};
    const atoms = [];
    const seen = {};
    const ordered = idList.slice().sort(function (a, b) { return nameOf(a).localeCompare(nameOf(b)); });
    ordered.forEach(function (start) {
      if (seen[start] || !set[start]) return;
      const members = [];
      const stack = [start];
      while (stack.length) {
        const current = stack.pop();
        if (seen[current] || !set[current]) continue;
        seen[current] = true;
        members.push(current);
        (spouses[current] || []).forEach(function (spouse) {
          if (set[spouse] && gen[spouse] === gen[current] && !seen[spouse]) stack.push(spouse);
        });
      }
      members.sort(function (a, b) {
        if (a === focusId) return -1;
        if (b === focusId) return 1;
        const ap = (parents[a] || []).some(function (parent) { return set[parent]; }) ? 0 : 1;
        const bp = (parents[b] || []).some(function (parent) { return set[parent]; }) ? 0 : 1;
        if (ap !== bp) return ap - bp;
        return nameOf(a).localeCompare(nameOf(b));
      });
      atoms.push(members);
      members.forEach(function (id) { byPerson[id] = members; });
    });

    function parentAtom(id) {
      const pars = (parents[id] || []).filter(function (parent) { return set[parent] && byPerson[parent]; });
      if (!pars.length) return null;
      return byPerson[pars[0]];
    }

    function childAtoms(atom) {
      const generation = gen[atom[0]];
      const out = [];
      const seenAtoms = [];
      idList.forEach(function (id) {
        if (gen[id] !== generation + 1) return;
        if (parentAtom(id) !== atom) return;
        const childAtom = byPerson[id];
        if (seenAtoms.indexOf(childAtom) >= 0) return;
        seenAtoms.push(childAtom);
        out.push(childAtom);
      });
      out.sort(function (a, b) { return nameOf(a[0]).localeCompare(nameOf(b[0])); });
      const focusIndex = out.findIndex(function (atom) { return atom.indexOf(focusId) >= 0; });
      if (focusIndex > 0) {
        const picked = out.splice(focusIndex, 1)[0];
        out.splice(Math.floor(out.length / 2), 0, picked);
      }
      return out;
    }

    function place(atom) {
      const kids = childAtoms(atom);
      const pos = {};
      if (!kids.length) {
        const width = atom.length <= 1 ? NODE : (atom.length - 1) * PITCH + NODE;
        const start = width / 2 - (atom.length - 1) * PITCH / 2;
        atom.forEach(function (id, index) { pos[id] = start + index * PITCH; });
        return { pos: pos, w: width };
      }
      let cursor = 0;
      const mids = [];
      kids.forEach(function (kid, index) {
        if (index) cursor += SUBGAP;
        const part = place(kid);
        Object.keys(part.pos).forEach(function (id) { pos[id] = part.pos[id] + cursor; });
        const xs = kid.map(function (id) { return pos[id]; });
        mids.push(xs.reduce(function (sum, value) { return sum + value; }, 0) / xs.length);
        cursor += part.w;
      });
      const mid = (mids[0] + mids[mids.length - 1]) / 2;
      const start = mid - (atom.length - 1) * PITCH / 2;
      atom.forEach(function (id, index) { pos[id] = start + index * PITCH; });
      let left = Infinity;
      let right = -Infinity;
      Object.keys(pos).forEach(function (id) {
        left = Math.min(left, pos[id] - HALF);
        right = Math.max(right, pos[id] + HALF);
      });
      if (left) {
        Object.keys(pos).forEach(function (id) { pos[id] -= left; });
        right -= left;
      }
      return { pos: pos, w: right };
    }

    const roots = atoms.filter(function (atom) { return !parentAtom(atom[0]); });
    const local = {};
    let cursor = 0;
    roots.forEach(function (atom, index) {
      if (index) cursor += SUBGAP + 24;
      const part = place(atom);
      Object.keys(part.pos).forEach(function (id) { local[id] = part.pos[id] + cursor; });
      cursor += part.w;
    });
    idList.forEach(function (id) {
      if (local[id] == null) local[id] = cursor + HALF;
    });

    const values = Object.keys(local).map(function (id) { return local[id]; });
    const minX = values.length ? Math.min.apply(null, values) : 0;
    const gutter = 150;
    const shift = PAD + HALF + gutter - minX;
    const minGen = Math.min.apply(null, idList.map(function (id) { return genOf(gen, id); }));
    const x = {};
    const y = {};
    idList.forEach(function (id) {
      x[id] = local[id] + shift;
      y[id] = (gen[id] - minGen) * YSTEP + PAD + radius;
    });
    const width = Math.max.apply(null, idList.map(function (id) { return x[id]; })) + HALF + PAD;
    const height = Math.max.apply(null, idList.map(function (id) { return y[id]; })) + radius + textBelow + PAD;
    return { x: x, y: y, gen: gen, width: Math.max(width, 320), height: Math.max(height, 280) };
  }

  function genOf(gen, id) {
    return gen[id];
  }

  function renderLayout(next, animate) {
    positions = {};
    Object.keys(next.x).forEach(function (id) {
      positions[id] = { x: next.x[id], y: next.y[id] };
    });
    layoutSize = { width: next.width, height: next.height };
    canvas.style.width = next.width + "px";
    canvas.style.height = next.height + "px";
    svg.setAttribute("viewBox", "0 0 " + next.width + " " + next.height);
    svg.setAttribute("width", next.width);
    svg.setAttribute("height", next.height);
    const visible = {};
    Object.keys(next.x).forEach(function (id) { visible[id] = true; });
    document.querySelectorAll(".person").forEach(function (node) {
      const id = node.dataset.id;
      const show = Boolean(visible[id]);
      node.classList.toggle("is-hidden", !show);
      node.classList.toggle("is-focus", id === focusId);
      node.classList.toggle("on-path", pathIds().indexOf(id) >= 0);
      if (!show) return;
      node.style.left = next.x[id].toFixed(1) + "px";
      node.style.top = next.y[id].toFixed(1) + "px";
      const toggle = node.querySelector(".branch-toggle");
      if (toggle) {
        const open = !collapsed.has(id);
        toggle.textContent = open ? "Hide" : "Show";
        toggle.setAttribute("aria-expanded", open ? "true" : "false");
      }
    });
    document.querySelectorAll(".gen-label").forEach(function (node) { node.remove(); });
    const generations = {};
    Object.keys(next.gen).forEach(function (id) {
      generations[next.gen[id]] = next.y[id];
    });
    const focusGen = next.gen[focusId] || 0;
    Object.keys(generations).sort(function (a, b) { return Number(a) - Number(b); }).forEach(function (key) {
      const label = document.createElement("p");
      label.className = "gen-label";
      label.style.top = generations[key].toFixed(1) + "px";
      label.textContent = generationLabel(Number(key) - focusGen);
      canvas.appendChild(label);
    });
    drawEdges();
    renderPath();
    if (!animate) applyTransform();
  }

  function generationLabel(delta) {
    if (delta === 0) return "This generation";
    if (delta === -1) return "Parents";
    if (delta === -2) return "Grandparents";
    if (delta < -2) return "Earlier";
    if (delta === 1) return "Children";
    if (delta === 2) return "Grandchildren";
    return "Later";
  }

  function pathIds() {
    const goal = compareId || data.rootId;
    if (!focusId) return [];
    return nav.shortestPath(focusId, goal).ids;
  }

  function drawEdges() {
    const shown = {};
    Object.keys(positions).forEach(function (id) { shown[id] = true; });
    const hops = {};
    const goal = compareId || data.rootId;
    const path = focusId ? nav.shortestPath(focusId, goal) : { ids: [], unconfirmed: [] };
    for (let index = 0; index < path.ids.length - 1; index += 1) {
      const a = path.ids[index];
      const b = path.ids[index + 1];
      hops[a < b ? a + "|" + b : b + "|" + a] = true;
    }
    const groups = new Map();
    ids.forEach(function (child) {
      if (!shown[child]) return;
      const visibleParents = (parents[child] || []).filter(function (parent) { return shown[parent]; });
      if (!visibleParents.length) return;
      visibleParents.sort();
      const confirmed = visibleParents.every(function (parent) {
        return data.parentConfirmed[parent + "|" + child] !== false;
      });
      const key = visibleParents.join(",") + "|" + (confirmed ? "yes" : "no");
      if (!groups.has(key)) groups.set(key, { parents: visibleParents, children: [], confirmed: confirmed });
      groups.get(key).children.push(child);
    });
    const markup = [];
    groups.forEach(function (group) {
      group.children.sort(function (a, b) { return centerOf(a).x - centerOf(b).x; });
      const onPath = group.parents.some(function (parent) {
        return group.children.some(function (child) {
          const key = parent < child ? parent + "|" + child : child + "|" + parent;
          return hops[key];
        });
      });
      markup.push(
        '<g class="' + (group.confirmed ? "family" : "family tentative") + (onPath ? " on-path" : "") + '">' +
          '<path class="edge parent' + (onPath ? " on-path" : "") + '" d="' + familyPath(group.parents, group.children) + '"/>' +
        "</g>"
      );
    });
    const seen = {};
    ids.forEach(function (person) {
      (spouses[person] || []).forEach(function (partner) {
        if (!shown[person] || !shown[partner]) return;
        const key = person < partner ? person + "|" + partner : partner + "|" + person;
        if (seen[key]) return;
        seen[key] = true;
        const confirmed = data.spouseConfirmed[key] !== false;
        const geometry = spouseGeometry(person, partner);
        const onPath = Boolean(hops[key]);
        markup.push(
          '<g class="' + (confirmed ? "spouse-link" : "spouse-link tentative") + (onPath ? " on-path" : "") + '">' +
            '<path class="edge spouse' + (onPath ? " on-path" : "") + '" d="' + geometry[0] + '"/>' +
            '<path class="edge spouse' + (onPath ? " on-path" : "") + '" d="' + geometry[1] + '"/>' +
            '<circle class="spouse-mark" cx="' + geometry[2].toFixed(1) + '" cy="' + geometry[3].toFixed(1) + '" r="3.4"/>' +
          "</g>"
        );
      });
    });
    (data.kinship || []).forEach(function (link) {
      if (!shown[link.a] || !shown[link.b]) return;
      const key = link.a < link.b ? link.a + "|" + link.b : link.b + "|" + link.a;
      markup.push(
        '<g class="' + (link.confirmed ? "kinship" : "kinship tentative") + (hops[key] ? " on-path" : "") + '">' +
          '<path class="edge kinship" d="' + kinshipPath(link.a, link.b) + '"/>' +
        "</g>"
      );
    });
    svg.innerHTML = markup.join("");
  }

  function familyPath(parentIds, childIds) {
    const parentPoints = parentIds.map(centerOf);
    const childPoints = childIds.map(centerOf);
    const anchorX = parentPoints.reduce(function (sum, point) { return sum + point.x; }, 0) / parentPoints.length;
    const anchorY = Math.max.apply(null, parentPoints.map(function (point) { return point.y + radius + textBelow; }));
    const childTop = Math.min.apply(null, childPoints.map(function (point) { return point.y - radius - childGap; }));
    const lane = parentIds.join("").split("").reduce(function (sum, char) { return sum + char.charCodeAt(0); }, 0) % 3;
    const busY = anchorY + Math.max((childTop - anchorY) * (0.38 + 0.14 * lane), 16);
    const xs = childPoints.map(function (point) { return point.x; });
    const left = Math.min(anchorX, Math.min.apply(null, xs));
    const right = Math.max(anchorX, Math.max.apply(null, xs));
    const commands = ["M " + anchorX.toFixed(1) + " " + anchorY.toFixed(1) + " L " + anchorX.toFixed(1) + " " + busY.toFixed(1)];
    if (right - left > 0.5) {
      commands.push("M " + left.toFixed(1) + " " + busY.toFixed(1) + " L " + right.toFixed(1) + " " + busY.toFixed(1));
    }
    childPoints.forEach(function (point) {
      commands.push("M " + point.x.toFixed(1) + " " + busY.toFixed(1) + " L " + point.x.toFixed(1) + " " + (point.y - radius - childGap).toFixed(1));
    });
    return commands.join(" ");
  }

  function spouseGeometry(a, b) {
    const first = centerOf(a);
    const second = centerOf(b);
    const dx = second.x - first.x;
    const dy = second.y - first.y;
    const dist = Math.hypot(dx, dy) || 1;
    const ux = dx / dist;
    const uy = dy / dist;
    const px = -uy;
    const py = ux;
    const inset = dist > spouseInset * 2 ? spouseInset : dist * 0.35;
    const sx = first.x + ux * inset;
    const sy = first.y + uy * inset;
    const ex = second.x - ux * inset;
    const ey = second.y - uy * inset;
    const offset = 3.25;
    function segment(sign) {
      return (
        "M " + (sx + px * offset * sign).toFixed(1) + " " + (sy + py * offset * sign).toFixed(1) +
        " L " + (ex + px * offset * sign).toFixed(1) + " " + (ey + py * offset * sign).toFixed(1)
      );
    }
    return [segment(1), segment(-1), (sx + ex) / 2, (sy + ey) / 2];
  }

  function kinshipPath(a, b) {
    const first = centerOf(a);
    const second = centerOf(b);
    const bus = Math.max(first.y, second.y) + radius + textBelow + 12;
    return (
      "M " + first.x.toFixed(1) + " " + (first.y + radius + textBelow).toFixed(1) +
      " L " + first.x.toFixed(1) + " " + bus.toFixed(1) +
      " L " + second.x.toFixed(1) + " " + bus.toFixed(1) +
      " L " + second.x.toFixed(1) + " " + (second.y + radius + textBelow).toFixed(1)
    );
  }

  function showCard(id) {
    const node = document.getElementById("p-" + id);
    if (!node) return;
    card.hidden = false;
    card.querySelector(".card-name").textContent = node.dataset.name;
    const other = focusId === id ? data.rootId : focusId;
    const stored = data.people && data.people[id];
    card.querySelector(".card-relation").textContent = other === data.rootId && stored && stored.phrase
      ? stored.phrase
      : nav.relationTo(id, other);
    const notes = node.dataset.notes || "";
    const notesNode = card.querySelector(".card-notes");
    notesNode.hidden = !notes;
    notesNode.textContent = notes;
    const sourceNode = card.querySelector(".card-source");
    sourceNode.hidden = true;
    const link = card.querySelector(".card-link");
    const profile = node.dataset.profile || "";
    if (profile.indexOf("http://") === 0 || profile.indexOf("https://") === 0) {
      link.hidden = false;
      link.href = profile;
      link.textContent = "Facebook profile";
    } else {
      link.hidden = true;
      link.removeAttribute("href");
    }
    const instagramLink = card.querySelector(".card-instagram");
    const instagram = node.dataset.instagram || "";
    if (instagramLink && (instagram.indexOf("http://") === 0 || instagram.indexOf("https://") === 0)) {
      instagramLink.hidden = false;
      instagramLink.href = instagram;
    } else if (instagramLink) {
      instagramLink.hidden = true;
      instagramLink.removeAttribute("href");
    }
    if (document.body.classList.contains("show-fan")) {
      const header = document.querySelector("header");
      const nav = document.querySelector(".nav-controls");
      const below = Math.max(
        header ? header.getBoundingClientRect().bottom : 0,
        nav ? nav.getBoundingClientRect().bottom : 0
      );
      const path = document.getElementById("path-bar");
      const pathTop = path ? path.getBoundingClientRect().top : window.innerHeight - 16;
      let top = below + 10;
      const height = card.offsetHeight || 72;
      if (top + height > pathTop - 8) top = Math.max(12, pathTop - height - 8);
      card.style.left = "16px";
      card.style.top = top + "px";
      return;
    }
    const rect = node.getBoundingClientRect();
    const width = card.offsetWidth;
    const height = card.offsetHeight;
    let left = rect.right + 12;
    let top = rect.top;
    if (left + width > window.innerWidth - 12) left = Math.max(12, rect.left - width - 12);
    if (top + height > window.innerHeight - 12) top = window.innerHeight - height - 12;
    card.style.left = Math.max(12, left) + "px";
    card.style.top = Math.max(12, top) + "px";
  }

  function hideCard() {
    card.hidden = true;
  }

  function renderPath() {
    const bar = document.getElementById("path-bar");
    const crumbs = document.getElementById("path-crumbs");
    if (!bar || !crumbs || !focusId) return;
    const goal = compareId || data.rootId;
    const path = nav.shortestPath(focusId, goal);
    let chain = path.ids.slice();
    let flags = path.unconfirmed.slice();
    if (chain.length && chain[chain.length - 1] === data.rootId && chain[0] !== data.rootId) {
      chain.reverse();
      flags.reverse();
    }
    crumbs.innerHTML = "";
    if (!chain.length) {
      crumbs.textContent = "No link between these two yet.";
      return;
    }
    chain.forEach(function (id, index) {
      if (index) {
        const hop = document.createElement("span");
        hop.className = "hop" + (flags[index - 1] ? " unconfirmed" : "");
        hop.textContent = flags[index - 1] ? "unconfirmed" : "→";
        crumbs.appendChild(hop);
      }
      const button = document.createElement("button");
      button.type = "button";
      button.className = "crumb";
      button.dataset.id = id;
      button.textContent = nameOf(id);
      button.addEventListener("click", function () { selectPerson(id, true); });
      crumbs.appendChild(button);
    });
  }

  function reflow(animateTarget) {
    const shown = visibleIds();
    const laid = layoutPeople(shown);
    renderLayout(laid, Boolean(animateTarget));
    if (animateTarget) flyTo(animateTarget, mode === "everyone" ? null : 0.9);
    else centerOn(focusId, mode === "everyone" ? null : 0.9, false);
    updateControls();
    if (document.body.classList.contains("show-list")) renderList();
  }

  function centerOn(id, targetScale, animate) {
    if (!positions[id]) return;
    const next = targetScale == null ? scale : targetScale;
    const nx = viewport.clientWidth / 2 - positions[id].x * next;
    const ny = viewport.clientHeight / 2 - positions[id].y * next;
    if (animate) {
      canvas.style.transition = "transform 480ms ease";
      scale = next;
      tx = nx;
      ty = ny;
      applyTransform();
      window.setTimeout(function () { canvas.style.transition = ""; }, 500);
    } else {
      canvas.style.transition = "";
      scale = next;
      tx = nx;
      ty = ny;
      applyTransform();
    }
  }

  function flyTo(id, targetScale) {
    centerOn(id, targetScale || 0.9, true);
    showCard(id);
  }

  function selectPerson(id, fromSearch) {
    if (collapsed.has(id)) collapsed.delete(id);
    focusId = id;
    const pool = poolForSide();
    if (pool.indexOf(id) < 0) side = "all";
    const searchBox = document.getElementById("search");
    if (searchBox) searchBox.value = nameOf(id);
    hideSuggestions();
    if (document.body.classList.contains("show-fan")) {
      drawFan();
      showCard(id);
      renderPath();
      updateControls();
      return;
    }
    mode = "hourglass";
    reflow(fromSearch ? id : id);
    showCard(id);
  }

  function fanOn() {
    return document.body.classList.contains("show-fan");
  }

  function polar(cx, cy, radiusPx, fraction, lower) {
    const angle = lower ? Math.PI + fraction * Math.PI : Math.PI - fraction * Math.PI;
    return { x: cx + radiusPx * Math.cos(angle), y: cy - radiusPx * Math.sin(angle) };
  }

  function sectorPath(cx, cy, inner, outer, start, end, lower) {
    const steps = Math.max(2, Math.ceil((end - start) * 64));
    let d = "";
    for (let i = 0; i <= steps; i += 1) {
      const point = polar(cx, cy, outer, start + (end - start) * (i / steps), lower);
      d += (i === 0 ? "M " : "L ") + point.x.toFixed(1) + " " + point.y.toFixed(1) + " ";
    }
    for (let i = steps; i >= 0; i -= 1) {
      const point = polar(cx, cy, inner, start + (end - start) * (i / steps), lower);
      d += "L " + point.x.toFixed(1) + " " + point.y.toFixed(1) + " ";
    }
    return d + "Z";
  }

  function photoOf(id) {
    const image = document.querySelector("#p-" + id + " img");
    return image ? image.getAttribute("src") : "";
  }

  function textWidth(text, size) {
    if (!textWidth.canvas) textWidth.canvas = document.createElement("canvas");
    const ctx = textWidth.canvas.getContext("2d");
    ctx.font = size + "px " + getComputedStyle(document.body).fontFamily;
    return ctx.measureText(text).width + 1;
  }

  function wedgeWords(label) {
    const clean = String(label).replace(/\s+/g, " ").trim();
    const neeAt = clean.indexOf(" (née ");
    if (neeAt > 0) return clean.slice(0, neeAt).split(" ").concat([clean.slice(neeAt + 1)]);
    return clean.split(" ").filter(Boolean);
  }

  function ellipsizeTo(text, size, maxWidth) {
    if (textWidth(text, size) <= maxWidth) return text;
    let cut = String(text).trim();
    while (cut.length > 1 && textWidth(cut + "…", size) > maxWidth) cut = cut.slice(0, -1);
    cut = cut.replace(/[\s(]+$/, "");
    return cut ? cut + "…" : "";
  }

  function horizontalSlot(cx, cy, inner, outer, start, end, lower, screenY) {
    if (lower) return horizontalSlot(cx, cy, inner, outer, start, end, false, cy - (screenY - cy));
    const h = cy - screenY;
    if (!(h > 2) || h >= outer - 1) return null;
    const thetaLo = Math.PI - end * Math.PI;
    const thetaHi = Math.PI - start * Math.PI;
    const thetaMin = Math.asin(Math.min(0.999, h / outer));
    const capHi = Math.PI - thetaMin;

    function slotFromAngles(lo, hi) {
      if (hi - lo < 0.04) return null;
      function xAt(theta) {
        const sine = Math.sin(theta);
        if (Math.abs(sine) < 0.02) return null;
        return cx + h * Math.cos(theta) / sine;
      }
      const xLeft = xAt(hi);
      const xRight = xAt(lo);
      if (xLeft == null || xRight == null || xRight - xLeft < 10) return null;
      const inset = 8;
      return { x: (xLeft + xRight) / 2, width: Math.max(8, xRight - xLeft - inset * 2) };
    }

    if (h < inner - 0.5) {
      const cut = Math.asin(Math.min(0.999, h / inner));
      const bands = [[thetaMin, cut], [Math.PI - cut, capHi]];
      let best = null;
      bands.forEach(function (band) {
        const slot = slotFromAngles(Math.max(band[0], thetaLo), Math.min(band[1], thetaHi));
        if (slot && (!best || slot.width > best.width)) best = slot;
      });
      return best;
    }
    return slotFromAngles(Math.max(thetaLo, thetaMin), Math.min(thetaHi, capHi));
  }

  function slotForGlyph(cx, cy, inner, outer, start, end, lower, baseline, size) {
    const samples = [baseline - size * 0.75, baseline - size * 0.28, baseline + size * 0.2];
    let left = -1e9;
    let right = 1e9;
    for (let i = 0; i < samples.length; i += 1) {
      const slot = horizontalSlot(cx, cy, inner, outer, start, end, lower, samples[i]);
      if (!slot) return null;
      left = Math.max(left, slot.x - slot.width / 2);
      right = Math.min(right, slot.x + slot.width / 2);
    }
    if (right - left < 8) return null;
    return { x: (left + right) / 2, width: right - left };
  }

  function hitsPhoto(x, baseline, width, size, photo) {
    if (!photo) return false;
    const left = x - width / 2;
    const right = x + width / 2;
    const top = baseline - size * 0.82;
    const bottom = baseline + size * 0.22;
    const nearestX = Math.max(left, Math.min(photo.x, right));
    const nearestY = Math.max(top, Math.min(photo.y, bottom));
    const dx = nearestX - photo.x;
    const dy = nearestY - photo.y;
    return dx * dx + dy * dy < (photo.r + 3) * (photo.r + 3);
  }

  function layoutWedgeLabel(full, cx, cy, inner, outerR, start, end, lower, photo) {
    const words = wedgeWords(full);
    if (!words.length) return null;
    const textInner = photo ? photo.radius + photo.r + 8 : inner + 12;
    const textOuter = outerR - 8;
    if (textOuter - textInner < 14) return null;

    function trySize(size, n, ellipsize) {
      const lineH = size + 3;
      if (n < 1 || n * lineH > textOuter - textInner + 4) return null;
      const mid = (start + end) / 2;
      const anchor = polar(cx, cy, (textInner + textOuter) / 2, mid, lower);
      const baselines = [];
      for (let i = 0; i < n; i += 1) {
        baselines.push(anchor.y - ((n - 1) * lineH) / 2 + i * lineH + size * 0.32);
      }
      const slots = [];
      for (let i = 0; i < n; i += 1) {
        const slot = slotForGlyph(cx, cy, inner, outerR, start, end, lower, baselines[i], size);
        if (!slot) return null;
        slots.push(slot);
      }
      const lines = [];
      let index = 0;
      for (let li = 0; li < n; li += 1) {
        const last = li === n - 1;
        let line = "";
        while (index < words.length) {
          const next = line ? line + " " + words[index] : words[index];
          if (textWidth(next, size) <= slots[li].width) {
            line = next;
            index += 1;
          } else break;
        }
        if (!line && index < words.length) {
          if (!ellipsize) return null;
          line = ellipsizeTo(words[index], size, slots[li].width);
          index = words.length;
        } else if (last && index < words.length) {
          if (!ellipsize) return null;
          const rest = (line ? line + " " : "") + words.slice(index).join(" ");
          line = ellipsizeTo(rest, size, slots[li].width);
          index = words.length;
        }
        if (!line) continue;
        if (hitsPhoto(slots[li].x, baselines[li], textWidth(line, size), size, photo)) return null;
        lines.push({ text: line, x: slots[li].x, y: baselines[li] });
      }
      if (!lines.length || index < words.length) return null;
      return { size: size, lines: lines };
    }

    for (let size = 14; size >= 9; size -= 1) {
      for (let count = 1; count <= 3; count += 1) {
        const fitted = trySize(size, count, false);
        if (fitted) return fitted;
      }
    }
    for (let count = 3; count >= 1; count -= 1) {
      const fitted = trySize(9, count, true);
      if (fitted) return fitted;
    }
    return null;
  }

  function focusBlock(name, cx, cy, core) {
    const size = 13;
    const maxWidth = 240;
    const words = wedgeWords(name);
    const lines = [];
    let index = 0;
    while (index < words.length && lines.length < 2) {
      let line = words[index];
      index += 1;
      while (index < words.length && textWidth(line + " " + words[index], size) <= maxWidth) {
        line += " " + words[index];
        index += 1;
      }
      if (lines.length === 1 && index < words.length) {
        line = ellipsizeTo((line ? line + " " : "") + words.slice(index).join(" "), size, maxWidth);
        index = words.length;
      } else if (textWidth(line, size) > maxWidth) {
        line = ellipsizeTo(line, size, maxWidth);
      }
      if (line) lines.push(line);
    }
    if (!lines.length) lines.push(initialsOf(name));
    const lineH = 17;
    const widest = lines.reduce(function (max, line) { return Math.max(max, textWidth(line, size)); }, 0);
    const padX = 12;
    const padY = 6;
    const pillW = widest + padX * 2;
    const pillH = lines.length * lineH + padY * 2;
    const top = cy + core + 8;
    const svg = [
      '<rect class="fan-focus-pill" x="' + (cx - pillW / 2).toFixed(1) + '" y="' + top.toFixed(1) +
        '" width="' + pillW.toFixed(1) + '" height="' + pillH.toFixed(1) + '" rx="' + (pillH / 2).toFixed(1) + '"/>',
      '<text class="fan-focus-name" font-size="' + size + '" text-anchor="middle">' +
        lines.map(function (line, lineIndex) {
          const y = top + padY + size * 0.82 + lineIndex * lineH;
          return '<tspan x="' + cx.toFixed(1) + '" y="' + y.toFixed(1) + '">' + escapeXml(line) + "</tspan>";
        }).join("") +
      "</text>"
    ].join("");
    return { svg: svg, bottom: top + pillH };
  }

  function initialsOf(label) {
    const cleaned = label.replace(/\(née [^)]*\)/i, " ").replace(/[()]/g, " ");
    const parts = cleaned.split(/\s+/).filter(function (part) { return part && /[A-Za-z]/.test(part.charAt(0)); });
    if (!parts.length) return "?";
    if (parts.length === 1) return parts[0].charAt(0).toUpperCase();
    return (parts[0].charAt(0) + parts[parts.length - 1].charAt(0)).toUpperCase();
  }

  function drawFan() {
    const chart = document.getElementById("fan-chart");
    const spec = nav.fanChart(focusId);
    const showDown = document.getElementById("fan-descendants").getAttribute("aria-pressed") === "true";
    const rings = Math.max(spec.maxGeneration, 1);
    const downRings = showDown ? Math.max(spec.descendantGenerations, 0) : 0;
    const ring = Math.max(62, Math.min(96, 320 / rings));
    const core = 58;
    const outer = core + rings * ring;
    const lowerOuter = downRings ? core + downRings * ring : 0;
    const pad = 28;
    const width = Math.ceil(outer * 2 + pad * 2);
    const cx = width / 2;
    const cy = pad + outer;
    const focus = focusBlock(nameOf(focusId), cx, cy, core);
    const height = Math.ceil(Math.max(showDown ? cy + lowerOuter + pad : 0, focus.bottom + 16));
    chart.setAttribute("viewBox", "0 0 " + width + " " + height);
    chart.style.width = width + "px";
    chart.style.height = height + "px";
    chart.style.display = "block";
    chart.removeAttribute("hidden");
    layoutSize = { width: width, height: height };
    canvas.style.width = width + "px";
    canvas.style.height = height + "px";
    const parts = ['<defs>'];
    const pieces = spec.wedges.slice();
    if (showDown) spec.descendants.forEach(function (item) { pieces.push(item); });
    pieces.forEach(function (item, index) {
      if (!photoOf(item.id)) return;
      parts.push('<clipPath id="fan-clip-' + index + '"><circle cx="0" cy="0" r="15"/></clipPath>');
    });
    parts.push("</defs>");
    function addWedge(item, index, lower) {
      const inner = core + (item.generation - 1) * ring;
      const outerR = inner + ring;
      const css = "fan-wedge " + item.side + (item.confirmed ? "" : " unconfirmed");
      const opacity = Math.max(0.55, 0.92 - item.generation * 0.08).toFixed(2);
      parts.push(
        '<path class="' + css + '" data-fan="' + item.id + '" d="' + sectorPath(cx, cy, inner, outerR, item.start, item.end, lower) + '" fill-opacity="' + opacity + '"/>'
      );
      const mid = (item.start + item.end) / 2;
      const span = item.end - item.start;
      const full = nameOf(item.id);
      const src = photoOf(item.id);
      const photoAt = src && span > 0.08 ? polar(cx, cy, inner + 24, mid, lower) : null;
      const photo = photoAt ? { x: photoAt.x, y: photoAt.y, r: 15, radius: inner + 24 } : null;
      let layout = layoutWedgeLabel(full, cx, cy, inner, outerR, item.start, item.end, lower, photo);
      let drawPhoto = Boolean(layout && photo);
      if (!layout && photo) {
        layout = layoutWedgeLabel(full, cx, cy, inner, outerR, item.start, item.end, lower, null);
        drawPhoto = false;
      }
      if (!layout) drawPhoto = false;
      if (drawPhoto) {
        parts.push(
          '<g class="fan-photo" transform="translate(' + photoAt.x.toFixed(1) + " " + photoAt.y.toFixed(1) + ')" clip-path="url(#fan-clip-' + index + ')">' +
            '<image href="' + escapeXml(src) + '" x="-15" y="-15" width="30" height="30" preserveAspectRatio="xMidYMid slice"/>' +
          "</g>"
        );
      }
      if (layout) {
        parts.push(
          '<text class="fan-label" font-size="' + layout.size.toFixed(1) + '">' +
            layout.lines.map(function (line) {
              return '<tspan text-anchor="middle" x="' + line.x.toFixed(1) + '" y="' + line.y.toFixed(1) + '">' +
                escapeXml(line.text) + "</tspan>";
            }).join("") +
          "</text>"
        );
      } else {
        const at = polar(cx, cy, inner + ring * 0.62, mid, lower);
        parts.push(
          '<text class="fan-label" text-anchor="middle" dominant-baseline="middle" x="' + at.x.toFixed(1) +
            '" y="' + at.y.toFixed(1) + '" font-size="11">' + escapeXml(initialsOf(full)) + "</text>"
        );
      }
    }
    spec.wedges.forEach(function (item, index) { addWedge(item, index, false); });
    if (showDown) spec.descendants.forEach(function (item, index) { addWedge(item, spec.wedges.length + index, true); });
    const selfPhoto = photoOf(focusId);
    parts.push('<circle class="fan-wedge self" data-fan="' + focusId + '" cx="' + cx + '" cy="' + cy + '" r="' + core + '"/>');
    if (selfPhoto) {
      parts.push(
        '<clipPath id="fan-clip-self"><circle cx="' + cx + '" cy="' + cy + '" r="' + (core - 8) + '"/></clipPath>' +
        '<image class="fan-photo" href="' + escapeXml(selfPhoto) + '" x="' + (cx - core + 8) + '" y="' + (cy - core + 8) +
          '" width="' + (core - 8) * 2 + '" height="' + (core - 8) * 2 + '" clip-path="url(#fan-clip-self)" preserveAspectRatio="xMidYMid slice"/>'
      );
    }
    parts.push(focus.svg);
    chart.innerHTML = parts.join("");
    chart.querySelectorAll("[data-fan]").forEach(function (node) {
      node.addEventListener("click", function (event) {
        event.stopPropagation();
        selectPerson(node.getAttribute("data-fan"), true);
      });
    });
    renderPath();
  }

  function escapeXml(value) {
    return String(value).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function fitView() {
    const floor = document.body.classList.contains("show-fan") || mode === "everyone" ? 0.08 : 0.5;
    const pad = 28;
    const availableW = Math.max(viewport.clientWidth - pad * 2, 80);
    const availableH = Math.max(viewport.clientHeight - pad * 2, 80);
    scale = clampScale(Math.min(availableW / layoutSize.width, availableH / layoutSize.height, 1.25), floor);
    tx = (viewport.clientWidth - layoutSize.width * scale) / 2;
    ty = (viewport.clientHeight - layoutSize.height * scale) / 2;
    canvas.style.transition = "";
    applyTransform();
  }

  function updateControls() {
    document.querySelectorAll("[data-side]").forEach(function (button) {
      button.setAttribute("aria-pressed", button.dataset.side === side ? "true" : "false");
    });
    const upLabel = document.getElementById("gen-up-label");
    const downLabel = document.getElementById("gen-down-label");
    if (upLabel) upLabel.textContent = upGen + " up";
    if (downLabel) downLabel.textContent = downGen + " down";
    const extendedButton = document.getElementById("extended");
    if (extendedButton) extendedButton.setAttribute("aria-pressed", extended ? "true" : "false");
    const whole = document.getElementById("whole-tree");
    if (whole) whole.setAttribute("aria-pressed", mode === "everyone" ? "true" : "false");
    const listButton = document.getElementById("list-toggle");
    if (listButton) listButton.setAttribute("aria-pressed", document.body.classList.contains("show-list") ? "true" : "false");
    const fanButton = document.getElementById("fan-toggle");
    if (fanButton) fanButton.setAttribute("aria-pressed", document.body.classList.contains("show-fan") ? "true" : "false");
    const mapButton = document.getElementById("map-toggle");
    const map = document.getElementById("minimap");
    const fanOn = document.body.classList.contains("show-fan");
    const listOn = document.body.classList.contains("show-list");
    if (mapButton && map) mapButton.setAttribute("aria-pressed", !fanOn && !listOn && !map.hidden ? "true" : "false");
  }

  function drawMap() {
    const map = document.getElementById("map-canvas");
    if (!map || document.getElementById("minimap").hidden) return;
    const ctx = map.getContext("2d");
    const width = map.width;
    const height = map.height;
    ctx.clearRect(0, 0, width, height);
    const worldW = Math.max(layoutSize.width, 1);
    const worldH = Math.max(layoutSize.height, 1);
    const fit = Math.min(width / worldW, height / worldH);
    ctx.fillStyle = "#8d3d2c";
    Object.keys(positions).forEach(function (id) {
      const point = positions[id];
      ctx.beginPath();
      ctx.arc(point.x * fit, point.y * fit, id === focusId ? 3.2 : 2, 0, Math.PI * 2);
      ctx.fill();
    });
    const view = {
      x: -tx / scale,
      y: -ty / scale,
      w: viewport.clientWidth / scale,
      h: viewport.clientHeight / scale
    };
    ctx.strokeStyle = "#241c16";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(view.x * fit, view.y * fit, view.w * fit, view.h * fit);
    map.dataset.fit = String(fit);
  }

  function panFromMap(clientX, clientY) {
    const map = document.getElementById("map-canvas");
    const rect = map.getBoundingClientRect();
    const fit = Number(map.dataset.fit) || 1;
    const worldX = (clientX - rect.left) * (map.width / rect.width) / fit;
    const worldY = (clientY - rect.top) * (map.height / rect.height) / fit;
    tx = viewport.clientWidth / 2 - worldX * scale;
    ty = viewport.clientHeight / 2 - worldY * scale;
    applyTransform();
  }

  function suggestions(query) {
    const needle = query.trim().toLowerCase();
    if (!needle) return [];
    return ids.filter(function (id) {
      const person = data.people[id] || {};
      const haystack = (nameOf(id) + " " + (person.maiden || "")).toLowerCase();
      return haystack.indexOf(needle) >= 0;
    }).slice(0, 8);
  }

  function hideSuggestions() {
    const list = document.getElementById("search-results");
    if (list) list.hidden = true;
    const compareList = document.getElementById("compare-results");
    if (compareList) compareList.hidden = true;
  }

  function showSuggestions(input, list, onPick) {
    const matches = suggestions(input.value);
    list.innerHTML = "";
    if (!matches.length) {
      list.hidden = true;
      return;
    }
    matches.forEach(function (id) {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = nameOf(id);
      button.addEventListener("click", function () { onPick(id); });
      item.appendChild(button);
      list.appendChild(item);
    });
    list.hidden = false;
  }

  function renderList() {
    const host = document.getElementById("list-groups");
    const query = (document.getElementById("list-search").value || "").trim().toLowerCase();
    if (!host) return;
    const shown = visibleIds();
    const laid = layoutPeople(shown);
    const groups = {};
    shown.forEach(function (id) {
      if (query && nameOf(id).toLowerCase().indexOf(query) < 0) return;
      const key = laid.gen[id];
      if (!groups[key]) groups[key] = [];
      groups[key].push(id);
    });
    host.innerHTML = "";
    Object.keys(groups).sort(function (a, b) { return Number(a) - Number(b); }).forEach(function (key) {
      const heading = document.createElement("h2");
      heading.textContent = generationLabel(Number(key) - (laid.gen[focusId] || 0));
      host.appendChild(heading);
      groups[key].sort(function (a, b) { return nameOf(a).localeCompare(nameOf(b)); }).forEach(function (id) {
        const row = document.createElement("button");
        row.type = "button";
        row.className = "list-row";
        const node = document.getElementById("p-" + id);
        const thumb = node ? node.querySelector(".avatar").cloneNode(true) : document.createElement("span");
        thumb.classList.add("thumb");
        const text = document.createElement("span");
        const title = document.createElement("strong");
        title.textContent = nameOf(id);
        const relation = document.createElement("em");
        relation.textContent = nav.relationTo(id, focusId);
        text.appendChild(title);
        text.appendChild(relation);
        row.appendChild(thumb);
        row.appendChild(text);
        row.addEventListener("click", function () {
          document.body.classList.remove("show-list");
          updateControls();
          selectPerson(id, true);
        });
        host.appendChild(row);
      });
    });
  }

  document.querySelectorAll(".person-main").forEach(function (button) {
    const node = button.closest(".person");
    button.addEventListener("click", function (event) {
      event.stopPropagation();
      selectPerson(node.dataset.id, true);
    });
    button.addEventListener("dblclick", function (event) {
      event.stopPropagation();
      focusId = node.dataset.id;
      reflow(null);
      centerOn(node.dataset.id, 1, true);
      showCard(node.dataset.id);
    });
    let lastTap = 0;
    button.addEventListener("pointerup", function (event) {
      if (event.pointerType === "mouse") return;
      const now = Date.now();
      if (now - lastTap < 320) {
        centerOn(node.dataset.id, 1, true);
      }
      lastTap = now;
    });
  });

  document.querySelectorAll(".branch-toggle").forEach(function (button) {
    button.addEventListener("click", function (event) {
      event.stopPropagation();
      const id = button.dataset.branch;
      if (collapsed.has(id)) collapsed.delete(id);
      else collapsed.add(id);
      reflow(null);
      centerOn(focusId, scale, false);
    });
  });

  document.querySelectorAll("[data-side]").forEach(function (button) {
    button.addEventListener("click", function () {
      side = button.dataset.side;
      if (poolForSide().indexOf(focusId) < 0) {
        focusId = side === "leela" ? "leela" : data.rootId;
      }
      reflow(focusId);
    });
  });

  document.getElementById("gen-up-less").addEventListener("click", function () {
    upGen = Math.max(0, upGen - 1);
    mode = "hourglass";
    reflow(focusId);
  });
  document.getElementById("gen-up-more").addEventListener("click", function () {
    upGen = Math.min(6, upGen + 1);
    mode = "hourglass";
    reflow(focusId);
  });
  document.getElementById("gen-down-less").addEventListener("click", function () {
    downGen = Math.max(0, downGen - 1);
    mode = "hourglass";
    reflow(focusId);
  });
  document.getElementById("gen-down-more").addEventListener("click", function () {
    downGen = Math.min(6, downGen + 1);
    mode = "hourglass";
    reflow(focusId);
  });
  document.getElementById("extended").addEventListener("click", function () {
    extended = !extended;
    mode = "hourglass";
    reflow(focusId);
  });
  document.getElementById("whole-tree").addEventListener("click", function () {
    mode = mode === "everyone" ? "hourglass" : "everyone";
    reflow(mode === "hourglass" ? focusId : null);
    if (mode === "everyone") fitView();
  });
  function hideMinimap() {
    const map = document.getElementById("minimap");
    if (map) map.hidden = true;
  }

  function leaveFanAndList() {
    document.body.classList.remove("show-fan", "show-list");
    const chart = document.getElementById("fan-chart");
    if (chart) chart.hidden = true;
  }

  function openTree() {
    const wasFan = document.body.classList.contains("show-fan");
    leaveFanAndList();
    hideMinimap();
    hideCard();
    if (wasFan) reflow(focusId);
    else updateControls();
  }

  function openFan() {
    document.body.classList.remove("show-list");
    document.body.classList.add("show-fan");
    document.getElementById("fan-chart").hidden = false;
    hideMinimap();
    drawFan();
    fitView();
    showCard(focusId);
    updateControls();
  }

  function openList() {
    leaveFanAndList();
    document.body.classList.add("show-list");
    hideMinimap();
    hideCard();
    renderList();
    updateControls();
  }

  function openMap() {
    const wasOther = document.body.classList.contains("show-fan") || document.body.classList.contains("show-list");
    leaveFanAndList();
    document.getElementById("minimap").hidden = false;
    hideCard();
    if (wasOther) reflow(focusId);
    updateControls();
    drawMap();
  }

  document.getElementById("home").addEventListener("click", function () {
    focusId = data.rootId;
    compareId = null;
    mode = "hourglass";
    upGen = 2;
    downGen = 2;
    const compare = document.getElementById("compare");
    if (compare) compare.value = "";
    const searchBox = document.getElementById("search");
    if (searchBox) searchBox.value = nameOf(data.rootId);
    if (document.body.classList.contains("show-fan")) {
      drawFan();
      fitView();
      showCard(focusId);
      updateControls();
      return;
    }
    if (document.body.classList.contains("show-list")) {
      renderList();
      updateControls();
      return;
    }
    reflow(data.rootId);
  });
  document.getElementById("list-toggle").addEventListener("click", function () {
    if (document.body.classList.contains("show-list")) openTree();
    else openList();
  });
  document.getElementById("fan-toggle").addEventListener("click", function () {
    if (document.body.classList.contains("show-fan")) openTree();
    else openFan();
  });
  document.getElementById("fan-descendants").addEventListener("click", function () {
    const button = document.getElementById("fan-descendants");
    const next = button.getAttribute("aria-pressed") !== "true";
    button.setAttribute("aria-pressed", next ? "true" : "false");
    if (!document.body.classList.contains("show-fan")) openFan();
    else {
      hideMinimap();
      document.body.classList.remove("show-list");
      drawFan();
      fitView();
      updateControls();
    }
  });
  document.getElementById("map-toggle").addEventListener("click", function () {
    const fanOn = document.body.classList.contains("show-fan");
    const listOn = document.body.classList.contains("show-list");
    const map = document.getElementById("minimap");
    if (!fanOn && !listOn && map && !map.hidden) openTree();
    else openMap();
  });
  document.getElementById("list-search").addEventListener("input", renderList);

  const search = document.getElementById("search");
  const searchResults = document.getElementById("search-results");
  search.addEventListener("input", function () {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(function () {
      showSuggestions(search, searchResults, function (id) {
        search.value = nameOf(id);
        selectPerson(id, true);
      });
    }, 40);
  });
  const compare = document.getElementById("compare");
  const compareResults = document.getElementById("compare-results");
  const compareBox = document.querySelector(".compare");
  const compareToggle = document.getElementById("compare-toggle");
  function setCompareOpen(open) {
    if (compareBox) compareBox.hidden = !open;
    if (compareToggle) compareToggle.setAttribute("aria-pressed", open ? "true" : "false");
    if (!open) {
      if (compareResults) compareResults.hidden = true;
    } else if (compare) {
      compare.focus();
    }
  }
  if (compareToggle) {
    compareToggle.addEventListener("click", function () {
      setCompareOpen(compareToggle.getAttribute("aria-pressed") !== "true");
    });
  }
  compare.addEventListener("input", function () {
    showSuggestions(compare, compareResults, function (id) {
      compare.value = nameOf(id);
      compareId = id;
      compareResults.hidden = true;
      renderLayout(layoutPeople(visibleIds()), false);
      showCard(focusId);
    });
  });

  document.getElementById("zoom-in").addEventListener("click", function () {
    const rect = viewport.getBoundingClientRect();
    zoomAt(rect.left + viewport.clientWidth / 2, rect.top + viewport.clientHeight / 2, scale * 1.15);
  });
  document.getElementById("zoom-out").addEventListener("click", function () {
    const rect = viewport.getBoundingClientRect();
    zoomAt(rect.left + viewport.clientWidth / 2, rect.top + viewport.clientHeight / 2, scale / 1.15);
  });
  document.getElementById("fit").addEventListener("click", fitView);
  window.addEventListener("resize", function () {
    if (document.body.classList.contains("show-fan") && !card.hidden) showCard(focusId);
  });

  function zoomAt(clientX, clientY, next) {
    const rect = viewport.getBoundingClientRect();
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const worldX = (px - tx) / scale;
    const worldY = (py - ty) / scale;
    scale = clampScale(next, mode === "everyone" ? 0.06 : 0.2);
    tx = px - worldX * scale;
    ty = py - worldY * scale;
    canvas.style.transition = "";
    applyTransform();
  }

  viewport.addEventListener("wheel", function (event) {
    event.preventDefault();
    const factor = event.deltaY < 0 ? 1.08 : 1 / 1.08;
    zoomAt(event.clientX, event.clientY, scale * factor);
  }, { passive: false });

  let drag = null;
  viewport.addEventListener("pointerdown", function (event) {
    if (event.target.closest("button, input, a")) return;
    drag = { x: event.clientX, y: event.clientY, tx: tx, ty: ty, id: event.pointerId };
    viewport.classList.add("is-grabbing");
  });
  viewport.addEventListener("pointermove", function (event) {
    if (!drag || drag.id !== event.pointerId) return;
    tx = drag.tx + (event.clientX - drag.x);
    ty = drag.ty + (event.clientY - drag.y);
    applyTransform();
  });
  function endDrag(event) {
    if (!drag || drag.id !== event.pointerId) return;
    drag = null;
    viewport.classList.remove("is-grabbing");
  }
  viewport.addEventListener("pointerup", endDrag);
  viewport.addEventListener("pointercancel", endDrag);

  const mapCanvas = document.getElementById("map-canvas");
  let mapDrag = false;
  mapCanvas.addEventListener("pointerdown", function (event) {
    mapDrag = true;
    mapCanvas.setPointerCapture(event.pointerId);
    panFromMap(event.clientX, event.clientY);
  });
  mapCanvas.addEventListener("pointermove", function (event) {
    if (!mapDrag) return;
    panFromMap(event.clientX, event.clientY);
  });
  mapCanvas.addEventListener("pointerup", function () { mapDrag = false; });

  const pinches = new Map();
  let pinch = null;
  viewport.addEventListener("pointerdown", function (event) {
    pinches.set(event.pointerId, { x: event.clientX, y: event.clientY });
  });
  viewport.addEventListener("pointerup", function (event) { pinches.delete(event.pointerId); pinch = null; });
  viewport.addEventListener("pointercancel", function (event) { pinches.delete(event.pointerId); pinch = null; });
  viewport.addEventListener("pointermove", function (event) {
    if (!pinches.has(event.pointerId)) return;
    pinches.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const points = Array.from(pinches.values());
    if (points.length < 2) { pinch = null; return; }
    const dist = Math.hypot(points[0].x - points[1].x, points[0].y - points[1].y);
    const midX = (points[0].x + points[1].x) / 2;
    const midY = (points[0].y + points[1].y) / 2;
    if (!pinch) { pinch = { dist: dist, scale: scale }; return; }
    zoomAt(midX, midY, pinch.scale * (dist / pinch.dist));
  });

  document.addEventListener("keydown", function (event) {
    if (event.target.closest("input, textarea")) {
      if (event.key === "Escape") {
        event.target.blur();
        hideSuggestions();
      }
      return;
    }
    if (event.key === "Escape") {
      compareId = null;
      const compareInput = document.getElementById("compare");
      if (compareInput) compareInput.value = "";
      hideCard();
      renderPath();
      drawEdges();
    } else if (event.key === "+" || event.key === "=") {
      zoomAt(window.innerWidth / 2, window.innerHeight / 2, scale * 1.15);
    } else if (event.key === "-" || event.key === "_") {
      zoomAt(window.innerWidth / 2, window.innerHeight / 2, scale / 1.15);
    } else if (event.key === "0") {
      fitView();
    } else if (event.key === "ArrowLeft") {
      tx += 72;
      applyTransform();
    } else if (event.key === "ArrowRight") {
      tx -= 72;
      applyTransform();
    } else if (event.key === "ArrowUp") {
      ty += 72;
      applyTransform();
    } else if (event.key === "ArrowDown") {
      ty -= 72;
      applyTransform();
    }
  });

  const themeButton = document.getElementById("theme-toggle");
  function syncThemeButton() {
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    themeButton.textContent = dark ? "Light" : "Dark";
    themeButton.setAttribute("aria-label", dark ? "Use light mode" : "Use dark mode");
  }
  themeButton.addEventListener("click", function () {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("theme", next); } catch (err) { /* keep the toggle usable */ }
    syncThemeButton();
  });
  syncThemeButton();

  const minimap = document.getElementById("minimap");
  if (window.innerWidth < 720) minimap.hidden = true;
  else minimap.hidden = false;

  reflow(null);
  centerOn(focusId, 0.9, false);
  updateControls();
})();
