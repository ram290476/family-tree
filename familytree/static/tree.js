(function () {
  "use strict";

  const data = JSON.parse(document.getElementById("tree-data").textContent);
  const viewport = document.getElementById("viewport");
  const canvas = document.getElementById("canvas");
  const svg = document.getElementById("edges");
  const card = document.getElementById("hover-card");
  const radius = Number(canvas.dataset.radius);
  const textBelow = Number(canvas.dataset.textBelow);
  const spouseInset = Number(canvas.dataset.spouseInset);
  const childGap = Number(canvas.dataset.childGap);
  const treeWidth = parseFloat(canvas.style.width);
  const treeHeight = parseFloat(canvas.style.height);

  const parents = data.parents;
  const children = data.children;
  const spouses = data.spouses;
  const ids = Object.keys(parents);
  const collapsed = new Set();
  let focusId = null;
  let scale = 1;
  let tx = 0;
  let ty = 0;
  let userMoved = false;

  document.documentElement.classList.add("js");

  function centerOf(id) {
    const node = document.getElementById("p-" + id);
    return { x: parseFloat(node.style.left), y: parseFloat(node.style.top) };
  }

  function applyTransform() {
    canvas.style.transform = "translate(" + tx + "px," + ty + "px) scale(" + scale + ")";
    document.getElementById("zoom-level").textContent = Math.round(scale * 100) + "%";
  }

  function clampScale(value) {
    return Math.min(2.4, Math.max(0.06, value));
  }

  function zoomAt(clientX, clientY, next) {
    const rect = viewport.getBoundingClientRect();
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const worldX = (px - tx) / scale;
    const worldY = (py - ty) / scale;
    scale = clampScale(next);
    tx = px - worldX * scale;
    ty = py - worldY * scale;
    applyTransform();
  }

  function fit() {
    const pad = 28;
    const availableW = Math.max(viewport.clientWidth - pad * 2, 80);
    const availableH = Math.max(viewport.clientHeight - pad * 2, 80);
    scale = clampScale(Math.min(availableW / treeWidth, availableH / treeHeight, 1.25));
    tx = (viewport.clientWidth - treeWidth * scale) / 2;
    ty = (viewport.clientHeight - treeHeight * scale) / 2;
    applyTransform();
  }

  function centerOn(id) {
    const point = centerOf(id);
    tx = viewport.clientWidth / 2 - point.x * scale;
    ty = viewport.clientHeight / 2 - point.y * scale;
    applyTransform();
  }

  function hiddenSet() {
    const memo = new Map();
    function hiddenByParent(id) {
      if (memo.has(id)) return memo.get(id);
      memo.set(id, false);
      let hidden = false;
      for (const parent of parents[id] || []) {
        if (collapsed.has(parent) || hiddenByParent(parent)) hidden = true;
      }
      memo.set(id, hidden);
      return hidden;
    }
    const hidden = new Set();
    for (const id of ids) {
      if (hiddenByParent(id)) hidden.add(id);
    }
    let grew = true;
    while (grew) {
      grew = false;
      for (const id of ids) {
        if (hidden.has(id)) continue;
        const partners = spouses[id] || [];
        if (!partners.length) continue;
        const parentVisible = (parents[id] || []).some((parent) => !hidden.has(parent));
        const childVisible = (children[id] || []).some((child) => !hidden.has(child));
        const spouseVisible = partners.some((partner) => !hidden.has(partner));
        if (!parentVisible && !childVisible && !spouseVisible) {
          hidden.add(id);
          grew = true;
        }
      }
    }
    return hidden;
  }

  function branchOf(id) {
    const set = new Set([id]);
    const up = [id];
    while (up.length) {
      const current = up.pop();
      for (const parent of parents[current] || []) {
        if (!set.has(parent)) {
          set.add(parent);
          up.push(parent);
        }
      }
    }
    const down = [id];
    while (down.length) {
      const current = down.pop();
      for (const child of children[current] || []) {
        if (!set.has(child)) {
          set.add(child);
          down.push(child);
        }
      }
    }
    for (const person of Array.from(set)) {
      for (const partner of spouses[person] || []) set.add(partner);
    }
    return set;
  }

  function drawEdges() {
    const hidden = hiddenSet();
    const groups = new Map();
    for (const child of ids) {
      if (hidden.has(child)) continue;
      const visibleParents = (parents[child] || []).filter((parent) => !hidden.has(parent));
      if (!visibleParents.length) continue;
      visibleParents.sort();
      const confirmed = visibleParents.every((parent) => data.parentConfirmed[parent + "|" + child] !== false);
      const key = visibleParents.join(",") + "|" + (confirmed ? "yes" : "no");
      if (!groups.has(key)) groups.set(key, { parents: visibleParents, children: [], confirmed: confirmed });
      groups.get(key).children.push(child);
    }

    const markup = [];
    groups.forEach((group) => {
      group.children.sort((a, b) => centerOf(a).x - centerOf(b).x);
      const css = group.confirmed ? "family" : "family tentative";
      markup.push(
        '<g class="' + css + '"><path class="edge parent" d="' + familyPath(group.parents, group.children) + '"/></g>'
      );
    });

    const seen = new Set();
    for (const person of ids) {
      for (const partner of spouses[person] || []) {
        if (hidden.has(person) || hidden.has(partner)) continue;
        const key = person < partner ? person + "|" + partner : partner + "|" + person;
        if (seen.has(key)) continue;
        seen.add(key);
        const confirmed = data.spouseConfirmed[key] !== false;
        const geometry = spouseGeometry(person, partner);
        const css = confirmed ? "spouse-link" : "spouse-link tentative";
        markup.push(
          '<g class="' + css + '">' +
            '<path class="edge spouse" d="' + geometry[0] + '"/>' +
            '<path class="edge spouse" d="' + geometry[1] + '"/>' +
            '<circle class="spouse-mark" cx="' + geometry[2].toFixed(1) + '" cy="' + geometry[3].toFixed(1) + '" r="3.4"/>' +
          "</g>"
        );
      }
    }
    for (const link of data.kinship || []) {
      if (hidden.has(link.a) || hidden.has(link.b)) continue;
      markup.push(
        '<g class="' + (link.confirmed ? "kinship" : "kinship tentative") + '">' +
          '<path class="edge kinship" d="' + kinshipPath(link.a, link.b) + '"/>' +
        "</g>"
      );
    }
    svg.innerHTML = markup.join("");
    return hidden;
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

  function familyPath(parentIds, childIds) {
    const parentPoints = parentIds.map(centerOf);
    const childPoints = childIds.map(centerOf);
    const anchorX = parentPoints.reduce((sum, point) => sum + point.x, 0) / parentPoints.length;
    const anchorY = Math.max.apply(null, parentPoints.map((point) => point.y + radius + textBelow));
    const childTop = Math.min.apply(null, childPoints.map((point) => point.y - radius - childGap));
    const lane = parentIds.join("").split("").reduce((sum, char) => sum + char.charCodeAt(0), 0) % 3;
    const busY = anchorY + Math.max((childTop - anchorY) * (0.38 + 0.14 * lane), 16);
    const xs = childPoints.map((point) => point.x);
    const left = Math.min(anchorX, Math.min.apply(null, xs));
    const right = Math.max(anchorX, Math.max.apply(null, xs));
    const commands = ["M " + anchorX.toFixed(1) + " " + anchorY.toFixed(1) + " L " + anchorX.toFixed(1) + " " + busY.toFixed(1)];
    if (right - left > 0.5) {
      commands.push("M " + left.toFixed(1) + " " + busY.toFixed(1) + " L " + right.toFixed(1) + " " + busY.toFixed(1));
    }
    childPoints.forEach((point) => {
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

  function applyPeople(hidden) {
    const branch = focusId ? branchOf(focusId) : null;
    document.querySelectorAll(".person").forEach((node) => {
      const id = node.dataset.id;
      node.classList.toggle("is-hidden", hidden.has(id));
      node.classList.toggle("is-dim", Boolean(branch) && !hidden.has(id) && !branch.has(id));
      node.classList.toggle("is-focus", id === focusId);
      const toggle = node.querySelector(".branch-toggle");
      if (toggle) {
        const open = !collapsed.has(id);
        toggle.textContent = open ? "Hide" : "Show";
        toggle.setAttribute("aria-expanded", open ? "true" : "false");
        toggle.setAttribute("aria-label", open ? "Hide branch" : "Show branch");
      }
    });
  }

  function refresh() {
    applyPeople(drawEdges());
  }

  function showCard(id) {
    const node = document.getElementById("p-" + id);
    card.hidden = false;
    card.querySelector(".card-name").textContent = node.dataset.name;
    card.querySelector(".card-relation").textContent = node.dataset.phrase;
    const notes = node.dataset.notes || "";
    const notesNode = card.querySelector(".card-notes");
    notesNode.hidden = !notes;
    notesNode.textContent = notes;
    const source = node.dataset.source || "";
    const sourceNode = card.querySelector(".card-source");
    sourceNode.hidden = !source;
    sourceNode.textContent = source ? source.charAt(0).toUpperCase() + source.slice(1) : "";
    const link = card.querySelector(".card-link");
    const profile = node.dataset.profile || "";
    if (profile.indexOf("http://") === 0 || profile.indexOf("https://") === 0) {
      link.hidden = false;
      link.href = profile;
    } else {
      link.hidden = true;
      link.removeAttribute("href");
    }
    const rect = node.getBoundingClientRect();
    const width = card.offsetWidth;
    const height = card.offsetHeight;
    let left = rect.right + 12;
    let top = rect.top;
    if (left + width > window.innerWidth - 12) left = rect.left - width - 12;
    if (top + height > window.innerHeight - 12) top = window.innerHeight - height - 12;
    card.style.left = Math.max(12, left) + "px";
    card.style.top = Math.max(12, top) + "px";
  }

  function hideCard() {
    card.hidden = true;
  }

  function focusPerson(id) {
    if (collapsed.has(id)) collapsed.delete(id);
    focusId = id;
    userMoved = true;
    refresh();
    centerOn(id);
    showCard(id);
  }

  document.querySelectorAll(".person-main").forEach((button) => {
    const node = button.closest(".person");
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      focusPerson(node.dataset.id);
    });
    button.addEventListener("pointerenter", () => showCard(node.dataset.id));
    button.addEventListener("pointerleave", () => {
      if (focusId !== node.dataset.id) hideCard();
    });
    button.addEventListener("focus", () => showCard(node.dataset.id));
  });

  document.querySelectorAll(".branch-toggle").forEach((button) => {
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      const id = button.dataset.branch;
      if (collapsed.has(id)) collapsed.delete(id);
      else collapsed.add(id);
      userMoved = true;
      refresh();
    });
  });

  viewport.addEventListener("click", (event) => {
    if (event.target.closest(".person")) return;
    focusId = null;
    hideCard();
    refresh();
  });

  let drag = null;
  viewport.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 && event.pointerType === "mouse") return;
    if (event.target.closest("button")) return;
    drag = { x: event.clientX, y: event.clientY, tx: tx, ty: ty, moved: false, id: event.pointerId };
    viewport.setPointerCapture(event.pointerId);
    viewport.classList.add("is-grabbing");
  });
  viewport.addEventListener("pointermove", (event) => {
    if (!drag || drag.id !== event.pointerId) return;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (Math.hypot(dx, dy) > 4) drag.moved = true;
    tx = drag.tx + dx;
    ty = drag.ty + dy;
    userMoved = true;
    applyTransform();
  });
  function endDrag(event) {
    if (!drag || drag.id !== event.pointerId) return;
    drag = null;
    viewport.classList.remove("is-grabbing");
  }
  viewport.addEventListener("pointerup", endDrag);
  viewport.addEventListener("pointercancel", endDrag);

  const pinches = new Map();
  viewport.addEventListener("pointerdown", (event) => {
    pinches.set(event.pointerId, { x: event.clientX, y: event.clientY });
  });
  viewport.addEventListener("pointerup", (event) => pinches.delete(event.pointerId));
  viewport.addEventListener("pointercancel", (event) => pinches.delete(event.pointerId));
  let pinch = null;
  viewport.addEventListener("pointermove", (event) => {
    if (!pinches.has(event.pointerId)) return;
    pinches.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const points = Array.from(pinches.values());
    if (points.length < 2) {
      pinch = null;
      return;
    }
    const dist = Math.hypot(points[0].x - points[1].x, points[0].y - points[1].y);
    const midX = (points[0].x + points[1].x) / 2;
    const midY = (points[0].y + points[1].y) / 2;
    if (!pinch) {
      pinch = { dist: dist, scale: scale };
      return;
    }
    userMoved = true;
    zoomAt(midX, midY, pinch.scale * (dist / pinch.dist));
  });

  viewport.addEventListener("wheel", (event) => {
    event.preventDefault();
    const factor = event.deltaY < 0 ? 1.08 : 1 / 1.08;
    userMoved = true;
    zoomAt(event.clientX, event.clientY, scale * factor);
  }, { passive: false });

  document.getElementById("zoom-in").addEventListener("click", () => {
    userMoved = true;
    zoomAt(viewport.clientWidth / 2 + viewport.getBoundingClientRect().left, viewport.clientHeight / 2 + viewport.getBoundingClientRect().top, scale * 1.15);
  });
  document.getElementById("zoom-out").addEventListener("click", () => {
    userMoved = true;
    zoomAt(viewport.clientWidth / 2 + viewport.getBoundingClientRect().left, viewport.clientHeight / 2 + viewport.getBoundingClientRect().top, scale / 1.15);
  });
  document.getElementById("fit").addEventListener("click", () => {
    userMoved = false;
    fit();
  });
  document.getElementById("reset").addEventListener("click", () => {
    collapsed.clear();
    focusId = null;
    hideCard();
    refresh();
    userMoved = false;
    fit();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      focusId = null;
      hideCard();
      refresh();
    } else if (event.key === "+" || event.key === "=") {
      userMoved = true;
      zoomAt(window.innerWidth / 2, window.innerHeight / 2, scale * 1.15);
    } else if (event.key === "-" || event.key === "_") {
      userMoved = true;
      zoomAt(window.innerWidth / 2, window.innerHeight / 2, scale / 1.15);
    } else if (event.key === "0") {
      userMoved = false;
      fit();
    }
  });

  const themeButton = document.getElementById("theme-toggle");
  function syncThemeButton() {
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    themeButton.textContent = dark ? "Light" : "Dark";
    themeButton.setAttribute("aria-label", dark ? "Use light mode" : "Use dark mode");
  }
  themeButton.addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("theme", next); } catch (err) {}
    syncThemeButton();
  });
  syncThemeButton();

  window.addEventListener("resize", () => {
    if (!userMoved) fit();
  });

  refresh();
  fit();
})();
