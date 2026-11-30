# Vellamsetti family tree

A static family tree for Ram Prasad Vellamsetti. People and relationships live in two spreadsheets. `build.py` turns them into a site with circular portraits, elbow lines from parents to children, and a double line between spouses.

The published tree is at <https://familytree.vellamsetti.com/>. A GitHub Pages copy also stays at <https://ram290476.github.io/family-tree/>.

## Edit people

Open `data/people.csv` in Excel or another spreadsheet and keep this header:

| Column | What to put |
| --- | --- |
| `id` | Stable short id, such as `ram`. This is also the photo filename. |
| `display_name` | Name to show on the tree. |
| `photo` | Optional filename in `photos/`. Leave blank to use `photos/<id>.jpg`. |
| `source` | `facebook`, `instagram`, or `manual`. |
| `profile_url` | Public Facebook profile link, or blank. Shown on the person's card. |
| `instagram_url` | Public Instagram profile link, or blank. |
| `maiden_name` | Maiden name for a married woman. The card, search, and list show `Name (née Maiden)`. |
| `notes` | Short public note, or blank. |

Save the file as CSV. Ids can use letters, numbers, `_`, and `-`.

Current people are in `data/people.csv`. The root is `ram` (Ram Prasad Vellamsetti). His wife is `leela` (Leela Swaroopa Vellamsetti, née Karicherla), his son is `haureesh`, his father is `swamy` (Swamy Naidu Vallamsetty), and his mother is `mother` (Jaya Laxmi Vallamsetty, née Papala). Ids stay stable so a photo named `photos/<id>.jpg` keeps matching.

To add someone, add a row here and at least one parent, child, or spouse row in `data/relations.csv`.

## Edit relations

`data/relations.csv` uses this header:

`person_id,relation,related_id,confirmed`

Read each row as: **related_id is the relation of person_id**.

| Row | Meaning |
| --- | --- |
| `ram,parent,swamy,yes` | Swamy is a parent of Ram. |
| `ram,child,haureesh,yes` | Haureesh is a child of Ram. |
| `ram,spouse,leela,yes` | Leela is the spouse of Ram. |

`confirmed` is `yes` or `no`. A `no` still draws the link, with a dashed line. Use `no` for a cousin or sibling when you do not yet know the parents: `ram,cousin,praneeth,no` keeps Praneeth on the tree as an unconfirmed cousin. A `yes` on those rows is checked against the parent and spouse links.

The tree is built from **parent**, **child**, and **spouse** only. Those are the lines on the page. The other relations are derived from them:

- sibling and half-sibling, from shared parents
- grandparent, from a parent of a parent
- aunt/uncle and niece/nephew, from a parent's sibling
- cousin, from an aunt or uncle's child
- step-parent, from a parent's spouse who is not themselves a parent
- in-law, from a spouse's blood relative, or a blood relative's spouse

You can add those as extra rows. A confirmed row is checked against the parent and spouse links and the build stops if they disagree. An unconfirmed row is kept when the parents are still unknown, and the page draws it dashed. `thirumala,sibling,ram,yes` is checked because both parents are filled in.

A person cannot be their own relative, and parent links cannot loop.

## Photos

Put a picture next to the id:

```text
photos/ram.jpg
photos/haureesh.png
```

`.jpg`, `.jpeg`, `.png`, and `.webp` all work. The page crops each picture into a circle. If the file is missing, the page draws an initials avatar instead.

## Names that are still unknown

`data/questions_for_ram.csv` and `data/questions_for_ram.xlsx` list what is still unknown: Kalyani Akana's exact relation, missing spouses (Thamma Rao, Thata Rao, Jagannadham), whether Dharma Kondala Rao is Jaya Laxmi's brother, other siblings of the parents, and children of the cousins in Haureesh's generation. Columns are `question_id`, `person`, `question`, `current_guess`, and `your_answer`. Fill in `your_answer` with names only, then add the people to the two spreadsheets above.

## Privacy

This site is public. Do not put birthdates, ages, addresses, phone numbers, emails, or locations in the spreadsheets. Those columns are ignored, and notes are scrubbed of the same kinds of details. Public Facebook and Instagram profile links are shown on each person's card. The tests fail if a date, place, or contact detail shows up in `site/`.

## Using the page

The tree opens on Ram at a readable zoom: his spouse beside him, parents and grandparents above, children below, and his siblings. Search a name to fly there. Home returns to Ram. Whole tree shows the current side at a small zoom. Ram's family leaves out Leela's parents and siblings; Leela's family leaves out Ram's parents. Cousins adds the wider family. List, Fan, and Map are separate views. Fan draws the ancestors as a semicircle, paternal on the left and maternal on the right; Descendants adds the lower half. The path under the tree is how the selected person connects to Ram. Compare with… in the toolbar reveals a picker that draws that path between any two people. A dashed hop is unconfirmed.

## Build and test

Python 3.12 is enough. The generator uses the standard library. Tests need pytest.

```bash
pip install -r requirements.txt
python -m pytest
python build.py
python -m http.server -d site 8000
```

Open <http://127.0.0.1:8000/>. Drag to pan, scroll or pinch to zoom, and click a person to focus their branch. The Dark control follows the choice you leave on this browser.

## Publishing

Pushes to `main` run `.github/workflows/pages.yml`. The workflow runs the tests, builds `site/`, and deploys that folder to GitHub Pages.

GitHub requires a repository admin to turn Pages on once. In the repo, open Settings → Pages → Build and deployment, and set Source to GitHub Actions. The same switch is `gh api -X POST repos/ram290476/family-tree/pages -f build_type=workflow`. After that, the workflow on `main` publishes the site, and you can rerun it with `workflow_dispatch` if the first run happened before Pages was on.
