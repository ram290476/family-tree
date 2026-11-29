/* Pure graph helpers shared by the page and the tests. No DOM. */
(function (root) {
  "use strict";

  function createNavigator(data) {
    const parents = data.parents || {};
    const children = data.children || {};
    const spouses = data.spouses || {};
    const parentConfirmed = data.parentConfirmed || {};
    const spouseConfirmed = data.spouseConfirmed || {};
    const people = data.people || {};
    const ids = Object.keys(parents);

    function list(map, id) {
      return map[id] || [];
    }

    function nameOf(id) {
      return (people[id] && people[id].name) || id;
    }

    function edgeConfirmed(a, b) {
      if (parentConfirmed[a + "|" + b] === false || parentConfirmed[b + "|" + a] === false) return false;
      const key = a < b ? a + "|" + b : b + "|" + a;
      if (spouseConfirmed[key] === false) return false;
      return true;
    }

    function isSibling(a, b) {
      if (a === b) return false;
      const theirs = {};
      list(parents, b).forEach(function (parent) { theirs[parent] = true; });
      return list(parents, a).some(function (parent) { return theirs[parent]; });
    }

    function siblingsOf(id) {
      const found = {};
      list(parents, id).forEach(function (parent) {
        list(children, parent).forEach(function (child) {
          if (child !== id) found[child] = true;
        });
      });
      return Object.keys(found);
    }

    function side(origin) {
      // Ancestors, then everyone born down from them. A child's other parent
      // is not blood, so Leela's parents stay out of Ram's side.
      const blood = {};
      const up = [origin];
      while (up.length) {
        const id = up.pop();
        if (blood[id]) continue;
        blood[id] = true;
        list(parents, id).forEach(function (parent) { up.push(parent); });
      }
      const down = Object.keys(blood);
      while (down.length) {
        const id = down.pop();
        list(children, id).forEach(function (child) {
          if (blood[child]) return;
          blood[child] = true;
          down.push(child);
        });
      }
      const pool = {};
      Object.keys(blood).forEach(function (id) {
        pool[id] = true;
        list(spouses, id).forEach(function (spouse) { pool[spouse] = true; });
      });
      return Object.keys(pool);
    }

    function hourglass(focus, options) {
      const up = options && options.up != null ? options.up : 2;
      const down = options && options.down != null ? options.down : 2;
      const extended = Boolean(options && options.extended);
      const pool = options && options.pool ? options.pool : null;
      const allowed = {};
      if (pool) pool.forEach(function (id) { allowed[id] = true; });
      const visible = {};

      function add(id) {
        if (!id) return;
        if (pool && !allowed[id]) return;
        visible[id] = true;
      }

      add(focus);
      list(spouses, focus).forEach(add);

      let level = [focus];
      for (let generation = 0; generation < up; generation += 1) {
        const next = [];
        level.forEach(function (id) {
          list(parents, id).forEach(function (parent) {
            if (visible[parent]) return;
            add(parent);
            if (visible[parent]) next.push(parent);
            list(spouses, parent).forEach(add);
          });
        });
        level = next;
      }

      siblingsOf(focus).forEach(function (sibling) {
        add(sibling);
        list(spouses, sibling).forEach(add);
      });

      let downLevel = [focus].concat(list(spouses, focus));
      const downSeen = {};
      downLevel.forEach(function (id) { downSeen[id] = true; });
      for (let generation = 0; generation < down; generation += 1) {
        const next = [];
        downLevel.forEach(function (id) {
          list(children, id).forEach(function (child) {
            if (downSeen[child]) return;
            downSeen[child] = true;
            add(child);
            list(spouses, child).forEach(add);
            next.push(child);
          });
        });
        downLevel = next;
      }

      if (extended) {
        list(parents, focus).forEach(function (parent) {
          list(parents, parent).forEach(function (grand) {
            list(children, grand).forEach(function (aunt) {
              if (aunt === parent) return;
              add(aunt);
              list(spouses, aunt).forEach(add);
              list(children, aunt).forEach(function (cousin) {
                add(cousin);
                list(spouses, cousin).forEach(add);
              });
            });
          });
        });
        list(spouses, focus).forEach(function (spouse) {
          list(parents, spouse).forEach(function (parent) {
            add(parent);
            list(spouses, parent).forEach(add);
            list(children, parent).forEach(function (sibling) {
              if (sibling === spouse) return;
              add(sibling);
              list(spouses, sibling).forEach(add);
            });
          });
        });
      }

      return Object.keys(visible);
    }

    function shortestPath(start, goal) {
      if (start === goal) return { ids: [start], unconfirmed: [] };
      const prev = {};
      const hopUnconfirmed = {};
      const seen = {};
      const queue = [start];
      seen[start] = true;
      while (queue.length) {
        const id = queue.shift();
        const neighbors = list(parents, id).concat(list(children, id), list(spouses, id));
        for (let index = 0; index < neighbors.length; index += 1) {
          const next = neighbors[index];
          if (seen[next]) continue;
          seen[next] = true;
          prev[next] = id;
          hopUnconfirmed[next] = !edgeConfirmed(id, next);
          if (next === goal) {
            const ids = [next];
            const flags = [];
            let cursor = next;
            while (cursor !== start) {
              flags.push(Boolean(hopUnconfirmed[cursor]));
              cursor = prev[cursor];
              ids.push(cursor);
            }
            ids.reverse();
            flags.reverse();
            return { ids: ids, unconfirmed: flags };
          }
          queue.push(next);
        }
      }
      return { ids: [], unconfirmed: [] };
    }

    function relationTo(person, focus) {
      if (person === focus) return "You";
      if (list(spouses, focus).indexOf(person) >= 0) return "Spouse";
      if (list(parents, focus).indexOf(person) >= 0) return "Parent";
      if (list(children, focus).indexOf(person) >= 0) return "Child";
      if (isSibling(person, focus)) return "Sibling";
      const ancestorQueue = list(parents, focus).slice();
      const seenAncestors = {};
      while (ancestorQueue.length) {
        const ancestor = ancestorQueue.shift();
        if (seenAncestors[ancestor]) continue;
        seenAncestors[ancestor] = true;
        if (ancestor === person) return list(parents, focus).indexOf(person) >= 0 ? "Parent" : "Grandparent";
        if (isSibling(person, ancestor)) return "Aunt / uncle";
        list(parents, ancestor).forEach(function (parent) { ancestorQueue.push(parent); });
      }
      list(children, focus).forEach(function (child) {
        if (list(children, child).indexOf(person) >= 0) return;
      });
      let grandchild = false;
      list(children, focus).forEach(function (child) {
        if (list(children, child).indexOf(person) >= 0) grandchild = true;
      });
      if (grandchild) return "Grandchild";
      let niece = false;
      siblingsOf(focus).forEach(function (sibling) {
        if (list(children, sibling).indexOf(person) >= 0) niece = true;
      });
      if (niece) return "Niece / nephew";
      let cousin = false;
      list(parents, focus).forEach(function (parent) {
        siblingsOf(parent).forEach(function (aunt) {
          if (list(children, aunt).indexOf(person) >= 0) cousin = true;
        });
      });
      if (cousin) return "Cousin";
      let inLaw = false;
      list(spouses, focus).forEach(function (spouse) {
        if (list(parents, spouse).indexOf(person) >= 0 || isSibling(person, spouse)) inLaw = true;
      });
      siblingsOf(focus).forEach(function (sibling) {
        if (list(spouses, sibling).indexOf(person) >= 0) inLaw = true;
      });
      list(children, focus).forEach(function (child) {
        if (list(spouses, child).indexOf(person) >= 0) inLaw = true;
      });
      if (inLaw) return "In-law";
      if (people[person] && people[person].relation && focus === data.rootId) {
        const known = people[person].relation;
        if (known && known !== "relative" && known !== "unrelated") return people[person].phrase || known;
      }
      return "Relative";
    }

    function nameSoundsMaternal(value) {
      const token = String(value).toLowerCase().split(/[\s-]+/)[0];
      if (token.indexOf("thamma") === 0) return false;
      return token.endsWith("amma");
    }

    function parentRank(pid) {
      const key = pid.toLowerCase();
      if (key.indexOf("father") >= 0) return 0;
      if (key.indexOf("mother") >= 0) return 1;
      if (people[pid] && people[pid].maiden) return 1;
      if (nameSoundsMaternal(nameOf(pid)) || nameSoundsMaternal(key)) return 1;
      return 0;
    }

    function parentSlots(id) {
      const pars = list(parents, id).slice().sort(function (a, b) {
        const diff = parentRank(a) - parentRank(b);
        return diff || nameOf(a).localeCompare(nameOf(b));
      });
      if (!pars.length) return [null, null];
      if (pars.length === 1) return parentRank(pars[0]) >= 1 ? [null, pars[0]] : [pars[0], null];
      return [pars[0], pars[1]];
    }

    function fanChart(focus) {
      const wedges = [];
      function walk(id, start, end, generation, side, confirmed) {
        if (generation > 0) {
          wedges.push({
            id: id,
            start: start,
            end: end,
            generation: generation,
            side: side,
            confirmed: confirmed !== false
          });
        }
        const slots = parentSlots(id);
        let maxGeneration = generation;
        slots.forEach(function (parent, index) {
          if (!parent) return;
          const nextSide = generation === 0 ? (index === 0 ? "paternal" : "maternal") : side;
          const deeper = walk(parent, start + (end - start) * index / 2, start + (end - start) * (index + 1) / 2, generation + 1, nextSide, edgeConfirmed(id, parent));
          if (deeper > maxGeneration) maxGeneration = deeper;
        });
        return maxGeneration;
      }
      const maxGeneration = walk(focus, 0, 1, 0, "self", true);
      const descendants = [];
      function walkDown(id, start, end, generation) {
        const kids = list(children, id).slice().sort(function (a, b) { return nameOf(a).localeCompare(nameOf(b)); });
        if (!kids.length) return generation - 1;
        const span = (end - start) / kids.length;
        let maxGeneration = generation;
        kids.forEach(function (child, index) {
          const childStart = start + span * index;
          const childEnd = childStart + span;
          descendants.push({
            id: child,
            start: childStart,
            end: childEnd,
            generation: generation,
            side: "descendant",
            confirmed: edgeConfirmed(id, child)
          });
          const deeper = walkDown(child, childStart, childEnd, generation + 1);
          if (deeper > maxGeneration) maxGeneration = deeper;
        });
        return maxGeneration;
      }
      return {
        focus: focus,
        maxGeneration: maxGeneration,
        wedges: wedges,
        descendants: descendants,
        descendantGenerations: walkDown(focus, 0, 1, 1)
      };
    }

    return {
      ids: ids,
      nameOf: nameOf,
      side: side,
      hourglass: hourglass,
      shortestPath: shortestPath,
      relationTo: relationTo,
      edgeConfirmed: edgeConfirmed,
      fanChart: fanChart
    };
  }

  root.FamilyNav = { createNavigator: createNavigator };
})(typeof window !== "undefined" ? window : globalThis);
