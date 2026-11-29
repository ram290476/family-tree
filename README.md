# Vellamsetti family tree

A static family tree for Ram Vellamsetti. People and relationships live in two spreadsheets. `build.py` turns them into a site with circular portraits, elbow lines from parents to children, and a double line between spouses.

The published tree is at <https://ram290476.github.io/family-tree/>.

## Edit people

Open `data/people.csv` in Excel or another spreadsheet and keep this header:

| Column | What to put |
| --- | --- |
| `id` | Stable short id, such as `ram`. This is also the photo filename. |
| `display_name` | Name to show on the tree. |
| `photo` | Optional filename in `photos/`. Leave blank to use `photos/<id>.jpg`. |
| `source` | `facebook`, `instagram`, or `manual`. |
| `profile_url` | Public profile link, or blank. |
| `notes` | Short public note, or blank. |

Save the file as CSV. Ids can use letters, numbers, `_`, and `-`.

Current people:

| id | display name |
| --- | --- |
| `ram` | Ram Vellamsetti |
| `wife` | Wife (name TBD) |
| `haureesh` | Haureesh Vellamsetti |
| `brother` | Brother (name TBD) |
| `father` | Father (name TBD) |
| `mother` | Mother (name TBD) |

To add someone, add a row here and at least one parent, child, or spouse row in `data/relations.csv`.

## Edit relations

`data/relations.csv` uses this header:

`person_id,relation,related_id,confirmed`

Read each row as: **related_id is the relation of person_id**.

| Row | Meaning |
| --- | --- |
| `ram,parent,father,yes` | Father is a parent of Ram. |
| `ram,child,haureesh,yes` | Haureesh is a child of Ram. |
| `ram,spouse,wife,yes` | Wife is the spouse of Ram. |

`confirmed` is `yes` or `no`. A `no` still draws the link, with a dashed line.

The tree is built from **parent**, **child**, and **spouse** only. Those are the lines on the page. The other relations are derived from them:

- sibling and half-sibling, from shared parents
- grandparent, from a parent of a parent
- aunt/uncle and niece/nephew, from a parent's sibling
- cousin, from an aunt or uncle's child
- step-parent, from a parent's spouse who is not themselves a parent
- in-law, from a spouse's blood relative, or a blood relative's spouse

You can add those as extra rows. The build checks them against the parent and spouse links and stops if they disagree. `brother,sibling,ram,yes` is in the seed as that kind of check. You can leave the derived rows out.

A person cannot be their own relative, and parent links cannot loop.

## Photos

Put a picture next to the id:

```text
photos/ram.jpg
photos/haureesh.png
```

`.jpg`, `.jpeg`, `.png`, and `.webp` all work. The page crops each picture into a circle. If the file is missing, the page draws an initials avatar instead.

## Names that are still unknown

`data/questions_for_ram.csv` lists what is still a placeholder: wife, brother, parents, grandparents, in-laws, and siblings' spouses and children. Columns are `question`, `person_id`, and `answer`. Fill in `answer` with names only, then add the people to the two spreadsheets above.

## Privacy

This site is public. Do not put birthdates, ages, addresses, phone numbers, emails, or locations in the spreadsheets. Those columns are ignored. Notes are scrubbed of the same kinds of details. The tests fail if any of that shows up in `site/`.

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
